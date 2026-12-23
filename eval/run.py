"""Measure how often the right template shows up in the top results.

    python -m eval.run --models minilm e5-large --modes vector hybrid
"""
import argparse
from pathlib import Path

import yaml

from mematore.dataset import load_templates
from mematore.search import Index

QUERIES = Path(__file__).with_name("queries.yml")


def evaluate(index, queries, mode, verbose=False):
    rows = [q for q in queries if q["expect"]]
    hits = {1: 0, 3: 0, 5: 0, 10: 0}
    rr = 0.0
    by_kind = {}
    for q in rows:
        res = [t.slug for t, _ in index.search(q["q"], k=10, mode=mode)]
        rank = next((i + 1 for i, s in enumerate(res) if s in q["expect"]), None)
        for k in hits:
            if rank and rank <= k:
                hits[k] += 1
        rr += 1 / rank if rank else 0
        bk = by_kind.setdefault(q["kind"], [0, 0])
        bk[1] += 1
        bk[0] += bool(rank and rank <= 3)
        if verbose and not (rank and rank <= 3):
            print(f"   miss (rank {rank}): {q['q']}\n      got {res[:5]}  want {q['expect']}")
    n = len(rows)
    return {f"hit@{k}": v / n for k, v in hits.items()} | {"mrr": rr / n}, {k: f"{a}/{b}" for k, (a, b) in by_kind.items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", default=["minilm"])
    ap.add_argument("--modes", nargs="+", default=["vector", "hybrid"])
    ap.add_argument("-v", action="store_true")
    a = ap.parse_args()
    queries = yaml.safe_load(QUERIES.read_text(encoding="utf-8"))
    templates = load_templates()
    print(f"{len(templates)} templates, {sum(1 for q in queries if q['expect'])} scored queries")
    for m in a.models:
        idx = Index(templates, model=m)
        for mode in a.modes:
            r, kinds = evaluate(idx, queries, mode, a.v)
            print(f"{m:10} {mode:7} " + "  ".join(f"{k} {v:.2f}" for k, v in r.items()) + f"   top3 by kind: {kinds}")


if __name__ == "__main__":
    main()
