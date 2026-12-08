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

    def fake_add_link(url, note=None):  # no network in tests
        seen["url"] = url
        return lib.add_text("pretend page for " + url)

    monkeypatch.setattr(lib, "add_link", fake_add_link)
    r = phone().post("/api/share", data={"text": "Check out this video! https://vm.tiktok.com/ZMabc123/."},
                     headers=auth)
    assert r.status_code == 200, r.text
    assert seen["url"] == "https://vm.tiktok.com/ZMabc123/"

    assert phone().post("/api/share", data={}, headers=auth).status_code == 400
