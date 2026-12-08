"""Text in pictures: what counts as the main part, cleanup, and how it reaches the library."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

from babel import ocr
from babel.config import Settings
from babel.db import Database
from babel.embedder import FakeEmbedder
from babel.library import Library
from babel.ocr import ImageText, analyse


def line(text, x, y, w, h, conf=0.95):
    return [[[x, y], [x + w, y], [x + w, y + h], [x, y + h]], text, conf]


PHONE_NOTE = [  # 600 x 1300 phone screenshot of a note
    line("9:41", 20, 10, 60, 30),
    line("Notes", 20, 90, 120, 50),
    line("Dentist appointment", 40, 300, 420, 55),
    line("Thursday 3:30 pm", 40, 380, 360, 55),
    line("Dr. Patel, 2nd floor", 40, 460, 380, 45),
    line("bring insurance card andthereferralform", 40, 530, 520, 45),
]


def test_note_screenshot_is_mainly_text():
    t = analyse(PHONE_NOTE, 600, 1300)
    assert t.main
    assert "9:41" not in t.lines  # status bar dropped
    assert t.headline == "Dentist appointment"
    assert "and the referral form" in t.text  # run-together words split again
    assert t.snippet().startswith("Dentist appointment Thursday 3:30 pm")


def test_headline_survives_a_few_pixels_of_wobble():
    # Real OCR boxes vary by a pixel or two ("Thursday" has a descender); the title is still the first big line.
    t = analyse([line("Dentist appointment", 30, 146, 270, 27), line("Thursday 3:30 pm", 30, 195, 205, 28),
                 line("Dr. Patel, 2nd floor", 30, 249, 210, 23)], 512, 512)
    assert t.headline == "Dentist appointment"


def test_icons_read_as_stray_characters_are_dropped():
    t = analyse([line("目 Tab 1", 0, 0, 90, 25), line("Our mission is to help people hold on to what inspires them", 0, 60, 800, 25)], 900, 200)
    assert t.lines[0] == "Tab 1"
    assert t.content == ["Our mission is to help people hold on to what inspires them"]


def test_small_sign_in_a_photo_is_not_the_main_part():
    t = analyse([line("CAFE OPEN", 700, 80, 90, 20)], 1600, 1200)
    assert not t.main
    assert t.lines == ["CAFE OPEN"]


def test_garbage_and_low_confidence_lines_are_dropped():
    t = analyse([line("米米米米米米", 0, 0, 300, 40, 0.9), line("some guess", 0, 60, 300, 40, 0.5)], 480, 354)
    assert t.lines == []


def test_menus_are_not_content():
    t = analyse([line("File", 0, 0, 40, 20), line("Edit View Insert", 50, 0, 160, 20),
                 line("CS79 Project 2 Script", 0, 30, 300, 30),
                 line("Hi everyone! We're Nina, Lachlan, Amelia and Jacob, and our project is Babel", 0, 100, 900, 22)],
                1000, 400)
    assert t.main
    assert t.headline == "CS79 Project 2 Script"
    assert "File" not in t.content and t.snippet().startswith("CS79 Project 2 Script Hi everyone!")


# --------------------------------------------------------------------------- library


@pytest.fixture()
def lib(tmp_path: Path) -> Library:
    s = Settings(data_dir=tmp_path, embedder="fake")
    s.ensure_dirs()
    return Library(s, Database(s.db_path), FakeEmbedder(256))


def _png(color=(250, 250, 250), size=(300, 600)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "PNG")
    return buf.getvalue()


def test_screenshot_text_becomes_description_title_and_search(lib):
    lib.read_image_text = lambda im: analyse(PHONE_NOTE, 600, 1300)
    it = lib.add_file("Screenshot 2026-11-28 at 18.02.11.png", _png()).item
    assert it["description"].startswith("Text in it: “Dentist appointment")
    assert it["display_title"] == "Screenshot: “Dentist appointment”"
    assert "insurance card" in it["body_text"]
    assert "Dentist appointment" in it["alt_text"]

    from babel.search import SearchEngine
    hits = SearchEngine(lib).search("insurance card for the dentist")["results"]
    assert hits and hits[0]["item"]["id"] == it["id"]


def test_minor_text_leaves_the_description_alone(lib):
    lib.read_image_text = lambda im: analyse([line("CAFE OPEN", 700, 80, 90, 20)], 1600, 1200)
    it = lib.add_file("IMG_2041.jpg", _png((40, 90, 160), (400, 300))).item
    assert not it["description"].startswith("Text in it")
    assert it["body_text"] == ""
    assert it["image_text"]["lines"] == ["CAFE OPEN"]  # still recorded


def test_your_own_description_is_never_replaced(lib):
    lib.read_image_text = lambda im: ImageText()
    it = lib.add_file("Screenshot 1.png", _png()).item
    lib.update_item(it["id"], description="my dentist reminder")
    lib.read_image_text = lambda im: analyse(PHONE_NOTE, 600, 1300)
    with lib.db.tx() as c:  # pretend it was saved before Babel could read text
        c.execute("UPDATE items SET image_text = NULL WHERE id = ?", (it["id"],))
    assert lib.read_text_in_images() == 1
    again = lib.get_item(it["id"])
    assert again["description"] == "my dentist reminder"
    assert "insurance card" in again["body_text"]  # but it is searchable now


def test_without_ocr_nothing_breaks(lib):
    lib.read_image_text = lambda im: None
    it = lib.add_file("Screenshot 2.png", _png()).item
    assert it["image_text"] is None
    assert lib.images_missing_text() == [it["id"]]  # will be read once OCR is available


@pytest.mark.skipif(not ocr.available(), reason="OCR package not installed")
def test_real_ocr_reads_big_text():
    im = Image.new("RGB", (900, 500), "white")
    d = ImageDraw.Draw(im)
    font = ImageFont.load_default(size=56)
    d.text((40, 60), "Dentist appointment", fill="black", font=font)
    d.text((40, 160), "Thursday at half past three", fill="black", font=font)
    d.text((40, 260), "bring the insurance card", fill="black", font=font)
    t = ocr.read_text(im)
    assert t.main
    assert "insurance" in t.text.lower()
