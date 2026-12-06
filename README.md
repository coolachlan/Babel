# Babel

A personal library for things you save across apps, looked after by Babel, a mole librarian.
Save images, links and notes; find them again by describing them vaguely ("that purple
fish shirt reel from last week", "a photo of the night sky").

**Core technical feature:** a locally running multimodal embedding model
([EmbeddingGemma 2](https://ai.google.dev/gemma/docs/embeddinggemma/model_card_2)) puts text and
images in one vector space. Search, related items, shelf suggestions, auto-tags/alt text,
duplicate detection and (next) reading-room recommendations all reuse those same vectors.
Nothing leaves your machine except fetching previews of links you save.

## Run it

Prerequisites: Python 3.11+ and Node 20+. An NVIDIA GPU is optional; CPU works, just slower.

```powershell
# 1. Backend (first time only)
cd backend
python -m venv .venv
.\.venv\Scripts\python -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu126
.\.venv\Scripts\python -m pip install -r requirements.txt

# 2. Frontend (first time only)
cd ..\frontend
npm install
npm run build

# 3. Start (from the repo root). The first start downloads the model (~1.5 GB).
cd ..
.\backend\.venv\Scripts\python backend\run.py
```

Open http://127.0.0.1:8000. Optional: `backend\run.py --seed` fills the library with sample content.

For frontend development, run the backend as above plus `npm run dev` in `frontend/`,
then open http://localhost:5173 (hot reload; API calls are proxied to :8000).

### Without the model

`$env:BABEL_EMBEDDER = "fake"` uses a tiny hashing embedder instead: instant, no download.
Text search behaves like keyword search and picture search won't work, but every screen
works, so teammates can build UI on any laptop. If the real model fails to load, Babel falls
back to this automatically and the sidebar says "Practice mode".

| Variable | Default | Meaning |
|---|---|---|
| `BABEL_EMBEDDER` | `auto` | `auto` (try model, fall back), `gemma` (require model), `fake` |
| `BABEL_DATA_DIR` | `./data` | database, thumbnails, model cache |
| `BABEL_EMBED_DIM` | `768` | Matryoshka truncation: 768 / 512 / 256 |
| `BABEL_DEVICE` | auto | force `cuda` or `cpu` |
| `BABEL_USER_AGENT` | BabelLibrary/0.1 | identity used when fetching link previews |

## Tests & retrieval eval

```powershell
cd backend
.\.venv\Scripts\python -m pytest -q             # core tests (fake embedder, ~1 s)
.\.venv\Scripts\python scripts\eval.py          # fake vs EmbeddingGemma 2 on 29 vague queries
```

Latest results are in [backend/eval_results.md](backend/eval_results.md). EmbeddingGemma 2 ranks the right
item first for 29/29 queries (including 10 image-only items, where no text exists at all) vs
41% for the keyword-style fallback. Caveat: the sample library is small (32 items) and the
queries were written by us, so treat this as a sanity check, not a benchmark.

## How it works

```
backend/babel/
  embedder.py      EmbeddingGemma 2 (sentence-transformers) + FakeEmbedder, same interface
  vector_index.py  in-memory numpy index (text / image / fused vectors), rebuilt from SQLite
  library.py       ingestion (files, links, notes), dedupe, editing, shelves, re-embedding
  linkpreview.py   URL cleanup (tracking params), OpenGraph / oEmbed / schema.org previews
  search.py        query hints, cross-modal scoring, related items, shelf suggestions, recommend
  tags.py          zero-shot auto-tags from the same embeddings (double as alt text)
  api.py           FastAPI routes; also serves the built frontend
  seed_data.py     sample library + eval queries
frontend/src/
  pages/           Library (The Stacks), Help Desk, Returns Cart, Shelves, Reading Rooms, Settings
  components/      Mole, catalog cards, add dialog, toasts
```

Key ideas:

* **One vector space.** Each item gets a text vector (title, description, page text, your notes)
  and/or an image vector (the picture or link thumbnail). Queries are embedded once and compared
  with both.
* **Modality-gap calibration.** Text-to-text and text-to-image similarities live on different
  scales, so scores are z-normalized per modality before combining.
* **Soft hints, not hard filters.** "On Instagram", "a picture" and "a week ago" are parsed with
  rules and *boost* matching items, so near-misses still appear as "closest matches".
* **Confidence.** Babel says "this is the one" only when the top result clearly beats the
  runner-up; otherwise it offers the closest matches.
* **Shelf suggestions.** A shelf's vector blends its name/description with the centroid of its
  items (examples count for more as the shelf fills up). An item is suggested for a shelf when it's
  unusually close compared with the rest of the library. Nothing moves without a click.
* **Lightweight storage.** Links keep a ~30 KB thumbnail, not the page. Uploaded images keep a
  resized copy (max 1600 px WebP) plus thumbnail. Exact duplicates (same file or same cleaned URL)
  are merged; near-identical images are flagged.
* **Undo everywhere.** Deletes are soft and every shelf change can be undone.
* **Accessibility.** Atkinson Hyperlegible body font, text size up to 150%, high-contrast theme,
  reduced motion, Plain mode (no mole, plain labels), status shown as icon + text, never colour alone.

## Status

Phase 1 (core infrastructure) is done. Phase 2: Help Desk follow-up questions and voice input,
Reading Rooms UI (backend `POST /api/recommend` already exists), auto-sort shelves, related-content
polish. Phase 3 ideas: constellation map (`GET /api/map` already returns 2D positions), resurfacing,
decay/archiving, share-target PWA.
