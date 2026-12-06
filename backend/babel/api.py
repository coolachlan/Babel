"""HTTP API. Run with:  python -m babel   (or uvicorn babel.api:app)"""

from __future__ import annotations

import logging
import os
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .config import REPO_ROOT, settings
from .db import Database
from .embedder import embedder_status, load_embedder
from .library import Library, NotFound, SaveResult
from .search import SearchEngine, parse_query

log = logging.getLogger("babel")


class State:
    lib: Library | None = None
    search: SearchEngine | None = None
    reindexing: dict = {"running": False, "done": 0, "total": 0}


state = State()


def _boot() -> None:
    settings.ensure_dirs()
    os.environ.setdefault("HF_HOME", str(settings.data_dir / "hf-cache"))
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    db = Database(settings.db_path)
    emb = load_embedder()
    state.lib = Library(settings, db, emb)
    state.search = SearchEngine(state.lib)
    missing = state.lib.missing_embeddings()
    if missing:  # e.g. first run with the real model after using the fake one
        def work():
            state.reindexing.update(running=True, done=0, total=len(missing))
            for item_id in missing:
                state.lib.reindex([item_id])
                state.reindexing["done"] += 1
            state.reindexing["running"] = False
        threading.Thread(target=work, daemon=True).start()


@asynccontextmanager
async def lifespan(app: FastAPI):
    if state.lib is None:
        _boot()
    yield


app = FastAPI(title="Babel", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])
settings.ensure_dirs()
app.mount("/media", StaticFiles(directory=settings.media_dir), name="media")


@app.exception_handler(NotFound)
async def _nf(_: Request, exc: NotFound):
    return JSONResponse({"detail": "Babel couldn't find that on any shelf."}, status_code=404)


@app.exception_handler(ValueError)
async def _bad(_: Request, exc: ValueError):
    return JSONResponse({"detail": str(exc)}, status_code=400)


def lib() -> Library:
    assert state.lib is not None
    return state.lib


def eng() -> SearchEngine:
    assert state.search is not None
    return state.search


def _saved(r: SaveResult) -> dict:
    auto = [] if r.duplicate else eng().auto_sort(r.item["id"])
    item = lib().get_item(r.item["id"]) if auto else r.item
    return {"item": item, "duplicate": r.duplicate, "possible_duplicate_of": r.possible_duplicate_of,
            "auto_shelved": auto, "suggestions": eng().shelf_suggestions(r.item["id"])}


# ---------------------------------------------------------------------- status

@app.get("/api/health")
def health():
    return {"ok": True, "embedder": embedder_status(), "reindexing": state.reindexing,
            "stats": lib().stats()}


# ---------------------------------------------------------------------- items

class LinkIn(BaseModel):
    url: str
    note: str | None = None


class TextIn(BaseModel):
    text: str
    title: str | None = None
    note: str | None = None


class ItemPatch(BaseModel):
    title: str | None = None
    description: str | None = None
    tags: list[str] | None = None


class NoteIn(BaseModel):
    body: str


@app.get("/api/items")
def list_items(status: str | None = None, kind: str | None = None, source: str | None = None,
               shelf: str | None = None, tag: str | None = None, q: str | None = None,
               sort: str = "newest", limit: int = 60, offset: int = 0, deleted: bool = False):
    return lib().list_items(status=status, kind=kind, source=source, shelf_id=shelf, tag=tag, text=q,
                            sort=sort, limit=min(limit, 200), offset=offset, deleted=deleted)


@app.post("/api/items/link")
def add_link(body: LinkIn):
    return _saved(lib().add_link(body.url, note=body.note))


@app.post("/api/items/text")
def add_text(body: TextIn):
    return _saved(lib().add_text(body.text, title=body.title, note=body.note))


@app.post("/api/items/upload")
async def upload(files: list[UploadFile] = File(...), note: str | None = Form(None)):
    out, errors = [], []
    for f in files:
        data = await f.read()
        try:
            out.append(_saved(lib().add_file(f.filename or "upload", data, note=note)))
        except ValueError as exc:
            errors.append({"filename": f.filename, "error": str(exc)})
    return {"saved": out, "errors": errors}


@app.get("/api/items/{item_id}")
def get_item(item_id: str):
    return lib().get_item(item_id)


@app.patch("/api/items/{item_id}")
def patch_item(item_id: str, body: ItemPatch):
    return lib().update_item(item_id, title=body.title, description=body.description, tags=body.tags)


@app.delete("/api/items/{item_id}")
def delete_item(item_id: str):
    lib().delete_item(item_id)
    return {"ok": True, "undo": f"/api/items/{item_id}/restore"}


@app.post("/api/items/{item_id}/restore")
def restore_item(item_id: str):
    return lib().restore_item(item_id)


@app.post("/api/items/{item_id}/open")
def open_item(item_id: str):
    return lib().mark_opened(item_id)


@app.post("/api/items/{item_id}/annotations")
def add_note(item_id: str, body: NoteIn):
    return lib().add_annotation(item_id, body.body)


@app.delete("/api/annotations/{annotation_id}")
def delete_note(annotation_id: str):
    return lib().delete_annotation(annotation_id)


@app.get("/api/items/{item_id}/related")
def related(item_id: str, limit: int = 8):
    return eng().related(item_id, limit=limit)


@app.get("/api/items/{item_id}/shelf-suggestions")
def shelf_suggestions(item_id: str):
    return eng().shelf_suggestions(item_id)


# ---------------------------------------------------------------------- search

class SearchIn(BaseModel):
    query: str
    limit: int = Field(20, ge=1, le=100)
    kind: str | None = None
    source: str | None = None
    shelf_id: str | None = None
    status: str | None = None


@app.post("/api/search")
def search(body: SearchIn):
    return eng().search(body.query, limit=body.limit, kind=body.kind, source=body.source,
                        shelf_id=body.shelf_id, status=body.status)


class HelpDeskIn(BaseModel):
    turns: list[str]
    refine: dict[str, str | None] = {}
    exclude: list[str] = []
    limit: int = Field(12, ge=1, le=50)


@app.post("/api/helpdesk")
def help_desk(body: HelpDeskIn):
    return eng().help_desk(body.turns, refine=body.refine, exclude=body.exclude, limit=body.limit)


@app.get("/api/parse")
def parse(q: str):
    return parse_query(q).as_dict()


class RecommendIn(BaseModel):
    brief: str = ""
    keep: list[str] = []
    drop: list[str] = []
    limit: int = 24


@app.post("/api/recommend")
def recommend(body: RecommendIn):
    return eng().recommend(body.brief, keep=body.keep, drop=body.drop, limit=body.limit)


@app.get("/api/map")
def library_map():
    return eng().map_points()


# ---------------------------------------------------------------------- shelves

class ShelfIn(BaseModel):
    name: str
    description: str = ""
    color: str = "green"
    icon: str = "book"
    auto_sort: bool = False


class ShelfPatch(BaseModel):
    name: str | None = None
    description: str | None = None
    color: str | None = None
    icon: str | None = None
    auto_sort: bool | None = None


@app.get("/api/shelves")
def list_shelves():
    return lib().list_shelves()


@app.post("/api/shelves")
def create_shelf(body: ShelfIn):
    return lib().create_shelf(**body.model_dump())


@app.patch("/api/shelves/{shelf_id}")
def patch_shelf(shelf_id: str, body: ShelfPatch):
    return lib().update_shelf(shelf_id, **body.model_dump())


@app.delete("/api/shelves/{shelf_id}")
def delete_shelf(shelf_id: str):
    lib().delete_shelf(shelf_id)
    return {"ok": True}


@app.put("/api/shelves/{shelf_id}/items/{item_id}")
def shelve(shelf_id: str, item_id: str, added_by: str = "user"):
    return lib().shelve(item_id, shelf_id, added_by=added_by)


@app.delete("/api/shelves/{shelf_id}/items/{item_id}")
def unshelve(shelf_id: str, item_id: str):
    return lib().unshelve(item_id, shelf_id)


@app.get("/api/cart/suggestions")
def cart_suggestions():
    return eng().cart_suggestions()


@app.get("/api/shelf-ideas")
def shelf_ideas():
    return eng().shelf_ideas()


# ---------------------------------------------------------------------- reading rooms

class RoomIn(BaseModel):
    name: str = ""
    brief: str = ""


class RoomPatch(BaseModel):
    name: str | None = None
    brief: str | None = None


def _room_view(room: dict) -> dict:
    pinned = lib().get_items(room["pinned_ids"])
    room["pinned"] = [pinned[i] for i in room["pinned_ids"] if i in pinned]
    room["recommendations"] = eng().recommend(room["brief"], keep=room["pinned_ids"],
                                              drop=room["dismissed_ids"])
    return room


@app.get("/api/rooms")
def list_rooms():
    return lib().list_rooms()


@app.post("/api/rooms")
def create_room(body: RoomIn):
    return lib().create_room(body.name, body.brief)


@app.get("/api/rooms/{room_id}")
def get_room(room_id: str):
    return _room_view(lib().get_room(room_id))


@app.patch("/api/rooms/{room_id}")
def patch_room(room_id: str, body: RoomPatch):
    return _room_view(lib().update_room(room_id, body.name, body.brief))


@app.delete("/api/rooms/{room_id}")
def delete_room(room_id: str):
    lib().delete_room(room_id)
    return {"ok": True}


@app.put("/api/rooms/{room_id}/items/{item_id}")
def room_feedback(room_id: str, item_id: str, feedback: int = 1):
    return _room_view(lib().room_feedback(room_id, item_id, feedback))


@app.delete("/api/rooms/{room_id}/items/{item_id}")
def room_clear(room_id: str, item_id: str):
    return _room_view(lib().room_feedback(room_id, item_id, None))


# ---------------------------------------------------------------------- frontend (built)

class SPAStaticFiles(StaticFiles):
    """Serve the built React app; unknown paths (e.g. /help-desk) get index.html."""

    async def get_response(self, path: str, scope):
        from starlette.exceptions import HTTPException as StarletteHTTPException
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code == 404 and not path.startswith(("api/", "media/")):
                return await super().get_response("index.html", scope)
            raise


_dist = REPO_ROOT / "frontend" / "dist"
if _dist.exists():
    app.mount("/", SPAStaticFiles(directory=_dist, html=True), name="app")
