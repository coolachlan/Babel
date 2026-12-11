"""The library service: ingestion, storage, embeddings and shelves in one place.

The API layer calls into this; nothing here knows about HTTP.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import numpy as np

from . import images as img
from . import ocr
from .config import Settings
from .db import Database, item_row_to_dict, new_id, now
from .embedder import Doc, Embedder
from .linkpreview import USER_AGENT, fetch_preview, normalize_url
from .tags import Tagger, describe_image
from .vector_index import VectorIndex

log = logging.getLogger("babel.library")

TEXT_EXTS = {".txt", ".md", ".markdown"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".tif", ".tiff", ".heic"}
MAX_REMOTE_IMAGE = 8 * 1024 * 1024


class NotFound(Exception):
    pass


@dataclass
class SaveResult:
    item: dict
    duplicate: bool = False
    possible_duplicate_of: str | None = None


_BORING_TITLE = re.compile(r"^(img|image|dsc|dscn|pxl|photo|screenshot|screen shot|scan|signal|whatsapp)[\s_\-]", re.I)


def title_from_filename(name: str) -> str:
    stem = Path(name).stem
    return re.sub(r"[_\-]+", " ", stem).strip() or "Untitled"


def _main_text(it: dict) -> "ocr.ImageText | None":
    """The picture's own words, if OCR found that they're its main part."""
    if it.get("kind") != "image":
        return None
    found = ocr.ImageText.from_dict(it.get("image_text"))
    return found if found and found.main and found.lines else None


def is_meaningful_title(title: str) -> bool:
    if not title or _BORING_TITLE.match(title):
        return False
    words = [w for w in re.findall(r"[A-Za-z]+", title) if len(w) >= 3]
    return len(words) >= 2


class Library:
    def __init__(self, settings: Settings, db: Database, embedder: Embedder):
        self.settings = settings
        self.db = db
        self.embedder = embedder
        self.index = VectorIndex(embedder.dim)
        self.tagger = Tagger(db, embedder)
        self.read_image_text = ocr.read_text  # swappable in tests
        self.index.load(db, embedder.name)

    # ------------------------------------------------------------------ reading
    def get_item(self, item_id: str, include_deleted: bool = False) -> dict:
        row = self.db.one("SELECT * FROM items WHERE id = ?", (item_id,))
        if not row or (row["deleted_at"] and not include_deleted):
            raise NotFound(item_id)
        return self._hydrate([row])[0]

    def get_items(self, ids: list[str]) -> dict[str, dict]:
        if not ids:
            return {}
        q = ",".join("?" * len(ids))
        rows = self.db.all(f"SELECT * FROM items WHERE id IN ({q}) AND deleted_at IS NULL", tuple(ids))
        return {d["id"]: d for d in self._hydrate(rows)}

    def list_items(self, *, status: str | None = None, kind: str | None = None,
                   source: str | None = None, shelf_id: str | None = None, tag: str | None = None,
                   text: str | None = None, sort: str = "newest", limit: int = 60,
                   offset: int = 0, deleted: bool = False, dusty: bool | None = False) -> dict:
        """dusty: False = the library as usual (Dusty Shelf hidden), True = only the Dusty Shelf,
        None = both."""
        where, args = ["i.deleted_at IS NOT NULL" if deleted else "i.deleted_at IS NULL"], []
        if dusty is not None and not deleted:
            where.append("i.dusted_at IS NOT NULL" if dusty else "i.dusted_at IS NULL")
        if status:
            where.append("i.status = ?"); args.append(status)
        if kind:
            where.append("i.kind = ?"); args.append(kind)
        if source:
            where.append("i.source = ?"); args.append(source)
        if shelf_id:
            where.append("i.id IN (SELECT item_id FROM item_shelves WHERE shelf_id = ?)"); args.append(shelf_id)
        if tag:
            where.append("EXISTS (SELECT 1 FROM json_each(i.tags) WHERE json_extract(value,'$.tag') = ?)")
            args.append(tag)
        if text:
            where.append("(i.title LIKE ? OR i.description LIKE ? OR i.body_text LIKE ?)")
            args += [f"%{text}%"] * 3
        order = {
            "newest": "i.created_at DESC",
            "oldest": "i.created_at ASC",
            "title": "i.title COLLATE NOCASE ASC",
            "recently-opened": "COALESCE(i.last_opened_at, 0) DESC",
            "least-opened": "i.open_count ASC, i.created_at ASC",
            "recently-dusted": "COALESCE(i.dusted_at, 0) DESC",
        }.get(sort, "i.created_at DESC")
        w = " AND ".join(where)
        total = self.db.one(f"SELECT COUNT(*) AS n FROM items i WHERE {w}", tuple(args))["n"]
        rows = self.db.all(f"SELECT * FROM items i WHERE {w} ORDER BY {order} LIMIT ? OFFSET ?",
                           tuple(args) + (limit, offset))
        return {"total": total, "items": self._hydrate(rows)}

    def _hydrate(self, rows: list[dict]) -> list[dict]:
        items = [item_row_to_dict(r) for r in rows]
        if not items:
            return items
        ids = [i["id"] for i in items]
        q = ",".join("?" * len(ids))
        notes: dict[str, list] = {}
        for a in self.db.all(f"SELECT * FROM annotations WHERE item_id IN ({q}) ORDER BY created_at", tuple(ids)):
            notes.setdefault(a["item_id"], []).append(a)
        shelves: dict[str, list] = {}
        for s in self.db.all(
            f"SELECT s.id, s.name, s.color, s.icon, x.item_id, x.added_by FROM item_shelves x "
            f"JOIN shelves s ON s.id = x.shelf_id WHERE x.item_id IN ({q}) ORDER BY s.name", tuple(ids)):
            shelves.setdefault(s.pop("item_id"), []).append(s)
        for it in items:
            it["annotations"] = notes.get(it["id"], [])
            it["shelves"] = shelves.get(it["id"], [])
            it["thumb_url"] = f"/media/{it['thumb_path']}" if it["thumb_path"] else None
            it["image_url"] = f"/media/{it['image_path']}" if it["image_path"] else None
            it["alt_text"] = self.alt_text(it)
            it["display_title"] = self.display_title(it)
            it["embedded"] = self.index.get(it["id"]) is not None
        return items

    @staticmethod
    def display_title(it: dict) -> str:
        """Camera filenames like IMG_2041 mean nothing; show what's in the picture instead."""
        if it["kind"] == "link" and _placeholder_link_title(it):
            # e.g. Instagram without a login just says "Instagram": use the picture, then the note
            tags = [t["tag"] for t in it["tags"] if t["tag"] != "screenshot"][:3]
            site = it.get("site_name") or _SITE_NAMES.get(it["source"]) or (
                "Link" if it["source"] == "web" else it["source"].capitalize())
            if tags and it.get("thumb_path"):
                return f"{site}: {', '.join(tags)}"
            notes = it.get("annotations") or []
            if notes:
                return f"{site}: {_first_line(notes[0]['body'])}"
            if it.get("author"):
                return f"{site} by {it['author']}"
        if it["kind"] != "image" or is_meaningful_title(it["title"]) or it.get("title_edited"):
            return it["title"] or it.get("url") or "Untitled"
        if it["description_edited"] and it["description"]:
            return it["description"][:70] + ("…" if len(it["description"]) > 70 else "")
        kind = "Screenshot" if it["source"] == "screenshot" else "Photo"
        text = _main_text(it)
        if text and text.headline:  # a screenshot of a note is best named by what it says
            return f"{kind}: “{text.headline}”"
        tags = [t["tag"] for t in it["tags"]][:3]
        return f"{kind}: {', '.join(tags)}" if tags else it["title"]

    @staticmethod
    def alt_text(it: dict) -> str:
        if it["description"] and it["description_edited"]:
            return it["description"]
        tags = [t["tag"] for t in it["tags"]]
        base = it["title"] if is_meaningful_title(it["title"]) else it["kind"].capitalize()
        text = _main_text(it)
        if text:  # screen readers get the words, not just "screenshot, document"
            kind = "Screenshot" if it["source"] == "screenshot" else "Image"
            return f"{kind} with the text: “{text.snippet(300)}”"
        return f"{base}" + (f" — {', '.join(tags)}" if tags else "")

    # ------------------------------------------------------------------ ingestion
    def add_text(self, text: str, title: str | None = None, note: str | None = None) -> SaveResult:
        text = text.strip()
        if not text:
            raise ValueError("Nothing to save")
        # A pasted link is a link, not a note.
        if re.fullmatch(r"https?://\S+", text):
            return self.add_link(text, note=note)
        title = (title or "").strip() or _first_line(text)
        dup = self.db.one("SELECT id FROM items WHERE kind='text' AND body_text = ? AND deleted_at IS NULL", (text,))
        if dup:
            return SaveResult(self.get_item(dup["id"]), duplicate=True)
        item_id = self._insert(kind="text", title=title, body_text=text, source="note",
                               description=_summarize(text))
        return self._finish(item_id, note)

    def add_link(self, url: str, note: str | None = None, picture: bytes | None = None,
                 page_text: str | None = None) -> SaveResult:
        """Save a link with its preview. `picture` (e.g. a phone screenshot of the reel) stands in
        when the site gives Babel no preview image, as Instagram usually does without a login.
        `page_text` is text read off that screenshot; it's searchable like page text."""
        canonical = normalize_url(url)
        page_text = re.sub(r"\s+", " ", page_text or "").strip()
        dup = self._find_link(canonical)
        if dup:
            return self._link_again(dup, note, picture, page_text)
        prev = fetch_preview(url)
        if prev.canonical_url != canonical:  # a share link that led to a page already saved
            dup = self._find_link(prev.canonical_url)
            if dup:
                return self._link_again(dup, note, picture, page_text)
            canonical = prev.canonical_url
        item_id = new_id()
        thumb_path = image_path = None
        width = height = None
        shot_image = None
        if prev.image_url:
            try:
                data = _download_image(prev.image_url)
                im = img.open_image(data)
                thumb_path = f"thumbs/{item_id}.webp"
                width, height = img.save_webp(im, img.THUMB_MAX, self.settings.media_dir / thumb_path, 80)
            except Exception as exc:
                log.info("No thumbnail for %s: %s", url, exc)
        if not thumb_path and picture:
            shot = self._picture_thumb(item_id, picture)
            if shot:
                shot_image, thumb_path, width, height = shot
        if page_text:
            prev.body_text = f"{prev.body_text} {page_text}".strip()[:3000]
        published = None
        if prev.published:
            try:
                published = datetime.fromisoformat(prev.published.replace("Z", "+00:00")).timestamp()
            except ValueError:
                pass
        self._insert(item_id=item_id, kind="link", title=prev.title, description=prev.description,
                     body_text=prev.body_text, url=prev.url, canonical_url=canonical, source=prev.source,
                     site_name=prev.site_name, author=prev.author, thumb_path=thumb_path,
                     image_path=image_path, width=width, height=height, source_date=published)
        return self._finish(item_id, note, image=shot_image)

    def _find_link(self, canonical: str) -> dict | None:
        return self.db.one("SELECT id, thumb_path, body_text FROM items WHERE canonical_url = ? "
                           "AND deleted_at IS NULL", (canonical,))

    def _link_again(self, dup: dict, note: str | None, picture: bytes | None, page_text: str) -> SaveResult:
        """A link that's already saved: keep the new note, and fill in what the first save lacked
        (sharing it again with a screenshot adds the picture)."""
        if note:
            self.add_annotation(dup["id"], note)
        shot = self._picture_thumb(dup["id"], picture) if picture and not dup["thumb_path"] else None
        new_text = page_text if page_text and not dup["body_text"] else None
        if shot or new_text:
            with self.db.tx() as c:
                if shot:
                    c.execute("UPDATE items SET thumb_path = ?, width = ?, height = ? WHERE id = ?",
                              (shot[1], shot[2], shot[3], dup["id"]))
                if new_text:
                    c.execute("UPDATE items SET body_text = ? WHERE id = ?", (new_text[:3000], dup["id"]))
            self.embed_item(dup["id"], image=shot[0] if shot else None, auto_tag=True)
        return SaveResult(self.get_item(dup["id"]), duplicate=True)

    def _picture_thumb(self, item_id: str, data: bytes):
        """Save a shared picture as an item's thumbnail: (image, path, width, height), or None."""
        try:
            im = img.open_image(data)
        except Exception as exc:
            log.info("Couldn't read the shared picture for %s: %s", item_id, exc)
            return None
        path = f"thumbs/{item_id}.webp"
        w, h = img.save_webp(im, img.THUMB_MAX, self.settings.media_dir / path, 80)
        return im, path, w, h

    def add_file(self, filename: str, data: bytes, note: str | None = None) -> SaveResult:
        ext = Path(filename).suffix.lower()
        if ext in TEXT_EXTS:
            return self.add_text(data.decode("utf-8", errors="replace"),
                                 title=title_from_filename(filename), note=note)
        if ext not in IMAGE_EXTS and not _looks_like_image(data):
            raise ValueError(f"Babel can't shelve {ext or 'that'} files yet (images and text for now)")
        digest = img.sha256(data)
        dup = self.db.one("SELECT id FROM items WHERE sha256 = ? AND deleted_at IS NULL", (digest,))
        if dup:
            if note:
                self.add_annotation(dup["id"], note)
            return SaveResult(self.get_item(dup["id"]), duplicate=True)
        try:
            im = img.open_image(data)
        except Exception as exc:
            raise ValueError(f"Couldn't read that image ({type(exc).__name__})") from exc
        dh = img.dhash(im)
        near = None
        for r in self.db.all("SELECT id, dhash FROM items WHERE dhash IS NOT NULL AND deleted_at IS NULL"):
            if img.hamming(dh, r["dhash"]) <= 4:
                near = r["id"]
                break
        item_id = new_id()
        thumb_path, image_path = f"thumbs/{item_id}.webp", f"images/{item_id}.webp"
        img.save_webp(im, img.THUMB_MAX, self.settings.media_dir / thumb_path, 80)
        w, h = img.save_webp(im, img.READING_MAX, self.settings.media_dir / image_path, 85)
        title = title_from_filename(filename)
        source = "screenshot" if re.match(r"(?i)screen ?shot", title) else "upload"
        self._insert(item_id=item_id, kind="image", title=title, source=source,
                     thumb_path=thumb_path, image_path=image_path, width=w, height=h,
                     sha256=digest, dhash=dh, source_date=img.exif_datetime(data))
        self._store_image_text(item_id, self.read_image_text(im))
        res = self._finish(item_id, note, image=im)
        res.possible_duplicate_of = near
        return res

    def _insert(self, item_id: str | None = None, **fields) -> str:
        item_id = item_id or new_id()
        t = now()
        fields.update(id=item_id, created_at=fields.pop("created_at", t), updated_at=t)
        cols = ",".join(fields)
        with self.db.tx() as c:
            c.execute(f"INSERT INTO items ({cols}) VALUES ({','.join('?' * len(fields))})",
                      tuple(fields.values()))
        return item_id

    def _finish(self, item_id: str, note: str | None, image=None) -> SaveResult:
        if note and note.strip():
            with self.db.tx() as c:
                c.execute("INSERT INTO annotations(id, item_id, body, created_at) VALUES (?,?,?,?)",
                          (new_id(), item_id, note.strip(), now()))
        self.embed_item(item_id, image=image, auto_tag=True)
        return SaveResult(self.get_item(item_id))

    # ------------------------------------------------------------------ embeddings
    def _text_doc(self, it: dict) -> Doc | None:
        notes = " ".join(a["body"] for a in it.get("annotations", []))
        user_tags = ", ".join(t["tag"] for t in it["tags"] if t.get("by") == "user")
        if it["kind"] == "image":
            desc = it["description"] if it["description_edited"] else ""
            title = it["title"] if is_meaningful_title(it["title"]) else ""
            text_in_it = _main_text(it)
            if not title and text_in_it and text_in_it.headline:
                title = text_in_it.headline
            # body_text holds the picture's own words when they're its main part (see _store_image_text)
            text = " ".join(x for x in (desc, it["body_text"], notes, user_tags) if x)
            if not (title or text):
                return None  # nothing but pixels: rely on the image vector
            return Doc(text=text or title, title=title or None)
        # A "Looks like: ..." description is generated from the picture's own tags; embedding it
        # as text would just echo the image vector back, so leave it out.
        desc = "" if _generated_link_description(it) else it["description"]
        parts = [desc, it["body_text"][:2000], notes,
                 f"Saved from {it['site_name'] or it['source']}" if it["kind"] == "link" else "",
                 f"by {it['author']}" if it.get("author") else "", user_tags]
        return Doc(text=" ".join(p for p in parts if p) or it["title"], title=it["title"] or None)

    def embed_item(self, item_id: str, image=None, auto_tag: bool = False) -> None:
        it = self.get_item(item_id, include_deleted=True)
        vecs: dict[str, np.ndarray] = {}
        doc = self._text_doc(it)
        if doc:
            vecs["text"] = self.embedder.embed_documents([doc])[0]
        if image is None:
            source = self.picture_file(it)
            if source:
                from PIL import Image
                with Image.open(source) as f:
                    image = f.convert("RGB")
        if image is not None:
            vecs["image"] = self.embedder.embed_images([image])[0]

        model = self.embedder.name
        with self.db.tx() as c:
            c.execute("DELETE FROM embeddings WHERE item_id = ? AND model = ?", (item_id, model))
            c.executemany("INSERT INTO embeddings(item_id, modality, model, vector) VALUES (?,?,?,?)",
                          [(item_id, m, model, v.astype(np.float32).tobytes()) for m, v in vecs.items()])
        if not it["deleted_at"]:
            self.index.set_item(item_id, vecs)

        if auto_tag:
            self._auto_tag(it, vecs)

    def picture_file(self, it: dict) -> Path | None:
        """The best copy of an item's picture on disk. A save on the Dusty Shelf shows a small
        dust jacket, but its put-aside original (if not cleared yet) is better for embedding."""
        held = (it.get("dust") or {}).get("held") or {}
        candidates = [(self.settings.media_dir, it.get("image_path")),
                      (self.settings.dust_dir, held.get("image_path")),
                      (self.settings.dust_dir, held.get("thumb_path")),
                      (self.settings.media_dir, it.get("thumb_path"))]
        for base, rel in candidates:
            if rel and (base / rel).exists():
                return base / rel
        return None

    def _auto_tag(self, it: dict, vecs: dict[str, np.ndarray]) -> None:
        found: list[str] = []
        if "image" in vecs:
            found += self.tagger.tags_for(vecs["image"], "image")
        if "text" in vecs:
            found += [t for t in self.tagger.tags_for(vecs["text"], "text", k=4) if t not in found]
        user = [t for t in it["tags"] if t.get("by") == "user"]
        removed = set(it.get("removed_tags") or [])
        tags = user + [{"tag": t, "by": "auto"} for t in found[:8]
                       if t not in removed and t not in {u["tag"] for u in user}]
        desc = it["description"]
        if it["kind"] == "image" and not it["description_edited"]:
            desc = describe_image([t["tag"] for t in tags])
            text = _main_text(it)
            if text:  # lead with what the picture says; keep "Looks like" for what it shows
                looks = desc if tags else ""
                desc = f"Text in it: “{text.snippet()}”" + (f"\n{looks}" if looks else "")
        elif (it["kind"] == "link" and "image" in vecs and tags
              and (not desc or _generated_link_description(it))):
            desc = describe_image([t["tag"] for t in tags if t["tag"] != "screenshot"])
        with self.db.tx() as c:
            c.execute("UPDATE items SET tags = ?, description = ? WHERE id = ?",
                      (json.dumps(tags), desc, it["id"]))

    # ------------------------------------------------------------------ text in pictures
    def _store_image_text(self, item_id: str, found: "ocr.ImageText | None") -> bool:
        """Keep what OCR read. Only text that is the main part of the picture becomes searchable
        body text (and, via _auto_tag / display_title, the description and title); a sign in the
        background or a watermark is recorded but otherwise ignored. Returns True if the
        searchable text changed."""
        if found is None:  # OCR not installed: leave it for a later run
            return False
        body = found.text if found.main else ""
        old = self.db.one("SELECT body_text FROM items WHERE id = ?", (item_id,))
        with self.db.tx() as c:
            c.execute("UPDATE items SET image_text = ?, body_text = ? WHERE id = ?",
                      (json.dumps(found.as_dict()), body, item_id))
        return (old or {}).get("body_text", "") != body

    def images_missing_text(self) -> list[str]:
        rows = self.db.all("SELECT id, image_text FROM items WHERE kind = 'image' AND deleted_at IS NULL "
                           "AND image_path IS NOT NULL")
        out = []
        for r in rows:
            try:
                version = json.loads(r["image_text"]).get("version", 0) if r["image_text"] else -1
            except (TypeError, ValueError):
                version = -1
            if version < ocr.VERSION:
                out.append(r["id"])
        return out

    def read_text_in_images(self, ids: list[str] | None = None, progress=None) -> int:
        """Read (or re-read) the text in saved pictures; re-embed the ones whose words changed."""
        ids = self.images_missing_text() if ids is None else ids
        from PIL import Image

        done = 0
        for item_id in ids:
            it = self.get_item(item_id)
            path = self.settings.media_dir / (it["image_path"] or "")
            if not it["image_path"] or not path.exists():
                continue
            with Image.open(path) as f:
                found = self.read_image_text(f.convert("RGB"))
            if found is None:
                break  # OCR unavailable; try again next start
            if self._store_image_text(item_id, found) or found.main:
                self.embed_item(item_id, auto_tag=True)
            done += 1
            if progress:
                progress(done)
        return done

    def missing_embeddings(self) -> list[str]:
        rows = self.db.all(
            "SELECT id FROM items WHERE deleted_at IS NULL AND id NOT IN "
            "(SELECT item_id FROM embeddings WHERE model = ?)", (self.embedder.name,))
        return [r["id"] for r in rows]

    def reindex(self, ids: list[str] | None = None, retag: bool = True) -> int:
        ids = self.missing_embeddings() if ids is None else ids
        for n, item_id in enumerate(ids, 1):
            try:
                self.embed_item(item_id, auto_tag=retag)
            except Exception:
                log.exception("Failed to embed %s", item_id)
            if n % 25 == 0:
                log.info("Re-indexed %d/%d", n, len(ids))
        return len(ids)

    # ------------------------------------------------------------------ editing
    def update_item(self, item_id: str, *, title: str | None = None, description: str | None = None,
                    tags: list[str] | None = None) -> dict:
        it = self.get_item(item_id)
        sets, args = [], []
        if title is not None:
            sets.append("title = ?"); args.append(title.strip())
        if description is not None:
            sets += ["description = ?", "description_edited = 1"]; args.append(description.strip())
        if tags is not None:
            clean = []
            for t in tags:
                t = t.strip().lower()
                if t and t not in clean:
                    clean.append(t)
            old = {x["tag"]: x["by"] for x in it["tags"]}
            sets.append("tags = ?")
            args.append(json.dumps([{"tag": t, "by": old.get(t, "user")} for t in clean]))
        if not sets:
            return it
        sets.append("updated_at = ?"); args.append(now())
        with self.db.tx() as c:
            c.execute(f"UPDATE items SET {', '.join(sets)} WHERE id = ?", tuple(args) + (item_id,))
        self.embed_item(item_id)  # text changed -> re-embed so search reflects edits
        return self.get_item(item_id)

    def add_annotation(self, item_id: str, body: str) -> dict:
        self.get_item(item_id)
        if not body.strip():
            raise ValueError("Empty note")
        with self.db.tx() as c:
            c.execute("INSERT INTO annotations(id, item_id, body, created_at) VALUES (?,?,?,?)",
                      (new_id(), item_id, body.strip(), now()))
        self.embed_item(item_id)
        return self.get_item(item_id)

    def delete_annotation(self, annotation_id: str) -> dict:
        row = self.db.one("SELECT item_id FROM annotations WHERE id = ?", (annotation_id,))
        if not row:
            raise NotFound(annotation_id)
        with self.db.tx() as c:
            c.execute("DELETE FROM annotations WHERE id = ?", (annotation_id,))
        self.embed_item(row["item_id"])
        return self.get_item(row["item_id"])

    def delete_item(self, item_id: str) -> None:
        self.get_item(item_id)
        with self.db.tx() as c:
            c.execute("UPDATE items SET deleted_at = ? WHERE id = ?", (now(), item_id))
        self.index.remove_item(item_id)

    def restore_item(self, item_id: str) -> dict:
        self.get_item(item_id, include_deleted=True)
        with self.db.tx() as c:
            c.execute("UPDATE items SET deleted_at = NULL WHERE id = ?", (item_id,))
        self.embed_item(item_id)
        return self.get_item(item_id)

    def mark_opened(self, item_id: str) -> dict:
        with self.db.tx() as c:
            c.execute("UPDATE items SET last_opened_at = ?, open_count = open_count + 1 WHERE id = ?",
                      (now(), item_id))
        return self.get_item(item_id)

    # ------------------------------------------------------------------ shelves
    def list_shelves(self) -> list[dict]:
        return self.db.all(
            "SELECT s.*, (SELECT COUNT(*) FROM item_shelves x JOIN items i ON i.id = x.item_id "
            " WHERE x.shelf_id = s.id AND i.deleted_at IS NULL AND i.dusted_at IS NULL) AS item_count, "
            "(SELECT COUNT(*) FROM item_shelves x JOIN items i ON i.id = x.item_id "
            " WHERE x.shelf_id = s.id AND i.deleted_at IS NULL AND i.dusted_at IS NOT NULL) AS dusty_count, "
            "(SELECT i.thumb_path FROM item_shelves x JOIN items i ON i.id = x.item_id "
            " WHERE x.shelf_id = s.id AND i.deleted_at IS NULL AND i.dusted_at IS NULL AND i.thumb_path IS NOT NULL "
            " ORDER BY x.added_at DESC LIMIT 1) AS cover_path "
            "FROM shelves s ORDER BY s.name COLLATE NOCASE")

    def get_shelf(self, shelf_id: str) -> dict:
        s = next((s for s in self.list_shelves() if s["id"] == shelf_id), None)
        if not s:
            raise NotFound(shelf_id)
        return s

    def create_shelf(self, name: str, description: str = "", color: str = "green",
                     icon: str = "book", auto_sort: bool = False) -> dict:
        if not name.strip():
            raise ValueError("A shelf needs a name")
        sid = new_id()
        with self.db.tx() as c:
            c.execute("INSERT INTO shelves(id, name, description, color, icon, auto_sort, created_at) "
                      "VALUES (?,?,?,?,?,?,?)",
                      (sid, name.strip(), description.strip(), color, icon, int(auto_sort), now()))
        return self.get_shelf(sid)

    def update_shelf(self, shelf_id: str, **fields) -> dict:
        self.get_shelf(shelf_id)
        allowed = {k: v for k, v in fields.items()
                   if k in ("name", "description", "color", "icon", "auto_sort") and v is not None}
        if "auto_sort" in allowed:
            allowed["auto_sort"] = int(allowed["auto_sort"])
        if allowed:
            with self.db.tx() as c:
                c.execute(f"UPDATE shelves SET {', '.join(f'{k} = ?' for k in allowed)} WHERE id = ?",
                          tuple(allowed.values()) + (shelf_id,))
        return self.get_shelf(shelf_id)

    def delete_shelf(self, shelf_id: str) -> None:
        members = [r["item_id"] for r in self.db.all("SELECT item_id FROM item_shelves WHERE shelf_id = ?", (shelf_id,))]
        with self.db.tx() as c:
            c.execute("DELETE FROM shelves WHERE id = ?", (shelf_id,))
        for item_id in members:
            self._refresh_status(item_id)

    def shelve(self, item_id: str, shelf_id: str, added_by: str = "user") -> dict:
        self.get_item(item_id); self.get_shelf(shelf_id)
        with self.db.tx() as c:
            c.execute("INSERT OR IGNORE INTO item_shelves(item_id, shelf_id, added_by, added_at) VALUES (?,?,?,?)",
                      (item_id, shelf_id, added_by, now()))
        self._refresh_status(item_id)
        return self.get_item(item_id)

    def unshelve(self, item_id: str, shelf_id: str) -> dict:
        with self.db.tx() as c:
            c.execute("DELETE FROM item_shelves WHERE item_id = ? AND shelf_id = ?", (item_id, shelf_id))
        self._refresh_status(item_id)
        return self.get_item(item_id)

    def _refresh_status(self, item_id: str) -> None:
        with self.db.tx() as c:
            c.execute("UPDATE items SET status = CASE WHEN EXISTS (SELECT 1 FROM item_shelves WHERE item_id = ?) "
                      "THEN 'shelved' ELSE 'cart' END WHERE id = ?", (item_id, item_id))

    # ------------------------------------------------------------------ reading rooms
    def list_rooms(self) -> list[dict]:
        return self.db.all(
            "SELECT r.*, (SELECT COUNT(*) FROM reading_room_items x JOIN items i ON i.id = x.item_id "
            " WHERE x.room_id = r.id AND x.feedback = 1 AND i.deleted_at IS NULL) AS pinned_count, "
            "(SELECT i.thumb_path FROM reading_room_items x JOIN items i ON i.id = x.item_id "
            " WHERE x.room_id = r.id AND x.feedback = 1 AND i.deleted_at IS NULL AND i.thumb_path IS NOT NULL "
            " ORDER BY x.added_at DESC LIMIT 1) AS cover_path "
            "FROM reading_rooms r ORDER BY r.created_at DESC")

    def get_room(self, room_id: str) -> dict:
        room = next((r for r in self.list_rooms() if r["id"] == room_id), None)
        if not room:
            raise NotFound(room_id)
        rows = self.db.all("SELECT item_id, feedback FROM reading_room_items WHERE room_id = ? ORDER BY added_at",
                           (room_id,))
        room["pinned_ids"] = [r["item_id"] for r in rows if r["feedback"] == 1]
        room["dismissed_ids"] = [r["item_id"] for r in rows if r["feedback"] == -1]
        return room

    def create_room(self, name: str, brief: str = "") -> dict:
        if not (name.strip() or brief.strip()):
            raise ValueError("Give the reading room a name or describe the project")
        rid = new_id()
        with self.db.tx() as c:
            c.execute("INSERT INTO reading_rooms(id, name, brief, created_at) VALUES (?,?,?,?)",
                      (rid, (name.strip() or _first_line(brief, 40)), brief.strip(), now()))
        return self.get_room(rid)

    def update_room(self, room_id: str, name: str | None = None, brief: str | None = None) -> dict:
        self.get_room(room_id)
        with self.db.tx() as c:
            if name is not None:
                c.execute("UPDATE reading_rooms SET name = ? WHERE id = ?", (name.strip(), room_id))
            if brief is not None:
                c.execute("UPDATE reading_rooms SET brief = ? WHERE id = ?", (brief.strip(), room_id))
        return self.get_room(room_id)

    def delete_room(self, room_id: str) -> None:
        with self.db.tx() as c:
            c.execute("DELETE FROM reading_rooms WHERE id = ?", (room_id,))

    def room_feedback(self, room_id: str, item_id: str, feedback: int | None) -> dict:
        """feedback 1 = pin to room (more like this), -1 = not for this room, None = clear."""
        self.get_room(room_id); self.get_item(item_id)
        with self.db.tx() as c:
            if feedback is None:
                c.execute("DELETE FROM reading_room_items WHERE room_id = ? AND item_id = ?", (room_id, item_id))
            else:
                c.execute("INSERT INTO reading_room_items(room_id, item_id, feedback, added_at) VALUES (?,?,?,?) "
                          "ON CONFLICT(room_id, item_id) DO UPDATE SET feedback = excluded.feedback",
                          (room_id, item_id, 1 if feedback > 0 else -1, now()))
        return self.get_room(room_id)

    def stats(self) -> dict:
        r = self.db.one(
            "SELECT COUNT(*) AS total, SUM(status='cart' AND dusted_at IS NULL) AS cart, "
            "SUM(kind='image') AS images, SUM(kind='link') AS links, SUM(kind='text') AS notes, "
            "SUM(dusted_at IS NOT NULL) AS dusty FROM items WHERE deleted_at IS NULL")
        return {k: (v or 0) for k, v in r.items()} | {"shelves": len(self.list_shelves())}


# ---------------------------------------------------------------------- helpers

_SITE_NAMES = {"tiktok": "TikTok", "youtube": "YouTube", "x": "X", "github": "GitHub",
               "artstation": "ArtStation", "google-photos": "Google Photos"}


def _placeholder_link_title(it: dict) -> bool:
    """Sites that hide previews leave titles like "Instagram" or "instagram.com/p/Dg5…"."""
    if it.get("title_edited"):
        return False
    title = (it["title"] or "").strip().lower()
    host = urlsplit(it.get("canonical_url") or "").hostname or ""
    return (not is_meaningful_title(it["title"] or "")
            or title in {(it.get("site_name") or "").lower(), it["source"]}
            or bool(host) and title.startswith(host))


def _generated_link_description(it: dict) -> bool:
    return (it["kind"] == "link" and not it["description_edited"]
            and (it["description"] or "").startswith("Looks like: "))


def _first_line(text: str, limit: int = 80) -> str:
    line = text.strip().splitlines()[0] if text.strip() else "Note"
    return line[:limit] + ("…" if len(line) > limit else "")


def _summarize(text: str, limit: int = 220) -> str:
    flat = re.sub(r"\s+", " ", text).strip()
    return flat[:limit] + ("…" if len(flat) > limit else "")


_HEIF_BRANDS = {b"heic", b"heix", b"hevc", b"hevx", b"heim", b"heis", b"mif1", b"msf1", b"avif"}


def _looks_like_image(data: bytes) -> bool:
    return (data[:3] == b"\xff\xd8\xff" or data[:8] == b"\x89PNG\r\n\x1a\n" or data[:4] == b"RIFF"
            or data[:3] == b"GIF" or (data[4:8] == b"ftyp" and data[8:12] in _HEIF_BRANDS))


def _download_image(url: str) -> bytes:
    with httpx.Client(follow_redirects=True, timeout=8.0, headers={"User-Agent": USER_AGENT}) as c:
        with c.stream("GET", url) as r:
            r.raise_for_status()
            chunks, size = [], 0
            for chunk in r.iter_bytes():
                size += len(chunk)
                if size > MAX_REMOTE_IMAGE:
                    raise ValueError("thumbnail too large")
                chunks.append(chunk)
    return b"".join(chunks)
