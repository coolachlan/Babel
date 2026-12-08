"""The star map: the whole library drawn as a night sky, from the same embeddings as search.

* **Positions.** Each item is a star. Items the model thinks are alike sit close together
  (t-SNE on the item vectors, with distances inside a constellation shortened so groups stay
  compact). The previous layout seeds the next one and the result is
  rotated to match it, so stars don't jump around every time you save something.
* **Closing the modality gap.** Text vectors and image vectors live in different regions of
  the space, so a naive map puts every picture on one side and every link on the other.
  Centring each modality on its own mean before combining lets a night-sky photo sit next
  to the telescope article.
* **Constellations.** Groups of items that are unusually close (average-linkage clustering,
  cut relative to the library's own spread of distances). Lines are the shortest tree that
  joins a group's stars, like a drawn constellation.
* **Names.** If most of a group sits on one of your shelves, it takes the shelf's name.
  Otherwise the model names it: every tag in the vocabulary is compared with every member,
  and the tag most members are unusually close to wins.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
from collections import Counter

import numpy as np

from .tags import VOCAB

log = logging.getLogger("babel.starmap")

# Tags that describe the format or colour rather than the topic make poor constellation names.
_WEAK_NAMES = {"screenshot", "text post", "article", "video", "document", "indoors", "outdoors",
               "photography", "illustration", "bright", "dark", "calm", "red", "orange", "yellow",
               "green", "blue", "purple", "pink", "black and white"}


def _rows_normalized(m: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(m, axis=1, keepdims=True)
    return m / np.maximum(n, 1e-9)


class StarMap:
    MIN_FOR_TSNE = 6        # below this, a plain PCA layout is clearer
    CLUSTER_SD = 1.0        # constellation = closer than (mean - 1 sd) of all pair distances
    MIN_CONSTELLATION = 3   # pairs get a line, but no name

    def __init__(self, lib):
        self.lib = lib
        self._memo: tuple[str, dict] | None = None
        self._z: dict[str, np.ndarray] = {}
        self._z_base: np.ndarray | None = None

    # ------------------------------------------------------------------ public
    def build(self) -> dict:
        ids, F = self._vectors()
        if not ids:
            return {"stars": [], "constellations": [], "pairs": [], "layout": "empty"}
        key = hashlib.md5("|".join(ids).encode() + F.tobytes()).hexdigest()
        if self._memo and self._memo[0] == key:
            geo = self._memo[1]
        else:
            geo = self._geometry(ids, F)
            self._memo = (key, geo)
        return self._dress(ids, geo)

    # ------------------------------------------------------------------ vectors
    def _vectors(self) -> tuple[list[str], np.ndarray]:
        """One map vector per item: each modality centred on its own mean, then averaged."""
        parts: dict[str, list[np.ndarray]] = {}
        for modality in ("text", "image"):
            mids, mat = self.lib.index.matrix(modality)
            if not len(mids):
                continue
            if len(mids) >= 3:
                mat = mat - mat.mean(axis=0)
            for i, v in zip(mids, _rows_normalized(mat)):
                parts.setdefault(i, []).append(v)
        ids = sorted(parts)
        if not ids:
            return [], np.zeros((0, 0), np.float32)
        F = _rows_normalized(np.stack([np.mean(parts[i], axis=0) for i in ids]).astype(np.float32))
        return ids, F

    # ------------------------------------------------------------------ layout + groups
    def _geometry(self, ids: list[str], F: np.ndarray) -> dict:
        labels = self._clusters(F)
        xy, method = self._layout(ids, F, labels)
        groups: dict[int, list[int]] = {}
        for k, lab in enumerate(labels):
            groups.setdefault(int(lab), []).append(k)
        clusters, pairs = [], []
        for members in groups.values():
            if len(members) >= self.MIN_CONSTELLATION:
                clusters.append({"members": members, "lines": self._tree(members, xy)})
            elif len(members) == 2:
                pairs.append(members)
        clusters.sort(key=lambda c: -len(c["members"]))
        return {"xy": xy, "clusters": clusters, "pairs": pairs, "method": method}

    GROUP_PULL = 0.55       # within a group, distances shrink for layout so constellations stay compact

    def _layout(self, ids: list[str], F: np.ndarray, labels: np.ndarray) -> tuple[np.ndarray, str]:
        n = len(ids)
        if n == 1:
            return np.array([[0.5, 0.5]]), "single"
        centered = F - F.mean(axis=0)
        _, _, vt = np.linalg.svd(centered, full_matrices=False)
        pca = centered @ vt[:2].T
        if n < self.MIN_FOR_TSNE:
            return self._fit_box(pca), "pca"

        prev = self._load_previous()
        init = pca.copy()
        shared = [k for k, i in enumerate(ids) if i in prev]
        if len(shared) >= 3:
            # Start from where stars were last time; new stars start next to their closest old ones.
            pos = {k: np.array(prev[ids[k]]) for k in shared}
            sims = F @ F[shared].T
            for k in range(n):
                if k in pos:
                    init[k] = pos[k]
                else:
                    near = np.argsort(-sims[k])[:3]
                    init[k] = np.mean([pos[shared[j]] for j in near], axis=0)
            init = init + np.random.default_rng(0).normal(0, 1e-3 * (np.std(init) + 1e-9), init.shape)
        init = (init - init.mean(axis=0)) / (np.std(init[:, 0]) + 1e-12) * 1e-4

        from sklearn.manifold import TSNE

        # t-SNE keeps neighbourhoods but can still strand one member of a group on the far side of
        # the sky, which draws a long line through other groups. Shrinking within-group distances
        # keeps each constellation together; between-group placement still comes from the model.
        D = np.clip(1.0 - F @ F.T, 0.0, 2.0)
        same = labels[:, None] == labels[None, :]
        D = np.where(same, D * self.GROUP_PULL, D)
        np.fill_diagonal(D, 0.0)
        perplexity = float(min(30.0, max(2.0, (n - 1) / 3)))
        xy = TSNE(n_components=2, perplexity=perplexity, metric="precomputed", init=init,
                  random_state=0).fit_transform(D)
        if len(shared) >= 3:
            xy = self._align(xy, np.array([prev[ids[k]] for k in shared]), shared)
        self._save_previous(dict(zip(ids, xy.tolist())))
        return self._fit_box(xy), "tsne"

    @staticmethod
    def _align(xy: np.ndarray, old: np.ndarray, shared: list[int]) -> np.ndarray:
        """Rotate/flip/scale the new layout so shared stars land near their old places."""
        from scipy.linalg import orthogonal_procrustes

        a = xy[shared] - xy[shared].mean(axis=0)
        b = old - old.mean(axis=0)
        r, _ = orthogonal_procrustes(a, b)
        scale = np.linalg.norm(b) / max(np.linalg.norm(a), 1e-9)
        return (xy - xy[shared].mean(axis=0)) @ r * scale + old.mean(axis=0)

    @staticmethod
    def _fit_box(xy: np.ndarray) -> np.ndarray:
        """Scale into [0, 1] keeping the aspect ratio (so groups keep their shapes)."""
        lo, hi = xy.min(axis=0), xy.max(axis=0)
        span = max(float((hi - lo).max()), 1e-9)
        out = (xy - lo) / span
        return out + (1 - (hi - lo) / span) / 2  # centre the shorter axis

    def _clusters(self, F: np.ndarray) -> np.ndarray:
        n = len(F)
        if n < 4:
            return np.arange(n)
        from sklearn.cluster import AgglomerativeClustering

        D = np.clip(1.0 - F @ F.T, 0.0, 2.0)
        iu = np.triu_indices(n, 1)
        threshold = float(D[iu].mean() - self.CLUSTER_SD * D[iu].std())
        if threshold <= 0:
            return np.arange(n)
        return AgglomerativeClustering(n_clusters=None, metric="precomputed", linkage="average",
                                       distance_threshold=threshold).fit_predict(D)

    @staticmethod
    def _tree(members: list[int], xy: np.ndarray) -> list[tuple[int, int]]:
        """Minimum spanning tree over the members' map positions (short lines, no crossings)."""
        from scipy.sparse.csgraph import minimum_spanning_tree

        pts = xy[members]
        d = np.linalg.norm(pts[:, None, :] - pts[None, :, :], axis=-1) + 1e-9
        np.fill_diagonal(d, 0)
        mst = minimum_spanning_tree(d).tocoo()
        return [(members[a], members[b]) for a, b in zip(mst.row, mst.col)]

    # ------------------------------------------------------------------ persistence
    def _cache_key(self) -> str:
        return f"starmap:v2:{self.lib.embedder.name}"  # bump the version when the layout method changes

    def _load_previous(self) -> dict[str, list[float]]:
        raw = self.lib.db.cache_get(self._cache_key())
        try:
            return json.loads(raw) if raw else {}
        except (ValueError, TypeError):
            return {}

    def _save_previous(self, positions: dict[str, list[float]]) -> None:
        self.lib.db.cache_set(self._cache_key(), json.dumps(positions).encode())

    # ------------------------------------------------------------------ names + payload
    def _dress(self, ids: list[str], geo: dict) -> dict:
        items = self.lib.get_items(ids)
        xy = geo["xy"]
        self._z = self._tag_z(ids)
        zs = list(self._z.values())
        self._z_base = np.mean(zs, axis=0) if zs else None
        star_of: dict[int, str] = {}
        constellations = []
        used_names: set[str] = set()
        for n, c in enumerate(geo["clusters"]):
            members = [ids[k] for k in c["members"] if ids[k] in items]
            if len(members) < self.MIN_CONSTELLATION:
                continue
            name, about, named_by = self._name(members, items, used_names)
            used_names.add(name.lower())
            cid = f"c{n}"
            for k in c["members"]:
                star_of[k] = cid
            pts = xy[c["members"]]
            constellations.append({
                "id": cid, "name": name, "about": about, "named_by": named_by,
                "members": members,
                "lines": [[ids[a], ids[b]] for a, b in c["lines"] if ids[a] in items and ids[b] in items],
                "x": round(float(pts[:, 0].mean()), 4), "y": round(float(pts[:, 1].min()), 4),
            })
        stars = []
        for k, i in enumerate(ids):
            it = items.get(i)
            if not it:
                continue
            stars.append({
                "id": i, "x": round(float(xy[k, 0]), 4), "y": round(float(xy[k, 1]), 4),
                "constellation": star_of.get(k),
                "title": it["display_title"], "kind": it["kind"], "source": it["source"],
                "thumb_url": it["thumb_url"], "alt_text": it["alt_text"],
                "shelves": [{"id": s["id"], "name": s["name"], "color": s["color"]} for s in it["shelves"]],
                "tags": [t["tag"] for t in it["tags"]][:4],
                "created_at": it["created_at"], "open_count": it.get("open_count") or 0,
            })
        pairs = [[ids[a], ids[b]] for a, b in geo["pairs"] if ids[a] in items and ids[b] in items]
        return {"stars": stars, "constellations": constellations, "pairs": pairs, "layout": geo["method"]}

    def _name(self, members: list[str], items: dict, used: set[str]) -> tuple[str, list[str], str]:
        # 1. Your own words: most of the group already sits on one shelf.
        shelf_counts = Counter(s["name"] for m in members for s in items[m]["shelves"])
        if shelf_counts:
            shelf, count = shelf_counts.most_common(1)[0]
            if count >= max(2, math.ceil(0.6 * len(members))) and shelf.lower() not in used:
                return shelf, self._topic_tags(members, 3, used=set()), "shelf"
        # 2. The model's words: the vocabulary tag most members are unusually close to.
        tags = self._topic_tags(members, 4, used=used)
        if tags:
            return tags[0].capitalize(), tags[1:], "model"
        kinds = Counter(items[m]["kind"] for m in members).most_common(1)[0][0]
        return {"image": "Pictures", "link": "Saved links", "text": "Notes"}.get(kinds, "Odds and ends"), [], "kind"

    def _tag_z(self, ids: list[str]) -> dict[str, np.ndarray]:
        """For each item: how unusually close each vocabulary tag is to it (z-score over the vocabulary)."""
        tagger = self.lib.tagger
        cross = getattr(self.lib.embedder, "cross_modal", True)
        out = {}
        for m in ids:
            zs = []
            for modality in ("text", "image"):
                if modality == "image" and not cross:
                    continue
                v = self.lib.index.get(m, modality)
                if v is None:
                    continue
                sims = tagger.matrix @ v
                zs.append((sims - sims.mean()) / (sims.std() + 1e-6))
            if zs:
                out[m] = np.max(zs, axis=0)
        return out

    def _topic_tags(self, members: list[str], k: int, used: set[str]) -> list[str]:
        per_member = [self._z[m] for m in members if m in self._z]
        if not per_member or self._z_base is None:
            return []
        Z = np.stack(per_member)
        # What sets this group apart from the rest of the library ("nature" fits half of everything).
        score = Z.mean(axis=0) - self._z_base
        share = (Z >= 1.0).mean(axis=0)  # a name should fit most of the group, not one star
        out = []
        for j in np.argsort(-score):
            tag = VOCAB[j][0]
            if score[j] < 0.5:
                break
            if share[j] < 0.5 or tag in _WEAK_NAMES or tag in used:
                continue
            out.append(tag)
            if len(out) == k:
                break
        return out
