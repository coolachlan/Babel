"""Read the text in pictures (screenshots, notes, posters, memes), locally.

RapidOCR runs small ONNX models on the CPU; the models ship inside the package, so nothing is
downloaded at runtime and nothing leaves the machine.

Not every picture with text is *about* its text. A screenshot of a note is; a holiday photo with a
shop sign in the corner isn't. So besides the text itself, `read_text` decides whether the text is
the main part of the picture: enough words, covering enough of the image. Only then does Babel
put the text into the item's description, title and search text.

If the OCR package isn't installed, everything here quietly returns None and Babel carries on
with pictures-only understanding.
"""

from __future__ import annotations

import logging
import re
import threading
from dataclasses import asdict, dataclass, field

import numpy as np

log = logging.getLogger("babel.ocr")

VERSION = 3             # bump to re-read every image after changing the rules below
MIN_CONFIDENCE = 0.7    # below this, OCR is mostly guessing (it "reads" patterns as characters)
MAIN_MIN_WORDS = 4
MAIN_MIN_COVERAGE = 0.05  # share of the picture covered by text boxes
MAIN_MIN_CHARS = 120      # ...or simply a lot of text
MAX_SIDE = 1600

_engine = None
_engine_lock = threading.Lock()
_unavailable = False


@dataclass
class ImageText:
    lines: list[str] = field(default_factory=list)   # reading order, cleaned
    content: list[str] = field(default_factory=list)  # lines that read like content, not UI chrome
    headline: str | None = None                       # the biggest line of real text
    main: bool = False                                # is the text the main part of the picture?
    coverage: float = 0.0
    words: int = 0
    version: int = VERSION

    @property
    def text(self) -> str:
        return "\n".join(self.lines)

    def snippet(self, limit: int = 220) -> str:
        out = ""
        for line in self.content or self.lines:
            nxt = f"{out} {line}".strip()
            if len(nxt) > limit:
                if not out:
                    out = line[: limit - 1].rstrip() + "…"
                else:
                    out += " …"
                break
            out = nxt
        return out

    def as_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict | None) -> "ImageText | None":
        if not d:
            return None
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})


def _get_engine():
    global _engine, _unavailable
    if _engine is not None or _unavailable:
        return _engine
    with _engine_lock:
        if _engine is None and not _unavailable:
            try:
                from rapidocr_onnxruntime import RapidOCR

                _engine = RapidOCR()
            except Exception as exc:  # not installed, or onnxruntime failed to load
                _unavailable = True
                log.warning("Text-in-images is off (OCR unavailable: %s)", exc)
    return _engine


def available() -> bool:
    return _get_engine() is not None


# --------------------------------------------------------------------------- cleanup

_TIME_OR_STATUS = re.compile(r"^(\d{1,2}[:.]\d{2}(\s?[ap]m)?|\d{1,3}\s?%|lte|5g|4g|wi-?fi)$", re.I)


def _respace(line: str) -> str:
    """The bundled model sometimes drops spaces ("andthereferralform"). Split long runs of
    letters back into words; leave shorter words (and real long words) alone."""
    try:
        import wordninja
    except ImportError:
        return line

    def fix(m: re.Match) -> str:
        run = m.group(0)
        # "ExtensionsZotero" -> two words, but leave short brand names like "PowerPoint" alone.
        parts = re.sub(r"([a-z])([A-Z])", r"\1 \2", run).split() if len(run) >= 14 else [run]
        out = []
        for p in parts:
            if len(p) >= 10:  # wordninja keeps real long words ("accessibility") in one piece
                pieces = wordninja.split(p)
                if len(pieces) > 1 and all(len(x) > 1 or x.lower() in ("a", "i") for x in pieces):
                    out.append(" ".join(pieces))
                    continue
            out.append(p)
        return " ".join(out)

    return re.sub(r"[A-Za-z]{10,}", fix, line)


def _is_noise(text: str) -> bool:
    t = text.strip()
    if len(t) < 2 or sum(c.isalnum() for c in t) < 2:
        return True
    if _TIME_OR_STATUS.match(t):
        return True
    if len(set(t.replace(" ", ""))) <= 2 and len(t) > 3:  # "米米米米", "-----"
        return True
    return False


_CJK = "\u2e80-\u9fff\uf900-\ufaff"  # CJK characters
_STRAY = re.compile(rf"(^|\s)[{_CJK}](?=\s|$)")


def _drop_stray_glyphs(text: str) -> str:
    """The bundled model also reads Chinese, so an icon next to a label sometimes comes back as
    a lone character ("目 Tab 1"). Drop single CJK characters standing alone in Latin text."""
    if sum(c.isascii() and c.isalpha() for c in text) < 3:
        return text
    return re.sub(r"\s{2,}", " ", _STRAY.sub(" ", text)).strip()


def _word_count(text: str) -> int:
    return len(re.findall(r"[^\W\d_]{2,}", text))


# --------------------------------------------------------------------------- main entry

def read_text(image) -> ImageText | None:
    """OCR a PIL image. Returns None when OCR isn't available, else an ImageText (possibly empty)."""
    engine = _get_engine()
    if engine is None:
        return None
    im = image.convert("RGB")
    if max(im.size) > MAX_SIDE:
        s = MAX_SIDE / max(im.size)
        im = im.resize((round(im.width * s), round(im.height * s)))
    try:
        result, _ = engine(np.asarray(im)[:, :, ::-1])  # RapidOCR expects BGR like OpenCV
    except Exception:
        log.exception("OCR failed")
        return ImageText()
    return analyse(result or [], *im.size)


def analyse(result: list, w: int, h: int) -> ImageText:
    """Turn raw OCR lines [(box, text, confidence), ...] into an ImageText with the judgement
    of whether text is the main part of the picture."""
    boxes = []
    for box, text, score in result:
        if float(score) < MIN_CONFIDENCE or _is_noise(text):
            continue
        xs, ys = [p[0] for p in box], [p[1] for p in box]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        tall = h > 1.3 * w  # phone screenshot: drop the status bar
        if tall and y1 < 0.06 * h and len(text) <= 12:
            continue
        text = _drop_stray_glyphs(text.strip())
        if _is_noise(text):
            continue
        boxes.append({"text": _respace(text), "x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0})
    if not boxes:
        return ImageText()

    # Reading order: top to bottom, left to right within a row.
    row_h = max(float(np.median([b["h"] for b in boxes])) * 0.6, 1.0)
    boxes.sort(key=lambda b: (round((b["y"] + b["h"] / 2) / row_h), b["x"]))
    lines = [b["text"] for b in boxes]

    coverage = sum(b["w"] * b["h"] for b in boxes) / float(w * h)
    words = sum(_word_count(t) for t in lines)
    chars = sum(len(t) for t in lines)
    main = words >= MAIN_MIN_WORDS and (coverage >= MAIN_MIN_COVERAGE or chars >= MAIN_MIN_CHARS)

    # Content vs chrome. Menus and toolbars are rows of several short items ("File  Edit  View");
    # lone one-word labels ("Share", "Notes", "Arial") are buttons and headers. Everything else
    # (sentences, but also short note lines like "Thursday 3:30 pm") is content.
    rows: dict[int, list[dict]] = {}
    for b in boxes:
        rows.setdefault(round((b["y"] + b["h"] / 2) / row_h), []).append(b)
    chrome = set()
    for row in rows.values():
        short = [b for b in row if _word_count(b["text"]) <= 3 and len(b["text"]) <= 20]
        if len(row) >= 2 and len(short) == len(row):
            chrome.update(id(b) for b in row)
    for b in boxes:  # "Share", "Tab 1", "100%"
        if _word_count(b["text"]) <= 1 and len(b["text"]) <= 12:
            chrome.add(id(b))
    content = [b["text"] for b in boxes if id(b) not in chrome]
    # Headline: titles are set bigger and come first. OCR box heights wobble by a few pixels
    # (descenders, accents), so "biggest" means within 15% of the tallest phrase; of those, the
    # first one in reading order wins. Prefer content lines, so a toolbar never becomes the title.
    def phrase(b: dict) -> bool:
        return _word_count(b["text"]) >= 2 or sum(c.isalpha() for c in b["text"]) >= 8
    candidates = [b for b in boxes if phrase(b) and id(b) not in chrome] or [b for b in boxes if phrase(b)]
    headline = None
    if candidates:
        tallest = max(b["h"] for b in candidates)
        headline = next(b for b in candidates if b["h"] >= 0.85 * tallest)["text"][:80]
    return ImageText(lines=lines, content=content, headline=headline, main=main,
                     coverage=round(coverage, 4), words=words)
