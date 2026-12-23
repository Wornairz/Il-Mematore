"""How often the right template is among the first results. Only the RAG, no agent.

    python -m eval.rag.run --models minilm e5-large -v
"""
import argparse
from collections import defaultdict
from pathlib import Path

import yaml

from mematore.catalog import load_templates
from mematore.rag import MODELS, Index
from mematore.rag.phrases import load_phrases

ap = argparse.ArgumentParser(prog="python -m eval.rag.run")
ap.add_argument("--models", nargs="+", default=["e5-large"], choices=MODELS)
ap.add_argument("-v", action="store_true", help="show the misses")
args = ap.parse_args()

templates = load_templates()
missing = {t.slug for t in templates} - set(load_phrases())
print(f"{len(templates)} templates", f"({len(missing)} without Italian phrases: {', '.join(sorted(missing))})" if missing else "")
for model in args.models:
    index = Index(templates, model)
    for name in ("queries", "queries_random"):
        queries = yaml.safe_load(Path(__file__).with_name(f"{name}.yml").read_text(encoding="utf-8"))
        ranks, by_kind = [], defaultdict(list)
        for q in queries:
            if not q["expect"]:
                continue
            found = [t.slug for t, _ in index.search(q["q"], 10)]
            rank = next((i for i, slug in enumerate(found, 1) if slug in q["expect"]), 99)
            ranks.append(rank)
            by_kind[q["kind"]].append(rank)
            if args.v and rank > 3:
                print(f"  miss: {q['q']}\n    got {found[:5]}, wanted {q['expect']}")
        print(f"{model:9}{name:15}", "  ".join(f"top{k} {sum(r <= k for r in ranks)}/{len(ranks)}" for k in (1, 3, 5, 10)),
              "  | top3:", ", ".join(f"{k} {sum(r <= 3 for r in v)}/{len(v)}" for k, v in by_kind.items()))
