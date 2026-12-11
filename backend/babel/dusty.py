"""The Dusty Shelf: forgotten saves packed small, so the library stays light for years.

It happens in gradual steps, and Babel only ever suggests them. Nothing moves without a click.

1. Notice. Babel suggests saves that are gathering dust: nobody has opened, noted or pinned them
   for a while (BABEL_DUST_AFTER_DAYS, 60 by default). Saves that are still close to what you've
   saved or opened lately (the same embeddings as search) are left alone, and pinned saves are
   never suggested. "Keep it" stops Babel suggesting that save again for a while.
2. Dust. Moving a save to the Dusty Shelf takes it out of the Stacks, the Returns Cart and shelf
   views, and packs it: the full-size picture and thumbnail are put aside (data/dusty/) and a small
   "dust jacket" picture (320 px) stands in. Everything that describes it stays: title,
   description, tags, alt text, text in the picture, notes, the link, dates, shelves and its
   embeddings. So search, the Help Desk and related items still find it. "Bring back" restores
   it as it was.
3. Clear. Originals that have been put aside for BABEL_DUST_GRACE_DAYS (30) can be cleared to free
   the space for good. Babel suggests it and you confirm. This is the one step that can't be fully
   undone: a cleared picture comes back as its dust jacket, and a link fetches its preview again.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

import numpy as np
from PIL import Image

from . import images as img
from .db import now
from .library import Library

log = logging.getLogger("babel.dusty")

DAY = 86400.0
JACKET_MAX = 320        # px, longest side
JACKET_QUALITY = 70
JACKET_ESTIMATE = 14_000  # bytes; for "frees about ..." before a jacket exists
RECENT_DAYS = 30        # what counts as "lately" for the interest signal
# z-scores of "similarity to the nearest recent save", against that same number for every save
STILL_RELEVANT_Z = 1.0  # closer to recent saves than most of the library: still in use
LONELY_Z = -0.5         # further than most: "unlike anything you've saved or opened lately"
NEAR_COPY = 0.97        # fused cosine similarity of a near-identical save


def _size(path: Path | None) -> int:
    try:
        return path.stat().st_size if path else 0
    except OSError:
        return 0


def _ago(days: float) -> str:
    if days < 14:
        return f"{max(1, round(days))} days ago"
    if days < 60:
        return f"{round(days / 7)} weeks ago"
    if days < 365:
        return f"{round(days / 30)} months ago"
    years = days / 365
    return "over a year ago" if years < 2 else f"{int(years)} years ago"


class DustyShelf:
    def __init__(self, library: Library):
        self.lib = library
        self.settings = library.settings
        self.fetch_link_thumb = self._fetch_link_thumb  # swappable in tests (network)

    # ------------------------------------------------------------------ noticing
    def suggestions(self, limit: int = 12, at: float | None = None) -> list[dict]:
        """Saves that look forgotten, most forgotten first, with the reasons Babel thinks so."""
        t = at or now()
        after = self.settings.dust_after_days
        rows = self.lib.db.all(
            "SELECT i.id, i.status, i.created_at, i.last_opened_at, i.open_count, i.image_path, "
            "i.thumb_path, i.dust_snooze_until, "
            "(SELECT MAX(a.created_at) FROM annotations a WHERE a.item_id = i.id) AS noted_at, "
            "(SELECT COUNT(*) FROM reading_room_items r JOIN reading_rooms rr ON rr.id = r.room_id "
            " WHERE r.item_id = i.id AND r.feedback = 1) AS pins "
            "FROM items i WHERE i.deleted_at IS NULL AND i.dusted_at IS NULL")
        for r in rows:
            r["last_seen"] = max(r["created_at"], r["last_opened_at"] or 0, r["noted_at"] or 0)
            r["idle"] = (t - r["last_seen"]) / DAY

        candidates = [r for r in rows if r["idle"] >= after and not r["pins"]
                      and (r["dust_snooze_until"] or 0) < t]
        if not candidates:
            return []

        # What the person is into lately, from the same vectors search uses.
        live_ids, mat = self.lib.index.matrix("fused")
        live = {r["id"] for r in rows}
        keep_rows = [n for n, i in enumerate(live_ids) if i in live]
        live_ids = [live_ids[n] for n in keep_rows]
        mat = mat[keep_rows] if len(keep_rows) else mat[:0]
        pos = {i: n for n, i in enumerate(live_ids)}
        # An old save is still "in use" if it's unusually close to something saved or opened
        # lately. Each save's similarity to its nearest recent save is compared with the same
        # number for every save in the library, so the cut-off adapts to the model and library.
        recent = [pos[r["id"]] for r in rows if r["idle"] <= RECENT_DAYS and r["id"] in pos]
        interest_z: dict[str, float] = {}
        if len(recent) >= 2 and len(live_ids) >= 5:
            to_recent = mat @ mat[recent].T            # every save x every recent save
            for k, n in enumerate(recent):
                to_recent[n, k] = -np.inf              # a save isn't its own neighbour
            nearest = to_recent.max(axis=1)
            mu, sd = float(nearest.mean()), max(float(nearest.std()), 0.02)
            for r in candidates:
                if r["id"] in pos:
                    interest_z[r["id"]] = (float(nearest[pos[r["id"]]]) - mu) / sd
        seen = {r["id"]: r["last_seen"] for r in rows}

        out = []
        for r in candidates:
            z = interest_z.get(r["id"])
            if z is not None and z >= STILL_RELEVANT_Z:
                continue  # old, but close to what they're saving now: not forgotten
            reasons = []
            if r["last_opened_at"] and r["last_opened_at"] >= (r["noted_at"] or 0):
                reasons.append(f"last opened {_ago(r['idle'])}")
            elif r["noted_at"]:
                reasons.append(f"last note {_ago(r['idle'])}, never opened" if not r["open_count"]
                               else f"last note {_ago(r['idle'])}")
            else:
                reasons.append(f"saved {_ago(r['idle'])}, never opened")
            if r["status"] == "cart":
                reasons.append("never shelved")
            if z is not None and z < LONELY_Z:
                reasons.append("unlike anything you've saved or opened lately")
            near = False
            if r["id"] in pos:
                sims = mat @ mat[pos[r["id"]]]
                near = any(s >= NEAR_COPY and i != r["id"] and seen.get(i, 0) > r["last_seen"]
                           for i, s in zip(live_ids, sims))
                if near:
                    reasons.append("a newer near-copy is in your library")
            score = (r["idle"] / after + (0.75 if not r["open_count"] else 0.0)
                     + (0.5 if r["status"] == "cart" else 0.0) + (1.0 if near else 0.0)
                     - 0.3 * (z or 0.0))
            media = _size(self._media(r["image_path"])) + _size(self._media(r["thumb_path"]))
            frees = max(0, media - min(media, JACKET_ESTIMATE)) if r["image_path"] else 0
            out.append({"id": r["id"], "idle_days": int(r["idle"]), "reasons": reasons,
                        "frees_bytes": frees, "score": round(score, 3)})
        out.sort(key=lambda s: -s["score"])
        out = out[:limit]
        items = self.lib.get_items([s["id"] for s in out])
        return [{"item": items[s.pop("id")], **s} for s in out if s["id"] in items]

    def keep(self, item_id: str, days: float | None = None) -> dict:
        """"Keep it": don't suggest this save for the Dusty Shelf again for a while."""
        self.lib.get_item(item_id)
        until = now() + (days or self.settings.dust_after_days) * DAY
        with self.lib.db.tx() as c:
            c.execute("UPDATE items SET dust_snooze_until = ? WHERE id = ?", (until, item_id))
        return self.lib.get_item(item_id)

    def unkeep(self, item_id: str) -> dict:
        with self.lib.db.tx() as c:
            c.execute("UPDATE items SET dust_snooze_until = NULL WHERE id = ?", (item_id,))
        return self.lib.get_item(item_id)

    # ------------------------------------------------------------------ dusting
    def dust(self, item_id: str) -> dict:
        """Move a save to the Dusty Shelf and pack its pictures small. Undo with bring_back()."""
        it = self.lib.get_item(item_id)
        if it["dusted_at"]:
            return it
        media = self.settings.media_dir
        files = {k: it[k] for k in ("image_path", "thumb_path") if it[k]}
        before = sum(_size(media / p) for p in files.values())
        record = {"packed_from": files, "held": {}, "before_bytes": before, "jacket_bytes": 0,
                  "held_bytes": 0, "cleared_at": None}
        image_path, thumb_path = it["image_path"], it["thumb_path"]
        jacket = f"thumbs/{item_id}-jacket.webp"
        source = self.lib.picture_file(it)
        if source and before and jacket not in files.values():
            with Image.open(source) as f:
                img.save_webp(f.convert("RGB"), JACKET_MAX, media / jacket, JACKET_QUALITY)
            jacket_bytes = _size(media / jacket)
            if jacket_bytes < before:  # worth it: put the originals aside
                for key, rel in files.items():
                    self._move(media / rel, self.settings.dust_dir / rel)
                    record["held"][key] = rel
                record["held_bytes"] = sum(_size(self.settings.dust_dir / p) for p in record["held"].values())
                record["jacket_bytes"] = jacket_bytes
                image_path, thumb_path = None, jacket
            else:  # already tiny (e.g. a link with a small preview): leave it as it is
                (media / jacket).unlink(missing_ok=True)
        with self.lib.db.tx() as c:
            c.execute("UPDATE items SET dusted_at = ?, dust = ?, image_path = ?, thumb_path = ? WHERE id = ?",
                      (now(), json.dumps(record), image_path, thumb_path, item_id))
        return self.lib.get_item(item_id)

    def bring_back(self, item_id: str, snooze: bool = True) -> dict:
        """Take a save off the Dusty Shelf. If its originals are still put aside, it comes back
        exactly as it was; if they were cleared, it keeps its dust jacket (links re-fetch).
        snooze: don't suggest it again for a while (False when undoing a move just made)."""
        it = self.lib.get_item(item_id)
        if not it["dusted_at"]:
            return it
        record = it["dust"] or {}
        held = record.get("held") or {}
        media, dust_dir = self.settings.media_dir, self.settings.dust_dir
        paths = {"image_path": it["image_path"], "thumb_path": it["thumb_path"]}
        jacket = it["thumb_path"] if (it["thumb_path"] or "").endswith("-jacket.webp") else None
        restored = []
        for key, rel in held.items():
            if (dust_dir / rel).exists():
                self._move(dust_dir / rel, media / rel)
                paths[key] = rel
                restored.append(key)
        cleared = bool(record.get("cleared_at")) or len(restored) < len(held)
        if cleared and it["kind"] == "link" and it.get("url") and "thumb_path" not in restored:
            fetched = self.fetch_link_thumb(item_id, it["url"])
            if fetched:
                paths["thumb_path"] = fetched
                restored.append("thumb_path")
        if jacket and paths["thumb_path"] != jacket:
            (media / jacket).unlink(missing_ok=True)
        # A cleared picture stays small; remember since when, so the item page can say so.
        keep_note = json.dumps({"small_since": record.get("cleared_at") or now()}) \
            if cleared and paths["thumb_path"] == jacket else None
        with self.lib.db.tx() as c:
            c.execute("UPDATE items SET dusted_at = NULL, dust = ?, image_path = ?, thumb_path = ?, "
                      "dust_snooze_until = ? WHERE id = ?",
                      (keep_note, paths["image_path"], paths["thumb_path"],
                       now() + self.settings.dust_after_days * DAY if snooze else it["dust_snooze_until"],
                       item_id))
        return self.lib.get_item(item_id)

    # ------------------------------------------------------------------ clearing
    def clear(self, ids: list[str] | None = None, at: float | None = None) -> dict:
        """Delete put-aside originals for good. ids=None: those past the grace period (what Babel
        suggests). Explicit ids: those saves, whatever their age (the person chose them)."""
        t = at or now()
        cutoff = t - self.settings.dust_grace_days * DAY
        done, freed = [], 0
        for it in self._dusty_rows():
            record = it["dust"] or {}
            if not record.get("held"):
                continue
            if ids is None and it["dusted_at"] > cutoff:
                continue
            if ids is not None and it["id"] not in ids:
                continue
            for rel in record["held"].values():
                p = self.settings.dust_dir / rel
                freed += _size(p)
                p.unlink(missing_ok=True)
            record.update(held={}, cleared_at=t, freed_bytes=record.get("held_bytes", 0), held_bytes=0)
            with self.lib.db.tx() as c:
                c.execute("UPDATE items SET dust = ? WHERE id = ?", (json.dumps(record), it["id"]))
            done.append(it["id"])
        return {"cleared": done, "freed_bytes": freed}

    # ------------------------------------------------------------------ overview
    def overview(self, at: float | None = None) -> dict:
        t = at or now()
        grace = self.settings.dust_grace_days
        items = self.lib.list_items(dusty=True, sort="recently-dusted", limit=500)["items"]
        held = packed = freed = 0
        clearable, clearable_bytes = [], 0
        for it in items:
            d = it["dust"] or {}
            h = d.get("held_bytes", 0) if d.get("held") else 0
            held += h
            freed += d.get("freed_bytes", 0)
            packed += max(0, d.get("before_bytes", 0) - d.get("jacket_bytes", 0)) if (d.get("held") or d.get("cleared_at")) else 0
            it["clear_after"] = it["dusted_at"] + grace * DAY if h else None
            if h and it["dusted_at"] <= t - grace * DAY:
                clearable.append(it["id"])
                clearable_bytes += h
        return {"items": items, "count": len(items), "packed_bytes": packed, "held_bytes": held,
                "freed_bytes": freed, "clearable": {"ids": clearable, "bytes": clearable_bytes},
                "media_bytes": _dir_size(self.settings.media_dir),
                "after_days": self.settings.dust_after_days, "grace_days": grace}

    # ------------------------------------------------------------------ helpers
    def _dusty_rows(self) -> list[dict]:
        return self.lib.list_items(dusty=True, limit=100_000)["items"]

    def _media(self, rel: str | None) -> Path | None:
        return self.settings.media_dir / rel if rel else None

    @staticmethod
    def _move(src: Path, dst: Path) -> None:
        if not src.exists():
            return
        dst.parent.mkdir(parents=True, exist_ok=True)
        os.replace(src, dst)

    def _fetch_link_thumb(self, item_id: str, url: str) -> str | None:
        """Best effort: download a link's preview picture again after its original was cleared."""
        from .library import _download_image
        from .linkpreview import fetch_preview
        try:
            prev = fetch_preview(url)
            if not prev.image_url:
                return None
            rel = f"thumbs/{item_id}.webp"
            img.save_webp(img.open_image(_download_image(prev.image_url)), img.THUMB_MAX,
                          self.settings.media_dir / rel, 80)
            return rel
        except Exception as exc:
            log.info("Couldn't fetch the preview for %s again: %s", url, exc)
            return None


def _dir_size(root: Path) -> int:
    total = 0
    for dirpath, _, names in os.walk(root):
        for n in names:
            total += _size(Path(dirpath) / n)
    return total
