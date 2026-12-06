"""Zero-shot auto-tags, using the same embedding model (no extra AI system).

Every candidate tag is embedded once as a short text query. An item's tags are the
vocabulary entries whose vectors sit unusually close to the item's vector (z-score
against the whole vocabulary, so the threshold adapts to each model's similarity scale).
Tags double as alt text and as clickable filters in the library.
"""

from __future__ import annotations

import hashlib
import json

import numpy as np

from .db import Database
from .embedder import Embedder

# (tag, phrase used for embedding)
VOCAB: list[tuple[str, str]] = [
    # content type
    ("screenshot", "a screenshot of a phone or computer screen"),
    ("meme", "an internet meme with caption text"),
    ("text post", "a social media post that is mostly text"),
    ("chart", "a chart, graph or data visualization"),
    ("diagram", "a diagram or flowchart"),
    ("map", "a map"),
    ("document", "a scanned document or page of text"),
    ("receipt", "a receipt or ticket"),
    ("poster", "a poster or flyer"),
    ("recipe", "a recipe with ingredients and cooking steps"),
    ("tutorial", "a step-by-step tutorial or how-to guide"),
    ("article", "a news article or blog post"),
    ("job posting", "a job listing, internship or career opportunity"),
    ("event", "an event announcement with a date and place"),
    ("product", "a product for sale in a shop"),
    ("quote", "an inspirational quote"),
    ("video", "a video clip"),
    ("music", "a song, album or music"),
    ("research", "an academic paper or research"),
    ("code", "programming code or software"),
    # art & design
    ("illustration", "a digital illustration or drawing"),
    ("painting", "a painting"),
    ("sketch", "a pencil sketch"),
    ("concept art", "concept art for a game or film"),
    ("character design", "a character design sheet"),
    ("3d render", "a 3D render"),
    ("photography", "an artistic photograph"),
    ("typography", "typography and lettering"),
    ("logo", "a logo or brand identity"),
    ("ui design", "a user interface or app design"),
    ("architecture", "architecture and buildings"),
    ("interior design", "a room interior design"),
    ("fashion", "a fashion outfit"),
    ("sewing", "sewing, embroidery or a craft project"),
    ("tattoo", "a tattoo design"),
    ("pottery", "ceramics and pottery"),
    ("color palette", "a color palette"),
    # subjects
    ("people", "a photo of people"),
    ("portrait", "a portrait of a person's face"),
    ("selfie", "a selfie"),
    ("group photo", "a group photo of friends"),
    ("baby", "a baby"),
    ("dog", "a dog"),
    ("cat", "a cat"),
    ("bird", "a bird"),
    ("animal", "an animal"),
    ("fish", "a fish"),
    ("flowers", "flowers"),
    ("plants", "plants and greenery"),
    ("food", "a plate of food"),
    ("dessert", "a dessert or baked goods"),
    ("coffee", "coffee or a cafe"),
    ("drinks", "drinks or cocktails"),
    ("car", "a car"),
    ("bike", "a bicycle"),
    ("book", "a book"),
    ("clothes", "clothing"),
    ("shoes", "shoes"),
    ("jewelry", "jewelry"),
    ("furniture", "furniture"),
    ("phone", "a smartphone"),
    ("computer", "a computer or laptop"),
    ("sports", "sports"),
    ("fitness", "exercise and fitness"),
    ("games", "video games"),
    ("anime", "anime"),
    ("celebrity", "a famous celebrity"),
    ("concert", "a concert or live music"),
    ("wedding", "a wedding"),
    ("party", "a party or celebration"),
    ("graduation", "a graduation"),
    ("travel", "travel and vacation"),
    ("campus", "a university campus"),
    ("classroom", "a classroom or lecture"),
    # places & scenes
    ("beach", "a beach by the sea"),
    ("ocean", "the ocean"),
    ("mountains", "mountains"),
    ("forest", "a forest"),
    ("lake", "a lake or river"),
    ("snow", "snow and winter"),
    ("desert", "a desert"),
    ("city", "a city street"),
    ("skyline", "a city skyline"),
    ("park", "a park"),
    ("garden", "a garden"),
    ("restaurant", "a restaurant"),
    ("kitchen", "a kitchen"),
    ("bedroom", "a bedroom"),
    ("library", "a library with bookshelves"),
    ("museum", "a museum or gallery"),
    ("church", "a church or cathedral"),
    ("night", "a scene at night in the dark"),
    ("sunset", "a sunset or sunrise"),
    ("sky", "the sky and clouds"),
    ("rain", "rain"),
    ("indoors", "an indoor scene"),
    ("outdoors", "an outdoor scene"),
    # mood & aesthetic
    ("cozy", "a cozy, warm aesthetic"),
    ("minimalist", "a minimalist aesthetic"),
    ("vintage", "a vintage retro aesthetic"),
    ("dark", "a dark, moody aesthetic"),
    ("bright", "a bright, colorful aesthetic"),
    ("pastel", "soft pastel colors"),
    ("cottagecore", "cottagecore aesthetic"),
    ("cute", "something cute"),
    ("funny", "something funny"),
    ("calm", "a calm, peaceful scene"),
    ("dramatic", "a dramatic scene"),
    ("elegant", "an elegant, luxurious look"),
    ("handmade", "something handmade"),
    ("nature", "nature"),
    # colors
    ("red", "the color red"),
    ("orange", "the color orange"),
    ("yellow", "the color yellow"),
    ("green", "the color green"),
    ("blue", "the color blue"),
    ("purple", "the color purple"),
    ("pink", "the color pink"),
    ("black and white", "a black and white image"),
]


class Tagger:
    def __init__(self, db: Database, embedder: Embedder):
        self.embedder = embedder
        digest = hashlib.md5(json.dumps(VOCAB).encode()).hexdigest()[:12]
        key = f"tagvocab:{embedder.name}:{digest}"
        cached = db.cache_get(key)
        if cached is not None:
            self.matrix = np.frombuffer(cached, dtype=np.float32).reshape(len(VOCAB), embedder.dim)
        else:
            self.matrix = embedder.embed_queries([p for _, p in VOCAB])
            db.cache_set(key, self.matrix.astype(np.float32).tobytes())

    def tags_for(self, vec: np.ndarray, modality: str, k: int = 6) -> list[str]:
        if modality == "image" and not self.embedder.cross_modal:
            return []  # the fake embedder can't compare words with pictures
        sims = self.matrix @ vec
        z = (sims - sims.mean()) / (sims.std() + 1e-6)
        order = np.argsort(-z)
        chosen = []
        for i in order[:k]:
            if z[i] < 2.0:
                break
            if not self.embedder.cross_modal and sims[i] < 0.15:
                break
            chosen.append(VOCAB[i][0])
        return chosen


def describe_image(tags: list[str]) -> str:
    if not tags:
        return "An image. Add a note or edit this description so Babel can find it later."
    return "Looks like: " + ", ".join(tags) + "."
