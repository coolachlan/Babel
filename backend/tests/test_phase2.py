"""Phase 2: Help Desk follow-ups, reading rooms, auto-sort, shelf ideas (fake embedder)."""

from __future__ import annotations

from pathlib import Path

import pytest

from babel.config import Settings
from babel.db import Database
from babel.embedder import FakeEmbedder
from babel.library import Library
from babel.search import SearchEngine


@pytest.fixture()
def lib(tmp_path: Path) -> Library:
    s = Settings(data_dir=tmp_path, embedder="fake")
    s.ensure_dirs()
    return Library(s, Database(s.db_path), FakeEmbedder(256))


@pytest.fixture()
def eng(lib: Library) -> SearchEngine:
    return SearchEngine(lib)


def _link(lib: Library, title: str, source: str, desc: str = "") -> str:
    item_id = lib._insert(kind="link", title=title, description=desc, source=source,
                          url=f"https://{source}.com/{title.replace(' ', '-')}",
                          canonical_url=f"https://{source}.com/{title.replace(' ', '-')}")
    lib._finish(item_id, None)
    return item_id


def test_help_desk_asks_and_refines(lib, eng):
    a = _link(lib, "fish shirt sewing tutorial one", "instagram")
    b = _link(lib, "fish shirt sewing tutorial two", "tiktok")
    lib.add_text("notes on stoic philosophy")
    res = eng.help_desk(["fish shirt sewing tutorial"])
    assert res["confidence"] != "high"
    q = res["question"]
    assert q and q["facet"] == "source"  # the close contenders differ only by source
    assert {o["value"] for o in q["options"]} == {"instagram", "tiktok"}
    res2 = eng.help_desk(["fish shirt sewing tutorial"], refine={"source": "tiktok"})
    assert res2["results"][0]["item"]["id"] == b
    # "none of these" excludes what was shown
    res3 = eng.help_desk(["fish shirt sewing tutorial"], exclude=[a, b])
    assert all(r["item"]["id"] not in (a, b) for r in res3["results"])


def test_help_desk_combines_turns(lib, eng):
    lib.add_text("purple shirt with a fish applique")
    lib.add_text("green shirt with a dog print")
    lib.add_text("purple socks")
    res = eng.help_desk(["a shirt", "it was purple with a fish"])
    assert res["query"] == "a shirt. it was purple with a fish"
    assert res["results"][0]["item"]["body_text"] == "purple shirt with a fish applique"


def test_reading_room_flow(lib, eng):
    ids = [lib.add_text(t).item["id"] for t in [
        "watercolor fox painting", "watercolor brushes guide", "oil painting city at night", "tax forms"]]
    room = lib.create_room("Autumn zine", "watercolor painting")
    recs = eng.recommend(room["brief"])
    assert recs[0]["item"]["id"] in ids[:2] and recs[0]["strength"] in ("strong", "possible", "weak")
    room = lib.room_feedback(room["id"], ids[2], 1)
    room = lib.room_feedback(room["id"], ids[3], -1)
    assert room["pinned_ids"] == [ids[2]] and room["dismissed_ids"] == [ids[3]]
    recs = eng.recommend(room["brief"], keep=room["pinned_ids"], drop=room["dismissed_ids"])
    assert all(r["item"]["id"] not in (ids[2], ids[3]) for r in recs)
    assert lib.list_rooms()[0]["pinned_count"] == 1
    lib.room_feedback(room["id"], ids[2], None)
    assert lib.get_room(room["id"])["pinned_ids"] == []


def test_auto_sort_only_opted_in_and_strong(lib, eng):
    recipes = lib.create_shelf("Recipes", "baking bread recipe", auto_sort=True)
    manual = lib.create_shelf("Bread", "baking bread recipe", auto_sort=False)
    for t in ["notes on stoic philosophy", "a poem about the sea", "bike repair checklist",
              "tax deadline reminder", "song lyrics I like"]:
        lib.add_text(t)
    item = lib.add_text("baking bread recipe with sourdough").item
    auto = eng.auto_sort(item["id"])
    assert [a["name"] for a in auto] == ["Recipes"]
    shelves = {s["name"]: s["added_by"] for s in lib.get_item(item["id"])["shelves"]}
    assert shelves == {"Recipes": "auto"} and manual["id"]
    unrelated = lib.add_text("weather in tokyo next week").item
    assert eng.auto_sort(unrelated["id"]) == []


def test_shelf_ideas_and_cart_suggestions(lib, eng):
    for t in ["knitting a hat", "knitting a scarf pattern", "knitting socks for winter",
              "tax forms", "bike chain repair", "poem about rain", "dentist appointment"]:
        lib.add_text(t)
    ideas = eng.shelf_ideas()
    assert ideas, "expected a knitting cluster"
    titles = {it["title"] for it in ideas[0]["items"]}
    assert titles == {"knitting a hat", "knitting a scarf pattern", "knitting socks for winter"}
    shelf = lib.create_shelf("Knitting", "knitting a hat, scarf or socks")
    sugg = eng.cart_suggestions()
    assert {s["shelf_id"] for s in sugg} == {shelf["id"]}
    assert len(sugg) >= 2
