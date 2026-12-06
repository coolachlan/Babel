"""Fill a library with the sample content from seed_data.py.

    python -m babel.seed          # adds the sample to your library (skips if already there)
"""

from __future__ import annotations

import io
import logging
import math
import random
import time

from PIL import Image, ImageDraw, ImageFont

from . import seed_data as S
from .db import now
from .library import Library

DAY = 86400.0
W = H = 512


def _font(size: int):
    for name in ("arial.ttf", "DejaVuSans.ttf", "Helvetica.ttc"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _gradient(top, bottom, h=H, w=W) -> Image.Image:
    im = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(im)
    for y in range(h):
        t = y / max(h - 1, 1)
        d.line([(0, y), (w, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(top, bottom)))
    return im


def draw_images() -> dict[str, Image.Image]:
    rnd = random.Random(79)
    out: dict[str, Image.Image] = {}

    im = _gradient((5, 8, 30), (20, 30, 70)); d = ImageDraw.Draw(im)
    for _ in range(260):
        x, y, r = rnd.randrange(W), rnd.randrange(H), rnd.choice([1, 1, 1, 2, 2, 3])
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, rnd.randrange(200, 256)))
    d.ellipse((360, 60, 450, 150), fill=(250, 245, 210)); d.ellipse((385, 50, 475, 140), fill=(10, 14, 40))
    out["night_sky"] = im

    im = _gradient((255, 140, 50), (120, 40, 110), h=H // 2 + 40)
    full = Image.new("RGB", (W, H)); full.paste(im, (0, 0)); d = ImageDraw.Draw(full)
    d.pieslice((176, 216, 336, 376), 180, 360, fill=(255, 220, 90))
    d.rectangle((0, 296, W, H), fill=(25, 45, 90))
    for y in range(306, H, 14):
        d.line([(256 - (y - 290) * 0.9, y), (256 + (y - 290) * 0.9, y)], fill=(240, 150, 70), width=3)
    out["sunset_sea"] = full

    im = _gradient((180, 215, 240), (230, 240, 230)); d = ImageDraw.Draw(im)
    d.rectangle((0, 400, W, H), fill=(70, 120, 50))
    for x, s in [(60, 1.0), (150, 1.3), (250, 0.9), (330, 1.4), (430, 1.1), (500, 0.8)]:
        h_ = 260 * s
        d.rectangle((x - 8, 400 - 20, x + 8, 420), fill=(90, 60, 30))
        for k in range(3):
            top = 400 - h_ + k * h_ * 0.25
            d.polygon([(x, top), (x - 60 * s + k * 5, top + h_ * 0.45), (x + 60 * s - k * 5, top + h_ * 0.45)],
                      fill=(20 + k * 10, 80 + k * 15, 40))
    out["forest"] = im

    im = _gradient((10, 10, 25), (40, 30, 60)); d = ImageDraw.Draw(im)
    x = 0
    while x < W:
        bw, bh = rnd.randrange(50, 100), rnd.randrange(150, 420)
        d.rectangle((x, H - bh, x + bw - 4, H), fill=(35, 35, 45))
        for wy in range(H - bh + 12, H - 10, 22):
            for wx in range(x + 8, x + bw - 14, 16):
                if rnd.random() < 0.55:
                    d.rectangle((wx, wy, wx + 8, wy + 12), fill=(255, 210, 100))
        x += bw
    out["city_night"] = im

    im = Image.new("RGB", (W, H), (250, 250, 248)); d = ImageDraw.Draw(im)
    d.ellipse((126, 150, 266, 400), fill=(200, 20, 30)); d.ellipse((236, 150, 386, 400), fill=(200, 20, 30))
    d.ellipse((170, 190, 220, 260), fill=(235, 90, 90))
    d.line([(256, 175), (270, 100)], fill=(90, 55, 20), width=10)
    d.ellipse((272, 95, 352, 135), fill=(60, 150, 50))
    out["red_apple"] = im

    im = _gradient((90, 150, 220), (200, 225, 245)); d = ImageDraw.Draw(im)
    for (cx, peak, half, col) in [(150, 140, 190, (110, 115, 130)), (360, 90, 220, (90, 95, 115))]:
        d.polygon([(cx, peak), (cx - half, 430), (cx + half, 430)], fill=col)
        d.polygon([(cx, peak), (cx - half * 0.28, peak + 90), (cx - 10, peak + 70), (cx + 15, peak + 95),
                   (cx + half * 0.28, peak + 90)], fill=(250, 250, 255))
    d.rectangle((0, 430, W, H), fill=(240, 245, 250))
    out["snow_mountain"] = im

    im = Image.new("RGB", (W, H), "white"); d = ImageDraw.Draw(im)
    d.rectangle((0, 0, W, 34), fill=(225, 225, 230))
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        d.ellipse((12 + i * 22, 11, 26 + i * 22, 25), fill=c)
    d.text((40, 52), "Monthly revenue (k$)", fill=(30, 30, 30), font=_font(26))
    d.line([(60, 450), (480, 450)], fill="black", width=2); d.line([(60, 110), (60, 450)], fill="black", width=2)
    for i, v in enumerate([120, 200, 160, 280, 240, 320]):
        d.rectangle((80 + i * 66, 450 - v, 126 + i * 66, 450), fill=(70, 110, 200))
    out["bar_chart"] = im

    im = Image.new("RGB", (W, H), (252, 250, 247)); d = ImageDraw.Draw(im)
    cols = [(255, 209, 220), (255, 236, 179), (200, 236, 210), (190, 220, 245), (221, 205, 245)]
    for i, c in enumerate(cols):
        d.rounded_rectangle((40, 30 + i * 94, 472, 110 + i * 94), radius=14, fill=c)
        d.text((60, 58 + i * 94), "#%02X%02X%02X" % c, fill=(80, 80, 80), font=_font(22))
    out["palette"] = im

    im = Image.new("RGB", (W, H), (245, 245, 247)); d = ImageDraw.Draw(im)
    d.text((30, 24), "9:41", fill="black", font=_font(20))
    d.text((30, 70), "Notes", fill=(230, 160, 0), font=_font(34))
    lines = ["Dentist appointment", "Thursday 3:30 pm", "Dr. Patel, 2nd floor", "bring insurance card",
             "and the referral form"]
    for i, t in enumerate(lines):
        d.text((30, 140 + i * 52), t, fill=(20, 20, 20), font=_font(30 if i == 0 else 26))
    out["phone_note"] = im

    im = Image.new("RGB", (W, H), (200, 230, 250)); d = ImageDraw.Draw(im)
    d.ellipse((96, 96, 416, 416), fill=(255, 215, 0), outline=(200, 160, 0), width=6)
    d.ellipse((180, 190, 220, 250), fill="black"); d.ellipse((292, 190, 332, 250), fill="black")
    d.arc((170, 220, 342, 350), 20, 160, fill="black", width=10)
    out["smiley"] = im
    return out


def _png(im: Image.Image) -> bytes:
    buf = io.BytesIO(); im.save(buf, "PNG"); return buf.getvalue()


def _backdate(lib: Library, item_id: str, days_ago: float, t0: float) -> None:
    with lib.db.tx() as c:
        c.execute("UPDATE items SET created_at = ? WHERE id = ?", (t0 - days_ago * DAY, item_id))


def seed_library(lib: Library, t0: float | None = None) -> dict[str, str]:
    """Insert the sample; returns {seed key: item id}. Idempotent per key."""
    t0 = t0 or now()
    keys: dict[str, str] = {}
    for key, f in S.LINKS.items():
        f = dict(f); days = f.pop("days_ago")
        from .linkpreview import normalize_url
        canonical = normalize_url(f["url"])
        existing = lib.db.one("SELECT id FROM items WHERE canonical_url = ?", (canonical,))
        if existing:
            keys[key] = existing["id"]; continue
        item_id = lib._insert(kind="link", canonical_url=canonical, **f)
        lib._finish(item_id, None)
        _backdate(lib, item_id, days, t0); keys[key] = item_id
    for key, f in S.NOTES.items():
        r = lib.add_text(f["body_text"], title=f["title"])
        if not r.duplicate:
            _backdate(lib, r.item["id"], f["days_ago"], t0)
        keys[key] = r.item["id"]
    images = draw_images()
    for key, f in S.IMAGES.items():
        r = lib.add_file(f["title"] + ".png", _png(images[key]))
        if not r.duplicate:
            _backdate(lib, r.item["id"], f["days_ago"], t0)
        keys[key] = r.item["id"]
    existing_shelves = {s["name"]: s["id"] for s in lib.list_shelves()}
    for sh in S.SHELVES:
        sid = existing_shelves.get(sh["name"]) or lib.create_shelf(
            sh["name"], sh["description"], sh["color"], sh["icon"])["id"]
        for m in sh["members"]:
            lib.shelve(keys[m], sid)
    return keys


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    from .api import _boot, state
    start = time.time()
    _boot()
    keys = seed_library(state.lib)
    print(f"Seeded {len(keys)} items in {time.time() - start:.1f}s with {state.lib.embedder.name}")
