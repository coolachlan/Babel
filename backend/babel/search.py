"""Semantic search and similarity matching on top of the shared vector index.

Search pipeline
  1. parse_query() pulls out soft hints people naturally include ("on instagram",
     "a picture", "a week ago") with plain rules, no language model.
  2. The full query is embedded once with the "search query" task prompt.
  3. It is compared against every text vector and every image vector. Text-to-text and
     text-to-image similarities live on different scales (the "modality gap"), so each
     modality's scores are z-normalized before they are combined.
  4. An item's score is its best modality, plus soft boosts for matching hints. Hints never
     remove results, so near-misses still show up as "similar" suggestions.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

import numpy as np

from .embedder import l2_normalize
from .library import Library, NotFound

DAY = 86400.0

SOURCE_WORDS = {
    "instagram": r"instagram|insta|\big\b|reels?",
    "tiktok": r"tik ?tok",
    "pinterest": r"pinterest|\bpins?\b",
    "youtube": r"youtube|\byt\b",
    "x": r"twitter|tweets?|\bx\.com\b",
    "reddit": r"reddit|subreddit|\br/\w+",
    "artstation": r"artstation",
    "screenshot": r"screen ?shots?|screen ?caps?",
}
KIND_WORDS = {
    "image": r"pictures?|photos?|\bpics?\b|images?|screen ?shots?|selfies?|drawings?|illustrations?",
    "link": r"\blinks?\b|articles?|websites?|\bsites?\b|web ?pages?|\bposts?\b|reels?|videos?|tiktoks?|recipes?",
    "text": r"\bnotes?\b|i wrote|jotted|typed",
}
NUM = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
       "a couple": 2, "a couple of": 2, "a few": 3, "few": 3, "several": 4}
UNIT_DAYS = {"day": 1, "week": 7, "month": 30, "year": 365}
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august",
          "september", "october", "november", "december"]


@dataclass
class QueryHints:
    sources: list[str] = field(default_factory=list)
    kinds: list[str] = field(default_factory=list)
    time_window: tuple[float, float] | None = None  # (start, end) epoch seconds
    time_label: str | None = None

    def as_dict(self) -> dict:
        return {"sources": self.sources, "kinds": self.kinds, "time_label": self.time_label,
                "time_window": list(self.time_window) if self.time_window else None}


def parse_query(q: str, now: float | None = None) -> QueryHints:
    now = now or time.time()
    low = q.lower()
    h = QueryHints()
    for src, pat in SOURCE_WORDS.items():
        if re.search(pat, low):
            h.sources.append(src)
    for kind, pat in KIND_WORDS.items():
        if re.search(pat, low):
            h.kinds.append(kind)

    def window(center_days_ago: float, spread: float, label: str):
        c = now - center_days_ago * DAY
        h.time_window = (c - spread * DAY, min(now, c + spread * DAY))
        h.time_label = label

    m = re.search(r"\b(a couple of|a couple|a few|few|several|an?|one|two|three|four|five|six|\d+)\s+"
                  r"(day|week|month|year)s?\s+ago\b", low)
    if m:
        tok = m.group(1)
        n = int(tok) if tok.isdigit() else NUM.get(tok, 1)
        days = n * UNIT_DAYS[m.group(2)]
        window(days, max(1.5, days * 0.5), m.group(0))
    elif re.search(r"\btoday\b|\bthis morning\b|\btonight\b", low):
        window(0.5, 0.75, "today")
    elif re.search(r"\byesterday\b", low):
        window(1, 1, "yesterday")
    elif re.search(r"\b(this|past) week\b", low):
        window(3.5, 3.5, "this week")
    elif re.search(r"\blast week\b", low):
        window(9, 5, "last week")
    elif re.search(r"\b(this|past) month\b", low):
        window(15, 15, "this month")
    elif re.search(r"\blast month\b", low):
        window(40, 20, "last month")
    elif re.search(r"\blast year\b", low):
        window(365, 120, "last year")
    elif re.search(r"\brecently\b|\bthe other day\b", low):
        window(4, 4, "recently")
    else:
        for i, name in enumerate(MONTHS):
            if re.search(rf"\b(in|during|from|back in)\s+{name}\b", low):
                lt = time.localtime(now)
                year = lt.tm_year if i + 1 <= lt.tm_mon else lt.tm_year - 1
                start = time.mktime((year, i + 1, 1, 0, 0, 0, 0, 0, -1))
                end = time.mktime((year + (i == 11), (i + 1) % 12 + 1, 1, 0, 0, 0, 0, 0, -1))
                h.time_window, h.time_label = (start, end), name.capitalize()
                break
    return h


def _time_boost(ts: float | None, window: tuple[float, float]) -> float:
    """1.0 inside the window, fading to 0 over one window-width outside it."""
    if not ts:
        return 0.0
    start, end = window
    width = max(end - start, DAY)
    if start <= ts <= end:
        return 1.0
    dist = (start - ts) if ts < start else (ts - end)
    return max(0.0, 1.0 - dist / width)


def _zscores(sims: np.ndarray) -> np.ndarray:
    if len(sims) >= 5:
        return (sims - sims.mean()) / max(float(sims.std()), 0.02)
    # Tiny libraries: no meaningful distribution yet, so just stretch raw cosine.
    return (sims - 0.2) * 10


class SearchEngine:
    def __init__(self, library: Library):
        self.lib = library
        self._shelf_vec_cache: dict[tuple, np.ndarray] = {}

    # ------------------------------------------------------------------ core scoring
    def _score_vector(self, qvec: np.ndarray, modalities=("text", "image")) -> dict[str, dict]:
        """Per-item best calibrated score across modalities, plus which modality won."""
        best: dict[str, dict] = {}
        for m in modalities:
            ids, sims = self.lib.index.similarities(qvec, m)
            if not ids:
                continue
            z = _zscores(sims)
            for item_id, s, zz in zip(ids, sims, z):
                cur = best.get(item_id)
                if cur is None:
                    best[item_id] = {"score": float(zz), "via": m, "sim": float(s), "per": {m: float(zz)}}
                else:
                    cur["per"][m] = float(zz)
                    if zz > cur["score"]:
                        cur.update(score=float(zz), via=m, sim=float(s))
        for v in best.values():  # agreement between modalities is extra evidence
            if len(v["per"]) == 2:
                v["score"] += 0.15 * max(0.0, min(v["per"].values()))
        return best

    def search(self, query: str, *, limit: int = 20, kind: str | None = None,
               source: str | None = None, shelf_id: str | None = None,
               status: str | None = None, use_hints: bool = True) -> dict:
        query = query.strip()
        if not query:
            return {"query": query, "results": [], "hints": QueryHints().as_dict(), "confidence": "none"}
        hints = parse_query(query) if use_hints else QueryHints()
        qvec = self.lib.embedder.embed_queries([query])[0]
        scored = self._score_vector(qvec)
        items = self.lib.get_items(list(scored))
        shelf_members = None
        if shelf_id:
            shelf_members = {r["item_id"] for r in self.lib.db.all(
                "SELECT item_id FROM item_shelves WHERE shelf_id = ?", (shelf_id,))}

        results = []
        for item_id, s in scored.items():
            it = items.get(item_id)
            if not it:
                continue
            # Explicit UI filters are hard filters...
            if (kind and it["kind"] != kind) or (source and it["source"] != source) \
                    or (status and it["status"] != status) \
                    or (shelf_members is not None and item_id not in shelf_members):
                continue
            # ...but hints parsed from the sentence only nudge the ranking.
            score, reasons = s["score"], []
            if hints.sources and it["source"] in hints.sources:
                score += 0.8
                reasons.append(f"from {it['site_name'] or it['source'].capitalize()}")
            if hints.kinds and it["kind"] in hints.kinds:
                score += 0.4
            if hints.time_window:
                tb = max(_time_boost(it["created_at"], hints.time_window),
                         _time_boost(it.get("source_date"), hints.time_window) * 0.8)
                if tb > 0:
                    score += 1.0 * tb
                    if tb > 0.5:
                        reasons.append(f"saved around {hints.time_label}")
            reasons.insert(0, self._why(it, s, query))
            results.append({"item": it, "score": round(score, 3), "similarity": round(s["sim"], 4),
                            "matched_via": s["via"], "reasons": reasons})
        results.sort(key=lambda r: -r["score"])
        results = results[:limit]
        return {"query": query, "hints": hints.as_dict(), "results": results,
                "confidence": self._confidence(results)}

    @staticmethod
    def _confidence(results: list[dict]) -> str:
        if not results:
            return "none"
        # Calibrated on the sample library: real matches stand clear of the runner-up
        # (gap 0.9-2.5), while queries with no true answer produce a flat top (gap < 0.3).
        top = results[0]["score"]
        gap = top - (results[1]["score"] if len(results) > 1 else 0.0)
        if top >= 2.5 and gap >= 0.8:
            return "high"
        if top >= 2.0 and gap >= 0.4:
            return "medium"
        return "low"  # Babel says "I couldn't find an exact match, but these are close"

    @staticmethod
    def _why(it: dict, s: dict, query: str) -> str:
        if s["via"] == "image":
            return "the picture itself looks like what you described"
        words = {w for w in re.findall(r"[a-z]{4,}", query.lower())}
        for a in it.get("annotations", []):
            if words & set(re.findall(r"[a-z]{4,}", a["body"].lower())):
                return "matches your note"
        if it["kind"] == "link":
            return "the page is about something similar"
        return "the text is about something similar"

    # ------------------------------------------------------------------ related
    def related(self, item_id: str, limit: int = 8) -> list[dict]:
        v = self.lib.index.get(item_id, "fused")
        if v is None:
            raise NotFound(item_id)
        ids, sims = self.lib.index.similarities(v, "fused")
        order = np.argsort(-sims)
        picked = [(ids[i], float(sims[i])) for i in order if ids[i] != item_id][:limit]
        items = self.lib.get_items([i for i, _ in picked])
        return [{"item": items[i], "similarity": round(s, 4), "near_duplicate": s > 0.97}
                for i, s in picked if i in items]

    # ------------------------------------------------------------------ shelves
    def _shelf_vector(self, shelf: dict, exclude_item: str | None = None) -> np.ndarray | None:
        key = (self.lib.embedder.name, shelf["name"], shelf["description"])
        name_vec = self._shelf_vec_cache.get(key)
        if name_vec is None:
            text = shelf["name"] + (f": {shelf['description']}" if shelf["description"] else "")
            name_vec = self.lib.embedder.embed_queries([text])[0]
            self._shelf_vec_cache[key] = name_vec
        members = [r["item_id"] for r in self.lib.db.all(
            "SELECT item_id FROM item_shelves WHERE shelf_id = ?", (shelf["id"],)) if r["item_id"] != exclude_item]
        vecs = [v for v in (self.lib.index.get(m, "fused") for m in members) if v is not None]
        if not vecs:
            return name_vec
        w = len(vecs) / (len(vecs) + 2.0)  # trust examples more as the shelf fills up
        return l2_normalize((1 - w) * name_vec + w * l2_normalize(np.mean(vecs, axis=0)))

    def shelf_suggestions(self, item_id: str, limit: int = 3) -> list[dict]:
        v = self.lib.index.get(item_id, "fused")
        if v is None:
            return []
        it = self.lib.get_item(item_id)
        on = {s["id"] for s in it["shelves"]}
        all_ids, mat = self.lib.index.matrix("fused")
        out = []
        for shelf in self.lib.list_shelves():
            if shelf["id"] in on:
                continue
            sv = self._shelf_vector(shelf, exclude_item=item_id)
            sim = float(v @ sv)
            # How unusually close is this item to the shelf, compared with the whole library?
            if len(all_ids) >= 5:
                lib_sims = mat @ sv
                rel = (sim - float(lib_sims.mean())) / max(float(lib_sims.std()), 0.02)
            else:
                rel = (sim - 0.2) * 10
            out.append({"shelf": shelf, "similarity": round(sim, 4), "score": round(rel, 3)})
        out.sort(key=lambda r: -r["score"])
        top = out[0]["score"] if out else 0
        for r in out:
            r["suggested"] = r["score"] >= 1.0 and r["score"] >= top - 1.0
        return out[:limit]

    # ------------------------------------------------------------------ reading rooms
    def recommend(self, brief: str, keep: list[str] | None = None, drop: list[str] | None = None,
                  limit: int = 24) -> list[dict]:
        """Project brief -> items, refined with 'more/less like this' (Rocchio feedback)."""
        keep, drop = keep or [], drop or []
        q = self.lib.embedder.embed_queries([brief])[0] if brief.strip() else np.zeros(self.lib.embedder.dim, np.float32)
        kv = [v for v in (self.lib.index.get(i, "fused") for i in keep) if v is not None]
        dv = [v for v in (self.lib.index.get(i, "fused") for i in drop) if v is not None]
        if kv:
            q = q + 0.7 * np.mean(kv, axis=0)
        if dv:
            q = q - 0.35 * np.mean(dv, axis=0)
        if not np.any(q):
            return []
        scored = self._score_vector(l2_normalize(q), modalities=("text", "image", "fused"))
        skip = set(keep) | set(drop)
        ranked = sorted(((i, s) for i, s in scored.items() if i not in skip), key=lambda x: -x[1]["score"])[:limit]
        items = self.lib.get_items([i for i, _ in ranked])
        return [{"item": items[i], "score": round(s["score"], 3), "matched_via": s["via"]}
                for i, s in ranked if i in items]

    # ------------------------------------------------------------------ map
    def map_points(self) -> list[dict]:
        """2D layout of the whole library (PCA) for the constellation view."""
        ids, mat = self.lib.index.matrix("fused")
        if len(ids) < 3:
            return [{"id": i, "x": 0.0, "y": 0.0} for i in ids]
        centered = mat - mat.mean(axis=0)
        _, _, vt = np.linalg.svd(centered, full_matrices=False)
        xy = centered @ vt[:2].T
        xy = (xy - xy.min(axis=0)) / np.maximum(np.ptp(xy, axis=0), 1e-6)
        return [{"id": i, "x": round(float(x), 4), "y": round(float(y), 4)} for i, (x, y) in zip(ids, xy)]
