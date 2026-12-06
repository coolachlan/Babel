"""In-memory vector index.

A personal library is small (thousands of items, not millions), so exact brute-force
cosine similarity with numpy takes a few milliseconds and needs no extra database.
Vectors persist in SQLite; this index is rebuilt from it at startup.

Each item can have a "text" vector and/or an "image" vector. We also keep a "fused"
vector (normalized mean of the item's vectors) used for item-to-item similarity:
related items, shelf centroids, reading rooms, the constellation map.
"""

from __future__ import annotations

import threading

import numpy as np

from .db import Database
from .embedder import l2_normalize

MODALITIES = ("text", "image", "fused")


class _Matrix:
    def __init__(self, dim: int):
        self.dim = dim
        self.ids: list[str] = []
        self.pos: dict[str, int] = {}
        self.mat = np.zeros((0, dim), dtype=np.float32)

    def upsert(self, item_id: str, vec: np.ndarray) -> None:
        vec = np.asarray(vec, dtype=np.float32).reshape(1, -1)
        if item_id in self.pos:
            self.mat[self.pos[item_id]] = vec
        else:
            self.pos[item_id] = len(self.ids)
            self.ids.append(item_id)
            self.mat = np.vstack([self.mat, vec])

    def remove(self, item_id: str) -> None:
        i = self.pos.pop(item_id, None)
        if i is None:
            return
        last = len(self.ids) - 1
        if i != last:  # move last row into the hole
            moved = self.ids[last]
            self.ids[i] = moved
            self.mat[i] = self.mat[last]
            self.pos[moved] = i
        self.ids.pop()
        self.mat = self.mat[:last]

    def get(self, item_id: str) -> np.ndarray | None:
        i = self.pos.get(item_id)
        return None if i is None else self.mat[i]


class VectorIndex:
    def __init__(self, dim: int):
        self.dim = dim
        self.model = ""
        self._lock = threading.RLock()
        self._m = {m: _Matrix(dim) for m in MODALITIES}

    def load(self, db: Database, model: str) -> int:
        with self._lock:
            self.model = model
            self._m = {m: _Matrix(self.dim) for m in MODALITIES}
            rows = db.all(
                "SELECT e.item_id, e.modality, e.vector FROM embeddings e "
                "JOIN items i ON i.id = e.item_id WHERE e.model = ? AND i.deleted_at IS NULL",
                (model,),
            )
            per_item: dict[str, dict[str, np.ndarray]] = {}
            for r in rows:
                v = np.frombuffer(r["vector"], dtype=np.float32)
                if v.shape[0] != self.dim:
                    continue
                per_item.setdefault(r["item_id"], {})[r["modality"]] = v
            for item_id, vecs in per_item.items():
                self._set_item(item_id, vecs)
            return len(per_item)

    def _set_item(self, item_id: str, vecs: dict[str, np.ndarray]) -> None:
        for m in ("text", "image"):
            if m in vecs:
                self._m[m].upsert(item_id, vecs[m])
            else:
                self._m[m].remove(item_id)
        avail = [vecs[m] for m in ("text", "image") if m in vecs]
        if avail:
            self._m["fused"].upsert(item_id, l2_normalize(np.mean(avail, axis=0)))
        else:
            self._m["fused"].remove(item_id)

    def set_item(self, item_id: str, vecs: dict[str, np.ndarray]) -> None:
        with self._lock:
            self._set_item(item_id, vecs)

    def remove_item(self, item_id: str) -> None:
        with self._lock:
            for m in self._m.values():
                m.remove(item_id)

    def get(self, item_id: str, modality: str = "fused") -> np.ndarray | None:
        with self._lock:
            v = self._m[modality].get(item_id)
            return None if v is None else v.copy()

    def similarities(self, query: np.ndarray, modality: str) -> tuple[list[str], np.ndarray]:
        """Cosine similarity of a (normalized) query against every vector of a modality."""
        with self._lock:
            m = self._m[modality]
            if not m.ids:
                return [], np.zeros(0, dtype=np.float32)
            return list(m.ids), m.mat @ np.asarray(query, dtype=np.float32)

    def matrix(self, modality: str = "fused") -> tuple[list[str], np.ndarray]:
        with self._lock:
            m = self._m[modality]
            return list(m.ids), m.mat.copy()

    def count(self, modality: str = "fused") -> int:
        return len(self._m[modality].ids)
