# Babel

A personal library for things you save across apps, looked after by Babel, a mole librarian.
Save images, links and notes; find them again by describing them vaguely ("that purple
fish shirt reel from last week", "a photo of the night sky").

**Core technical feature:** a locally running multimodal embedding model
([EmbeddingGemma 2](https://ai.google.dev/gemma/docs/embeddinggemma/model_card_2)) puts text and
images in one vector space. Search, related items, shelf suggestions, auto-tags/alt text,
duplicate detection, Help Desk follow-up questions, new-shelf ideas and reading-room
recommendations all reuse those same vectors.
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
| `BABEL_DUST_AFTER_DAYS` | `60` | Dusty Shelf: suggest saves untouched (not opened, noted or pinned) this long |
| `BABEL_DUST_GRACE_DAYS` | `30` | Dusty Shelf: keep put-aside originals this long before suggesting clearing |
| `BABEL_SHARE_CODE` | generated | code other devices must send in `--lan` mode (kept in `data/share-code.txt`) |

### Saving from a phone

`backend\run.py --lan` also listens on the Wi-Fi network and prints the laptop's address plus a
share code. Requests from other devices must send `Authorization: Bearer <code>`; requests from
the laptop itself don't need it. Phones save through `POST /api/share`. The iPhone share extension
handoff is in [docs/ios-share-extension.md](docs/ios-share-extension.md). No Xcode? A share-sheet
Shortcut calls the same endpoint: see [docs/ios-shortcut.md](docs/ios-shortcut.md).

## Tests & retrieval eval

```powershell
cd backend
.\.venv\Scripts\python -m pytest -q             # core + Phase 2 tests (fake embedder, a few seconds)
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
  ocr.py           reads text in pictures (RapidOCR, local) and judges if it's the main part
  starmap.py       Star Map: t-SNE layout, constellations (clusters) and their names
  dusty.py         Dusty Shelf: forgotten-save suggestions, packing small, bring back, clearing
  access.py        share code for phone mode (run.py --lan)
  api.py           FastAPI routes; also serves the built frontend
  seed_data.py     sample library + eval queries
frontend/src/
  pages/           Library (The Stacks), Help Desk, Returns Cart, Shelves, Reading Rooms, Star Map, Dusty Shelf, Settings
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
* **Help Desk conversation.** Each detail you add is joined onto the earlier ones and re-searched
  as one description. When the results are ambiguous, Babel asks one scripted follow-up
  (kind of thing, when, or which app) only if the top results actually split on that facet, so
  the answer is useful. If nothing scores well it asks for a detail instead. Answers boost
  matching items rather than filtering, and "None of these" excludes what you've already seen.
  Boosts are damped for weak matches, so "this week" can't push an unrelated recent item to the top.
* **Reading Rooms.** Describe a project and Babel recommends saves for it. Pinning and "Not for this"
  feed back into the search (Rocchio-style: the brief, plus pinned items, minus dismissed ones), so
  the list improves as you curate. Each recommendation is labelled strong, possible or weak.
* **Returns Cart.** New saves wait here with shelf suggestions ("accept all" can be undone). Babel
  also spots groups of 3+ unsorted items that are unusually similar to each other and offers to
  make them a new shelf.
* **Auto-sort (opt-in per shelf).** A new save goes straight onto a shelf only when the match is
  strong, or clearly better than any other shelf. The save dialog says so and offers Undo.
* **Star Map.** The whole library as a night sky (`GET /api/starmap`). Saves the model thinks are
  alike sit close together (t-SNE). Each modality is centred on its own mean first, so pictures
  mix with links about the same thing instead of all ending up on one side (the "modality gap").
  Groups that are unusually close become constellations, drawn as the shortest tree joining their
  stars. A constellation takes the name of your shelf if most of it is on one, otherwise the
  vocabulary tag that sets it apart from the rest of the library. "Light up" runs a normal search
  and highlights the matches. Each new layout starts from the previous one and is rotated to match
  it, so stars stay put as you save more. There's a List view as a text alternative, plus keyboard
  access and high-contrast styling.
* **Text in pictures.** Screenshots, notes and slides are read locally (RapidOCR, small ONNX
  models bundled with the package, CPU, about 0.1-3 s per picture). Status bars, toolbars, low-
  confidence guesses and stray characters are dropped, and run-together words are re-spaced. The
  text only counts as the *main part* of a picture when there are enough words covering enough of
  it, so a shop sign in a holiday photo doesn't take over. When it does count, the description
  starts with "Text in it: ...", the title uses the headline (the first big line), the alt text
  includes the words, and the full text joins the item's text vector, so you can search by what
  the screenshot said. A description you've edited is never replaced. Pictures saved earlier are
  re-read in the background at startup (bump `ocr.VERSION` to re-read after changing the rules).
  Without the package installed, Babel skips this and works as before.
* **Voice input.** Help Desk, notes and "why I saved this" fields accept dictation (browser Web
  Speech API; some browsers process speech online, and the button's tooltip says so).
* **Lightweight storage.** Links keep a ~30 KB thumbnail, not the page. Uploaded images keep a
  resized copy (max 1600 px WebP) plus thumbnail. Exact duplicates (same file or same cleaned URL)
  are merged; near-identical images are flagged.
* **Dusty Shelf (long-term storage).** Babel suggests saves that are gathering dust: nothing has
  opened, noted or pinned them for 60+ days, and they aren't close to anything saved or opened in
  the last month. That last check uses the same embeddings: each save's similarity to its nearest
  recent save is compared with the rest of the library's. Reasons are shown ("saved 5 months ago,
  never opened", "a newer near-copy is in your library"); "Keep it" stops a suggestion. Moving a
  save there takes it out of the Stacks, Returns Cart and shelf views and packs it small: the
  full-size picture and thumbnail are put aside in `data/dusty/` and a 320 px "dust jacket" stands
  in. Title, description, tags, alt text, text in the picture, notes, link, dates, shelves and
  vectors all stay, so search, the Help Desk and related items still find it. "Bring back" restores
  it exactly. After 30 days Babel suggests clearing the put-aside originals to free the space for
  good. That's the one step that can't be fully undone, so it asks first: a cleared picture comes
  back as its jacket, and a link fetches its preview again. Nothing moves or gets deleted without a
  click. Code: `backend/babel/dusty.py`.
* **Undo everywhere.** Deletes are soft and every shelf change can be undone.
* **Accessibility.** Atkinson Hyperlegible body font, text size up to 150%, high-contrast theme,
  reduced motion, Plain mode (no mole, plain labels), status shown as icon + text, never colour alone.

## Status

Phase 1 (core infrastructure) and Phase 2 (Help Desk conversation, Reading Rooms, Returns Cart
with shelf ideas, opt-in auto-sort, voice input, related content, annotations) are done.
Phase 3 so far: the Star Map, text in pictures, the Dusty Shelf, and a phone-sharing backend (`run.py --lan`, `POST /api/share`; the
iPhone app is a separate piece, see [docs/ios-share-extension.md](docs/ios-share-extension.md)).
Other ideas: resurfacing.
