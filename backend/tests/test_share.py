"""Phone share door: the share-code gate and POST /api/share (fake embedder, no network)."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from babel import api
from babel.config import Settings
from babel.db import Database
from babel.embedder import FakeEmbedder
from babel.library import Library
from babel.search import SearchEngine

CODE = "test-code-1234"


@pytest.fixture()
def lib(tmp_path: Path, monkeypatch) -> Library:
    s = Settings(data_dir=tmp_path, embedder="fake")
    s.ensure_dirs()
    lib = Library(s, Database(s.db_path), FakeEmbedder(256))
    monkeypatch.setattr(api.state, "lib", lib)
    monkeypatch.setattr(api.state, "search", SearchEngine(lib))
    monkeypatch.setattr(api.settings, "data_dir", tmp_path)
    monkeypatch.setenv("BABEL_SHARE_CODE", CODE)
    return lib


def phone() -> TestClient:
    return TestClient(api.app, client=("192.168.1.50", 50000))


def test_network_requests_need_the_share_code(lib):
    assert phone().get("/api/health").status_code == 401
    assert phone().get("/api/health", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert phone().get("/api/health", headers={"Authorization": f"Bearer {CODE}"}).status_code == 200
    laptop = TestClient(api.app, client=("127.0.0.1", 50000))
    assert laptop.get("/api/health").status_code == 200


def test_share_text_image_and_link_in_text(lib, monkeypatch):
    auth = {"Authorization": f"Bearer {CODE}"}
    r = phone().post("/api/share", data={"text": "remember to buy oat milk", "note": "groceries"}, headers=auth)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["saved"][0]["item"]["kind"] == "text"
    assert "Returns Cart" in body["message"]

    buf = io.BytesIO()
    Image.new("RGB", (64, 48), (200, 40, 90)).save(buf, "JPEG")
    r = phone().post("/api/share", files=[("files", ("photo.jpg", buf.getvalue(), "image/jpeg"))], headers=auth)
    assert r.status_code == 200, r.text
    assert r.json()["saved"][0]["item"]["kind"] == "image"

    seen = {}

    def fake_add_link(url, note=None, **_):  # no network in tests
        seen["url"] = url
        return lib.add_text("pretend page for " + url)

    monkeypatch.setattr(lib, "add_link", fake_add_link)
    r = phone().post("/api/share", data={"text": "Check out this video! https://vm.tiktok.com/ZMabc123/."},
                     headers=auth)
    assert r.status_code == 200, r.text
    assert seen["url"] == "https://vm.tiktok.com/ZMabc123/"

    assert phone().post("/api/share", data={}, headers=auth).status_code == 400


def test_share_link_with_screenshot(lib, monkeypatch):
    """Instagram gives a logged-out client no preview, so the phone's screenshot becomes the link's
    picture, text read off it becomes searchable, and the card gets a real title."""
    from babel import library as library_mod
    from babel.linkpreview import LinkPreview, normalize_url

    def blocked(url):  # what Instagram returns without a login
        return LinkPreview(url=url, canonical_url=normalize_url(url), source="instagram", title="Instagram")

    monkeypatch.setattr(library_mod, "fetch_preview", blocked)
    auth = {"Authorization": f"Bearer {CODE}"}
    buf = io.BytesIO()
    Image.new("RGB", (90, 195), (120, 40, 160)).save(buf, "PNG")
    shot = ("files", ("IMG_0042.PNG", buf.getvalue(), "image/png"))

    r = phone().post("/api/share", headers=auth, files=[("screenshot", shot[1])],
                     data={"text": "https://www.instagram.com/reel/ABC123/?igsh=xyz", "note": "purple fish shirt",
                           "screen_text": "fishfan.club  This shirt is everything\nOriginal audio"})
    assert r.status_code == 200, r.text
    saved = r.json()["saved"]
    assert len(saved) == 1  # one link with a picture, not a link plus a separate image
    it = saved[0]["item"]
    assert it["kind"] == "link" and it["thumb_url"]
    assert "This shirt is everything Original audio" in it["body_text"]
    assert it["display_title"].startswith("Instagram: ") and it["display_title"] != "Instagram: "

    # No screenshot taken: the Shortcut sends an empty field, which is ignored.
    r = phone().post("/api/share", headers=auth,
                     data={"text": "https://www.instagram.com/p/NOSHOT/", "screenshot": ""})
    assert r.status_code == 200, r.text
    first = r.json()["saved"][0]["item"]
    assert first["thumb_url"] is None and first["display_title"] == "Instagram"

    # Sharing it again with a screenshot fills in the missing picture.
    r = phone().post("/api/share", headers=auth, files=[("screenshot", shot[1])],
                     data={"text": "https://www.instagram.com/p/NOSHOT/"})
    again = r.json()["saved"][0]
    assert again["duplicate"] and again["item"]["id"] == first["id"] and again["item"]["thumb_url"]

    # A screenshot with no link is saved as a picture.
    r = phone().post("/api/share", headers=auth, files=[("screenshot", shot[1])])
    assert r.status_code == 200, r.text
    assert r.json()["saved"][0]["item"]["kind"] == "image"


def test_share_full_size_pictures_however_shortcuts_sends_them(lib):
    """Phone screenshots are several MB, and Shortcuts may send a picture as a plain field (no
    filename) or put a shared photo in `text`. None of that should be a 400."""
    import numpy as np

    auth = {"Authorization": f"Bearer {CODE}"}
    buf = io.BytesIO()
    Image.fromarray(np.random.default_rng(1).integers(0, 255, (1400, 1000, 3), dtype=np.uint8)).save(buf, "PNG")
    big = buf.getvalue()
    assert len(big) > 2 * 1024 * 1024

    def post(name: str, filename: str | None, data: bytes):
        b = "babel-test"
        disp = f'form-data; name="{name}"' + (f'; filename="{filename}"' if filename else "")
        body = (f"--{b}\r\nContent-Disposition: {disp}\r\nContent-Type: image/png\r\n\r\n".encode() + data
                + f"\r\n--{b}--\r\n".encode())
        return phone().post("/api/share", content=body,
                            headers={**auth, "Content-Type": f"multipart/form-data; boundary={b}"})

    for name, filename in [("screenshot", "IMG_0001.PNG"), ("screenshot", None), ("files", None), ("text", None)]:
        r = post(name, filename, big)
        assert r.status_code == 200, (name, filename, r.text)
        saved = r.json()["saved"]
        assert saved and saved[0]["item"]["kind"] == "image", (name, filename, r.json())


def test_share_iphone_heic_photo(lib):
    """iPhone photos are HEIC. They save as pictures however they arrive, and binary data that
    isn't a picture Babel knows is refused rather than saved as a garbage note."""
    pillow_heif = pytest.importorskip("pillow_heif")
    auth = {"Authorization": f"Bearer {CODE}"}
    buf = io.BytesIO()
    pillow_heif.from_pillow(Image.new("RGB", (64, 48), (30, 160, 90))).save(buf, format="HEIF")
    heic = buf.getvalue()

    r = phone().post("/api/share", headers=auth, files=[("files", ("IMG_0001.HEIC", heic, "image/heic"))])
    assert r.status_code == 200, r.text
    assert r.json()["saved"][0]["item"]["kind"] == "image", r.json()

    def as_plain_field(name: str, data: bytes):
        b = "babel-test"
        body = f'--{b}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n'.encode() + data + f"\r\n--{b}--\r\n".encode()
        return phone().post("/api/share", content=body,
                            headers={**auth, "Content-Type": f"multipart/form-data; boundary={b}"})

    buf = io.BytesIO()
    pillow_heif.from_pillow(Image.new("RGB", (64, 48), (200, 160, 90))).save(buf, format="HEIF")
    r = as_plain_field("text", buf.getvalue())
    assert r.json()["saved"][0]["item"]["kind"] == "image", r.json()

    r = as_plain_field("text", b"\x00\x01\x02 not a picture " * 20)
    assert not r.json()["saved"] and r.json()["message"] == "Babel couldn't save that.", r.json()


def test_share_link_and_the_post_it_leads_to_are_one_item(lib, monkeypatch):
    from babel import library as library_mod
    from babel.linkpreview import LinkPreview, normalize_url

    post = "https://www.reddit.com/r/drumcorps/comments/1yf2cmi/gh_attends/"

    def preview(url):  # a share link resolves to the post, as fetch_preview does
        real = post if "/s/" in url else url
        return LinkPreview(url=real, canonical_url=normalize_url(real), source="reddit", title="GH Attends")

    monkeypatch.setattr(library_mod, "fetch_preview", preview)
    first = lib.add_link(post)
    again = lib.add_link("https://www.reddit.com/r/drumcorps/s/YgQ4dX9spo", note="saw this twice")
    assert again.duplicate and again.item["id"] == first.item["id"]
    assert again.item["annotations"][0]["body"] == "saw this twice"

    def tiktok(url):
        return LinkPreview(url=url, canonical_url=normalize_url(url), source="tiktok",
                           title="tiktok.com/@scout2015/video/671", author="@scout2015")

    monkeypatch.setattr(library_mod, "fetch_preview", tiktok)
    it = lib.add_link("https://www.tiktok.com/@scout2015/video/671").item
    assert it["display_title"] == "TikTok by @scout2015"
