"""Runtime configuration, read from environment variables.

BABEL_DATA_DIR   where the database, thumbnails and model caches live (default: <repo>/data)
BABEL_EMBEDDER   "auto" (default) tries EmbeddingGemma 2 and falls back to the fake embedder,
                 "gemma" requires the real model, "fake" never loads it (fast, for UI work/tests)
BABEL_MODEL_ID   Hugging Face id of the embedding model (default: google/embeddinggemma-2)
BABEL_EMBED_DIM  Matryoshka truncation: 768 (default), 512 or 256
BABEL_DEVICE     force "cuda" or "cpu" (default: cuda if available)
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


@dataclass
class Settings:
    data_dir: Path = field(
        default_factory=lambda: Path(os.environ.get("BABEL_DATA_DIR", REPO_ROOT / "data")).resolve()
    )
    embedder: str = field(default_factory=lambda: os.environ.get("BABEL_EMBEDDER", "auto").lower())
    model_id: str = field(default_factory=lambda: os.environ.get("BABEL_MODEL_ID", "google/embeddinggemma-2"))
    embed_dim: int = field(default_factory=lambda: int(os.environ.get("BABEL_EMBED_DIM", "768")))
    device: str | None = field(default_factory=lambda: os.environ.get("BABEL_DEVICE") or None)

    @property
    def db_path(self) -> Path:
        return self.data_dir / "babel.sqlite3"

    @property
    def media_dir(self) -> Path:
        return self.data_dir / "media"

    def ensure_dirs(self) -> None:
        for sub in ("media/thumbs", "media/images"):
            (self.data_dir / sub).mkdir(parents=True, exist_ok=True)


settings = Settings()
