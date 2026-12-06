"""Retrieval quality check: does Babel find the right item for vague descriptions?

Builds a throwaway library from the sample data (your own library is never touched),
runs every query in seed_data.EVAL_QUERIES and reports where the expected item ranked.

    python scripts/eval.py                 # fake vs EmbeddingGemma 2, side by side
    python scripts/eval.py --only fake     # quick run without the model
    python scripts/eval.py --markdown eval_results.md
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("HF_HOME", str(ROOT.parent / "data" / "hf-cache"))

from babel import seed_data as S  # noqa: E402
from babel.config import Settings  # noqa: E402
from babel.db import Database  # noqa: E402
from babel.embedder import FakeEmbedder, GemmaEmbedder  # noqa: E402
from babel.library import Library  # noqa: E402
from babel.search import SearchEngine  # noqa: E402
from babel.seed import seed_library  # noqa: E402


def run(embedder_name: str) -> dict:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        s = Settings(data_dir=Path(tmp), embedder=embedder_name)
        s.ensure_dirs()
        t = time.time()
        emb = FakeEmbedder() if embedder_name == "fake" else GemmaEmbedder(s.model_id, s.embed_dim)
        load_s = time.time() - t
        lib = Library(s, Database(s.db_path), emb)
        t = time.time()
        keys = seed_library(lib)
        ingest_s = time.time() - t
        eng = SearchEngine(lib)
        rows, q_times = [], []
        for query, expected, note in S.EVAL_QUERIES:
            t = time.time()
            res = eng.search(query, limit=50)
            q_times.append(time.time() - t)
            ranked = [r["item"]["id"] for r in res["results"]]
            rank = ranked.index(keys[expected]) + 1 if keys[expected] in ranked else None
            top = res["results"][0]["item"]["title"] if res["results"] else "-"
            rows.append(dict(query=query, expected=expected, note=note, rank=rank, top=top,
                             confidence=res["confidence"]))
        lib.db.connect().close()
    n = len(rows)
    ranks = [r["rank"] for r in rows]
    return dict(
        name=emb.name, rows=rows, load_s=load_s, ingest_s=ingest_s,
        query_ms=1000 * sum(q_times) / len(q_times),
        r1=sum(1 for k in ranks if k == 1) / n,
        r5=sum(1 for k in ranks if k and k <= 5) / n,
        mrr=sum(1 / k for k in ranks if k) / n,
        image_r1=_subset(rows, True), text_r1=_subset(rows, False), n_items=len(keys))


def _subset(rows, image: bool) -> float:
    sub = [r for r in rows if r["note"].startswith("image only") == image]
    return sum(1 for r in sub if r["rank"] == 1) / max(len(sub), 1)


def report(results: list[dict]) -> str:
    out = ["# Babel retrieval eval", "",
           f"{len(S.EVAL_QUERIES)} vague queries against a {results[0]['n_items']}-item sample library.", "",
           "| Embedder | Top-1 | Top-5 | MRR | Text top-1 | Image-only top-1 | Avg query | Ingest |",
           "|---|---|---|---|---|---|---|---|"]
    for r in results:
        out.append(f"| {r['name']} | {r['r1']:.0%} | {r['r5']:.0%} | {r['mrr']:.2f} | {r['text_r1']:.0%} | "
                   f"{r['image_r1']:.0%} | {r['query_ms']:.0f} ms | {r['ingest_s']:.1f} s |")
    out += ["", "Rank of the expected item per query (— = not found in top 50):", "",
            "| Query | Kind | " + " | ".join(r["name"] for r in results) + " |",
            "|---|---|" + "---|" * len(results)]
    for i, (q, _, note) in enumerate(S.EVAL_QUERIES):
        cells = [str(r["rows"][i]["rank"] or "—") for r in results]
        out.append(f"| {q} | {note} | " + " | ".join(cells) + " |")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["fake", "gemma"])
    ap.add_argument("--markdown", help="also write the report to this file")
    args = ap.parse_args()
    names = [args.only] if args.only else ["fake", "gemma"]
    results = [run(n) for n in names]
    text = report(results)
    print(text)
    if args.markdown:
        Path(args.markdown).write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
