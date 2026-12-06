"""Core tests. They use the FakeEmbedder, so they run in seconds without the model."""

from __future__ import annotations

import io
import time
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from babel.config import Settings
from babel.db import Database
from babel.embedder import FakeEmbedder
from babel.library import Library
from babel.linkpreview import detect_source, normalize_url
from babel.search import SearchEngine, parse_query


@pytest.fixture()
def lib(tmp_path: Path) -> Library:
    s = Settings(data_dir=tmp_path, embedder="fake")
    s.ensure_dirs()
    return Library(s, Database(s.db_path), FakeEmbedder(256))


@pytest.fixture()
def eng(lib: Library) -> SearchEngine:
    return SearchEngine(lib)


def png(color, shape="square") -> bytes:
    im = Image.new("RGB", (200, 160), "white")
    d = ImageDraw.Draw(im)
    (d.rectangle if shape == "square" else d.ellipse)((30, 30, 170, 130), fill=color)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def test_url_normalization():
    assert normalize_url("https://www.instagram.com/reel/abc/?igsh=xyz&utm_source=ig") == \
        "https://instagram.com/reel/abc"
    assert normalize_url("youtu.be/dQw4w9WgXcQ?si=123") == "https://youtube.com/watch?v=dQw4w9WgXcQ"
    assert normalize_url("https://youtube.com/shorts/abc123") == "https://youtube.com/watch?v=abc123"
    assert detect_source("vm.tiktok.com") == "tiktok"
    with pytest.raises(ValueError):
        normalize_url("javascript:alert(1)")


def test_text_notes_search_and_duplicates(lib, eng):
    a = lib.add_text("Chocolate lava cake recipe with dark chocolate and espresso", note="for mom's birthday")
    lib.add_text("Internship postings at the small business administration in Washington DC")
    lib.add_text("How to sew a fish applique onto a purple shirt")
    assert lib.add_text("Chocolate lava cake recipe with dark chocolate and espresso").duplicate

    res = eng.search("internship small business washington")
    assert res["results"][0]["item"]["title"].startswith("Internship")
    res = eng.search("birthday cake")
    assert res["results"][0]["item"]["id"] == a.item["id"]
    assert res["results"][0]["reasons"][0] in ("matches your note", "the text is about something similar")


def test_images_dedupe_and_related(lib, eng):
    r1 = lib.add_file("red.png", png((220, 30, 30)))
    assert lib.add_file("red-again.png", png((220, 30, 30))).duplicate  # exact bytes
    r2 = lib.add_file("blue.png", png((30, 30, 220), "circle"))
    r3 = lib.add_file("red2.png", png((215, 35, 35)))
    assert r3.possible_duplicate_of == r1.item["id"]
    assert r1.item["thumb_url"] and r1.item["image_url"]
    rel = eng.related(r1.item["id"])
    assert rel[0]["item"]["id"] == r3.item["id"]
    assert {x["item"]["id"] for x in rel} == {r2.item["id"], r3.item["id"]}


def test_shelves_and_suggestions(lib, eng):
    recipes = lib.create_shelf("Recipes", "cooking, baking, food to make")
    jobs = lib.create_shelf("Jobs", "internships and careers")
    cake = lib.add_text("Easy banana bread baking recipe").item
    lib.add_text("Summer internship application deadlines")
    lib.shelve(cake["id"], recipes["id"])
    assert lib.get_item(cake["id"])["status"] == "shelved"
    for t in ["notes on stoic philosophy", "a poem about the sea", "bike repair checklist"]:
        lib.add_text(t)
    new = lib.add_text("Baking recipe for sourdough bread").item
    sugg = eng.shelf_suggestions(new["id"])
    assert sugg[0]["shelf"]["id"] == recipes["id"] and sugg[0]["suggested"]
    lib.shelve(new["id"], jobs["id"])
    lib.shelve(new["id"], recipes["id"])
    assert len(lib.get_item(new["id"])["shelves"]) == 2  # many-to-many
    lib.unshelve(new["id"], jobs["id"]); lib.unshelve(new["id"], recipes["id"])
    assert lib.get_item(new["id"])["status"] == "cart"


def test_edits_reembed_and_undo(lib, eng):
    it = lib.add_file("IMG_0042.png", png((40, 160, 60))).item
    assert eng.search("joseph pointing at the beach")["confidence"] in ("low", "none", "medium")
    lib.update_item(it["id"], description="Joseph pointing at something on the beach at night")
    assert eng.search("joseph beach")["results"][0]["item"]["id"] == it["id"]
    lib.delete_item(it["id"])
    assert not eng.search("joseph beach")["results"]
    lib.restore_item(it["id"])
    assert eng.search("joseph beach")["results"][0]["item"]["id"] == it["id"]


def test_query_hints():
    now = time.time()
    h = parse_query("my saved instagram reel about sewing, saved it a week ago", now)
    assert "instagram" in h.sources and "link" in h.kinds
    assert h.time_window[0] < now - 7 * 86400 < h.time_window[1]
    assert parse_query("a picture of joseph at the beach").kinds == ["image"]
    assert parse_query("a TikTok edit from yesterday").time_label == "yesterday"
    assert parse_query("something I saved in march").time_label == "March"


def test_reading_room_feedback(lib, eng):
    ids = {t: lib.add_text(t).item["id"] for t in [
        "watercolor painting of a fox in the forest", "watercolor tutorial for beginners",
        "oil painting of a city at night", "spreadsheet of monthly budget", "tax deadlines 2026"]}
    recs = eng.recommend("watercolor painting")
    top2 = {r["item"]["id"] for r in recs[:2]}
    assert top2 == {ids["watercolor painting of a fox in the forest"], ids["watercolor tutorial for beginners"]}
    recs = eng.recommend("painting", keep=[ids["oil painting of a city at night"]],
                         drop=[ids["watercolor tutorial for beginners"]])
    assert all(r["item"]["id"] not in (ids["oil painting of a city at night"],
                                       ids["watercolor tutorial for beginners"]) for r in recs)
