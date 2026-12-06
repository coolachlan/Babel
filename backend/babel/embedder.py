"""The embedding engine: one model, one vector space for text and images.

Everything "smart" in Babel (search, related items, shelf suggestions, reading rooms,
auto-tags, near-duplicate detection) is built on the vectors produced here.

Two implementations share one interface:

* GemmaEmbedder  - google/embeddinggemma-2 running locally via sentence-transformers.
* FakeEmbedder   - deterministic hashing embedder with no model download. Text search
                   works roughly like keyword search; images only match visually similar
                   images. Use it for UI work, tests, or machines without the model.
"""

from __future__ import annotations

import hashlib
import logging
import re
import threading
from dataclasses import dataclass
from typing import Protocol, Sequence

import numpy as np
from PIL import Image

from .config import settings

log = logging.getLogger("babel.embedder")

QUERY_PROMPT = "task: search result | query: "


def l2_normalize(m: np.ndarray) -> np.ndarray:
    m = np.asarray(m, dtype=np.float32)
    if m.ndim == 1:
        n = np.linalg.norm(m)
        return m / n if n > 0 else m
    n = np.linalg.norm(m, axis=1, keepdims=True)
    n[n == 0] = 1.0
    return m / n


@dataclass
class Doc:
    """A text document to embed. Title is optional (EmbeddingGemma uses 'title: none')."""

    text: str
    title: str | None = None


class Embedder(Protocol):
    name: str  # stored next to every vector, so switching models triggers a re-index
    dim: int
    device: str
    cross_modal: bool  # can text queries meaningfully match images?

    def embed_queries(self, queries: Sequence[str]) -> np.ndarray: ...
    def embed_documents(self, docs: Sequence[Doc]) -> np.ndarray: ...
    def embed_images(self, images: Sequence[Image.Image]) -> np.ndarray: ...


# --------------------------------------------------------------------------- Gemma


class GemmaEmbedder:
    cross_modal = True
    suggest_min = 1.25  # shelf-suggestion threshold, calibrated on the sample library

    def __init__(self, model_id: str, dim: int = 768, device: str | None = None):
        import torch
        from sentence_transformers import SentenceTransformer

        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        # EmbeddingGemma 2 must not run in float16 (NaNs); bf16 on modern GPUs, else fp32.
        if self.device == "cuda" and torch.cuda.is_bf16_supported():
            dtype = torch.bfloat16
        else:
            dtype = torch.float32
        kwargs = dict(
            device=self.device,
            model_kwargs={"torch_dtype": dtype},
            truncate_dim=dim if dim < 768 else None,
        )
        # Prefer the downloaded copy so startup works offline and never phones home;
        # only go online if the model has not been downloaded yet.
        self.model = None
        for local_only in (True, False):
            try:
                # We only need text + image, so skip loading the audio encoder (saves memory).
                self.model = SentenceTransformer(model_id, config_kwargs={"audio_config": None},
                                                 local_files_only=local_only, **kwargs)
                break
            except Exception as exc:
                if local_only:
                    log.info("Model not cached locally yet; downloading (%s)", type(exc).__name__)
                    continue
                raise
        self.dim = dim
        self.name = f"{model_id}@{dim}"
        self._lock = threading.Lock()
        log.info("Loaded %s on %s (%s)", model_id, self.device, dtype)

    def _encode(self, inputs: list, batch_size: int) -> np.ndarray:
        if not inputs:
            return np.zeros((0, self.dim), dtype=np.float32)
        with self._lock:
            out = self.model.encode(
                inputs,
                prompt="",  # we add task prefixes ourselves; "" disables any default prompt
                batch_size=batch_size,
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            )
        return l2_normalize(out)

    def embed_queries(self, queries: Sequence[str]) -> np.ndarray:
        return self._encode([QUERY_PROMPT + q for q in queries], batch_size=32)

    def embed_documents(self, docs: Sequence[Doc]) -> np.ndarray:
        texts = [f"title: {(d.title or 'none').strip() or 'none'} | text: {d.text}" for d in docs]
        return self._encode(texts, batch_size=16)

    def embed_images(self, images: Sequence[Image.Image]) -> np.ndarray:
        return self._encode([{"image": im.convert("RGB")} for im in images], batch_size=4)


# --------------------------------------------------------------------------- Fake

_WORD = re.compile(r"[a-z0-9]+")


def _stem(w: str) -> str:
    for suf in ("ing", "ed", "es", "s"):
        if len(w) > len(suf) + 2 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def _h(token: str) -> int:
    return int.from_bytes(hashlib.blake2b(token.encode(), digest_size=8).digest(), "little")


class FakeEmbedder:
    """Feature-hashing embedder. Deterministic, instant, no downloads."""

    cross_modal = False
    device = "cpu"
    suggest_min = 1.0  # hashing similarities are flatter, so the bar is lower

    def __init__(self, dim: int = 768):
        self.dim = dim
        self.name = f"fake-hash@{dim}"
        rng = np.random.default_rng(79)
        self._img_proj = rng.standard_normal((8 * 8 * 3 + 48, dim)).astype(np.float32)

    def _text_vec(self, text: str) -> np.ndarray:
        v = np.zeros(self.dim, dtype=np.float32)
        words = [_stem(w) for w in _WORD.findall(text.lower())]
        for w in words:
            h = _h("w:" + w)
            v[h % self.dim] += 1.0 if (h >> 63) & 1 else -1.0
            for i in range(max(1, len(w) - 2)):  # char trigrams give a little fuzziness
                g = _h("g:" + w[i : i + 3])
                v[g % self.dim] += 0.3 if (g >> 63) & 1 else -0.3
        return l2_normalize(v)

    def embed_queries(self, queries: Sequence[str]) -> np.ndarray:
        return np.stack([self._text_vec(q) for q in queries]) if queries else np.zeros((0, self.dim), np.float32)

    def embed_documents(self, docs: Sequence[Doc]) -> np.ndarray:
        if not docs:
            return np.zeros((0, self.dim), np.float32)
        return np.stack([self._text_vec(f"{d.title or ''} {d.text}") for d in docs])

    def embed_images(self, images: Sequence[Image.Image]) -> np.ndarray:
        out = []
        for im in images:
            rgb = im.convert("RGB")
            tiny = np.asarray(rgb.resize((8, 8)), dtype=np.float32).ravel() / 255.0
            hsv = np.asarray(rgb.convert("HSV").resize((64, 64)), dtype=np.float32)
            hist = np.concatenate(
                [np.histogram(hsv[..., c], bins=16, range=(0, 255))[0] for c in range(3)]
            ).astype(np.float32)
            hist /= hist.sum() or 1.0
            feats = np.concatenate([tiny - tiny.mean(), hist * 4])
            out.append(l2_normalize(feats @ self._img_proj))
        return np.stack(out) if out else np.zeros((0, self.dim), np.float32)


# --------------------------------------------------------------------------- loading

_embedder: Embedder | None = None
_status: dict = {"state": "not-loaded"}


def load_embedder() -> Embedder:
    """Load the configured embedder once. In 'auto' mode, failures fall back to FakeEmbedder."""
    global _embedder, _status
    if _embedder is not None:
        return _embedder
    mode = settings.embedder
    if mode in ("auto", "gemma"):
        try:
            _embedder = GemmaEmbedder(settings.model_id, settings.embed_dim, settings.device)
            _status = {"state": "ready", "model": settings.model_id, "device": _embedder.device}
            return _embedder
        except Exception as exc:
            if mode == "gemma":
                raise
            log.warning("Could not load %s, falling back to fake embedder: %s", settings.model_id, exc)
            _status = {"state": "fallback", "reason": f"{type(exc).__name__}: {exc}"[:500]}
    else:
        _status = {"state": "fake"}
    _embedder = FakeEmbedder(settings.embed_dim)
    _status.update({"model": _embedder.name, "device": "cpu"})
    return _embedder


def get_embedder() -> Embedder:
    return _embedder or load_embedder()


def embedder_status() -> dict:
    e = _embedder
    return {**_status, "name": e.name if e else None, "dim": e.dim if e else None,
            "cross_modal": e.cross_modal if e else None}


def set_embedder(e: Embedder) -> None:
    """For tests."""
    global _embedder, _status
    _embedder = e
    _status = {"state": "test", "model": e.name, "device": e.device}
