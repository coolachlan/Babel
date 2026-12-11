"""Dusty Shelf: suggestions, packing small, bringing back, clearing (fake embedder)."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from babel.config import Settings
from babel.db import Database, now
from babel.dusty import DAY, DustyShelf
from babel.embedder import FakeEmbedder
from babel.library import Library


@pytest.fixture()
def lib(tmp_path: Path) -> Library:
    s = Settings(data_dir=tmp_path, embedder="fake")
    s.dust_after_days, s.dust_grace_days = 60, 30
    s.ensure_dirs()
    return Library(s, Database(s.db_path), FakeEmbedder(256))


@pytest.fixture()
def shelf(lib: Library) -> DustyShelf:
    return DustyShelf(lib)


def _backdate(lib: Library, item_id: str, days: float, col: str = "created_at") -> None:
    with lib.db.tx() as c:
        c.execute(f"UPDATE items SET {col} = ? WHERE id = ?", (now() - days * DAY, item_id))


def _photo(seed: int = 1) -> bytes:
    im = Image.new("RGB", (1400, 1000), (20 * seed % 255, 90, 160))
    d = ImageDraw.Draw(im)
    for k in range(0, 1400, 7):  # detail, so the reading copy is much bigger than a jacket
        d.line([(k, 0), (1400 - k, 1000)], fill=((k * 3 + seed * 40) % 255, (k * 7) % 255, (k * 11) % 255), width=2)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def test_suggests_forgotten_not_recent_or_pinned(lib, shelf):
    old = lib.add_text("tax forms for the year before last").item["id"]
    opened = lib.add_text("sourdough starter feeding schedule").item["id"]
    pinned = lib.add_text("old zine layout sketches").item["id"]
    fresh = lib.add_text("new running shoes comparison").item["id"]
    for i in (old, opened, pinned):
        _backdate(lib, i, 200)
    _backdate(lib, opened, 5, "last_opened_at")
    room = lib.create_room("Zine", "zine layouts")
    lib.room_feedback(room["id"], pinned, 1)

    ids = [s["item"]["id"] for s in shelf.suggestions()]
    assert ids == [old]
    s = shelf.suggestions()[0]
    assert any("never opened" in r for r in s["reasons"]) and "never shelved" in s["reasons"]
    assert fresh not in ids

    # Undoing a move keeps it a suggestion; "Bring back" later snoozes it (tested below)
    shelf.dust(old)
    assert shelf.suggestions() == []
    shelf.bring_back(old, snooze=False)
    assert [s["item"]["id"] for s in shelf.suggestions()] == [old]

    # "Keep it" stops the suggestion; undo brings it back
    shelf.keep(old)
    assert shelf.suggestions() == []
    shelf.unkeep(old)
    assert [s["item"]["id"] for s in shelf.suggestions()] == [old]


def test_still_relevant_old_save_is_left_alone(lib, shelf):
    # Recent saves on many topics, including watercolor: an old watercolor save is still part of
    # what they're into; an old insurance letter isn't.
    for text in ["watercolor painting brushes pigment wash technique", "sourdough bread starter hydration",
                 "marathon training plan long run", "japanese grammar particles wa and ga",
                 "houseplant repotting soil mix", "jazz piano voicings for beginners",
                 "budget travel tips for lisbon", "mechanical keyboard switches compared"]:
        lib.add_text(text)
    old_topic = lib.add_text("watercolor painting brushes pigment wash glazing").item["id"]
    forgotten = lib.add_text("insurance policy renewal letter").item["id"]
    _backdate(lib, old_topic, 120)
    _backdate(lib, forgotten, 120)
    ids = [s["item"]["id"] for s in shelf.suggestions()]
    assert forgotten in ids and old_topic not in ids


def test_dust_packs_picture_small_and_bring_back_restores(lib, shelf):
    item = lib.add_file("IMG_0001.png", _photo()).item
    media = lib.settings.media_dir
    image_rel, thumb_rel = item["image_path"], item["thumb_path"]
    before = (media / image_rel).stat().st_size + (media / thumb_rel).stat().st_size
    shelf_id = lib.create_shelf("Holidays")["id"]
    lib.shelve(item["id"], shelf_id)
    vec_before = lib.index.get(item["id"]).copy()

    dusted = shelf.dust(item["id"])
    assert dusted["dusted_at"] and dusted["image_path"] is None
    assert dusted["thumb_path"].endswith("-jacket.webp")
    jacket = media / dusted["thumb_path"]
    assert jacket.exists() and jacket.stat().st_size < before
    assert not (media / image_rel).exists()
    assert (lib.settings.dust_dir / image_rel).exists()  # put aside, not gone
    # Everything that describes it stays: shelves, tags, description, vectors
    assert [s["id"] for s in dusted["shelves"]] == [shelf_id]
    assert dusted["tags"] == item["tags"] and dusted["description"] == item["description"]
    assert (lib.index.get(item["id"]) == vec_before).all()
    # Out of the everyday views, onto the Dusty Shelf
    assert lib.list_items()["total"] == 0
    assert lib.list_items(shelf_id=shelf_id)["total"] == 0
    assert lib.list_items(dusty=True)["items"][0]["id"] == item["id"]
    assert lib.get_shelf(shelf_id)["item_count"] == 0 and lib.get_shelf(shelf_id)["dusty_count"] == 1
    # Re-embedding still uses the put-aside original, not the jacket
    assert lib.picture_file(dusted) == lib.settings.dust_dir / image_rel

    back = shelf.bring_back(item["id"])
    assert back["dusted_at"] is None and back["dust"] is None
    assert back["image_path"] == image_rel and back["thumb_path"] == thumb_rel
    assert (media / image_rel).exists() and not jacket.exists()
    assert lib.list_items()["total"] == 1
    # Brought back saves aren't suggested again straight away
    _backdate(lib, item["id"], 300)
    assert shelf.suggestions() == []


def test_notes_and_search_still_find_dusty_saves(lib, shelf):
    from babel.search import SearchEngine
    note = lib.add_text("recipe for grandmother's plum dumplings").item["id"]
    lib.add_text("bicycle repair checklist")
    shelf.dust(note)
    res = SearchEngine(lib).search("plum dumplings recipe")
    assert res["results"][0]["item"]["id"] == note
    assert res["results"][0]["item"]["dusted_at"]


def test_clear_after_grace_period(lib, shelf):
    a = lib.add_file("IMG_A.png", _photo(1)).item
    b = lib.add_file("IMG_B.png", _photo(2)).item
    shelf.dust(a["id"])
    shelf.dust(b["id"])
    _backdate(lib, a["id"], 45, "dusted_at")  # a has been on the shelf past the 30-day grace

    ov = shelf.overview()
    assert ov["count"] == 2 and ov["clearable"]["ids"] == [a["id"]] and ov["clearable"]["bytes"] > 0

    res = shelf.clear()  # what Babel suggests: only past the grace period
    assert res["cleared"] == [a["id"]] and res["freed_bytes"] > 0
    assert not (lib.settings.dust_dir / a["image_path"]).exists() if a["image_path"] else True
    assert not (lib.settings.dust_dir / f"images/{a['id']}.webp").exists()
    assert (lib.settings.dust_dir / f"images/{b['id']}.webp").exists()
    assert shelf.overview()["freed_bytes"] == res["freed_bytes"]

    # A cleared picture comes back as its dust jacket, and says so
    back = shelf.bring_back(a["id"])
    assert back["image_path"] is None and back["thumb_path"].endswith("-jacket.webp")
    assert (lib.settings.media_dir / back["thumb_path"]).exists()
    assert back["dust"]["small_since"]
    # ...and can be dusted again without losing the jacket
    again = shelf.dust(a["id"])
    assert (lib.settings.media_dir / again["thumb_path"]).exists()


def test_cleared_link_fetches_its_preview_again(lib, shelf):
    item_id = lib._insert(kind="link", title="Telescope buying guide", source="web",
                          url="https://example.com/scopes", canonical_url="https://example.com/scopes")
    thumb = f"thumbs/{item_id}.webp"
    Image.open(io.BytesIO(_photo(3))).save(lib.settings.media_dir / thumb, "WEBP", quality=95)
    with lib.db.tx() as c:
        c.execute("UPDATE items SET thumb_path = ? WHERE id = ?", (thumb, item_id))
    lib._finish(item_id, None)
    shelf.dust(item_id)
    shelf.clear([item_id])

    calls = []

    def fake_fetch(iid, url):
        calls.append(url)
        Image.new("RGB", (100, 60)).save(lib.settings.media_dir / thumb, "WEBP")
        return thumb

    shelf.fetch_link_thumb = fake_fetch
    back = shelf.bring_back(item_id)
    assert calls == ["https://example.com/scopes"]
    assert back["thumb_path"] == thumb and back["dust"] is None


def test_stats_and_cart_ignore_dusty(lib, shelf):
    a = lib.add_text("unsorted thing one").item["id"]
    lib.add_text("unsorted thing two")
    shelf.dust(a)
    st = lib.stats()
    assert st["cart"] == 1 and st["dusty"] == 1 and st["total"] == 2
    assert [i["id"] for i in lib.list_items(status="cart")["items"]] != [a]
