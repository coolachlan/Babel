"""Star map: layout, constellations, naming and stability (fake embedder)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from babel.config import Settings
from babel.db import Database
from babel.embedder import FakeEmbedder
from babel.library import Library
from babel.starmap import StarMap

GROUPS = {
    "bread": ["sourdough bread recipe with flour water starter and salt",
              "easy sourdough bread recipe flour starter overnight",
              "sourdough starter bread recipe flour hydration",
              "no knead sourdough bread recipe flour starter"],
    "knit": ["knitting a wool scarf pattern with chunky needles",
             "chunky wool scarf knitting pattern for beginners",
             "knitting needles wool scarf ribbed pattern",
             "wool scarf knitting pattern cable needles"],
    "stars": ["telescope for viewing stars and planets at night",
              "night sky stars through a beginner telescope",
              "astronomy telescope stars planets night viewing",
              "stargazing telescope night sky planets guide"],
}
OTHERS = ["tax forms for international students", "dentist appointment on tuesday"]


@pytest.fixture()
def lib(tmp_path: Path) -> Library:
    s = Settings(data_dir=tmp_path, embedder="fake")
    s.ensure_dirs()
    return Library(s, Database(s.db_path), FakeEmbedder(256))


def _fill(lib: Library) -> dict[str, list[str]]:
    ids = {g: [lib.add_text(t).item["id"] for t in texts] for g, texts in GROUPS.items()}
    ids["other"] = [lib.add_text(t).item["id"] for t in OTHERS]
    return ids


def test_groups_become_constellations(lib):
    ids = _fill(lib)
    sm = StarMap(lib).build()
    assert sm["layout"] == "tsne"
    assert len(sm["stars"]) == sum(len(v) for v in ids.values())
    assert all(0 <= s["x"] <= 1 and 0 <= s["y"] <= 1 for s in sm["stars"])
    star = {s["id"]: s for s in sm["stars"]}
    for g in ("bread", "knit", "stars"):
        cons = {star[i]["constellation"] for i in ids[g]}
        assert len(cons) == 1 and None not in cons, (g, cons)
    assert len({star[ids[g][0]]["constellation"] for g in ("bread", "knit", "stars")}) == 3
    for c in sm["constellations"]:
        assert len(c["lines"]) == len(c["members"]) - 1  # a tree joins every star once
        assert c["name"]


def test_shelf_names_its_constellation(lib):
    ids = _fill(lib)
    shelf = lib.create_shelf(name="Weekend baking")
    for i in ids["bread"][:3]:
        lib.shelve(i, shelf["id"])
    sm = StarMap(lib).build()
    star = {s["id"]: s for s in sm["stars"]}
    con = next(c for c in sm["constellations"] if c["id"] == star[ids["bread"][0]]["constellation"])
    assert con["name"] == "Weekend baking" and con["named_by"] == "shelf"


def test_layout_is_stable_when_you_save_something(lib):
    ids = _fill(lib)
    first = {s["id"]: np.array([s["x"], s["y"]]) for s in StarMap(lib).build()["stars"]}
    lib.add_text("knitting a wool hat pattern with needles")
    second = {s["id"]: np.array([s["x"], s["y"]]) for s in StarMap(lib).build()["stars"]}
    moved = np.mean([np.linalg.norm(second[i] - first[i]) for i in first])
    # A fresh t-SNE would reshuffle everything (~0.5+). Warm-started, stars move ~0.10-0.14 on
    # average across runs (item ids are random, so the layout differs slightly each time).
    assert moved < 0.2, moved


def test_tiny_and_empty_libraries(lib):
    assert StarMap(lib).build()["stars"] == []
    lib.add_text("just one note")
    one = StarMap(lib).build()
    assert len(one["stars"]) == 1 and one["constellations"] == []
