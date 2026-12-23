"""Search from the terminal, without the agent: python -m mematore.rag "il meme del cane che dice wow" """
import argparse

from ..catalog import load_templates
from .index import DEFAULT_MODEL, MODELS, Index

ap = argparse.ArgumentParser(prog="python -m mematore.rag")
ap.add_argument("query")
ap.add_argument("--model", default=DEFAULT_MODEL, choices=MODELS)
ap.add_argument("-n", type=int, default=5)
a = ap.parse_args()
for t, score in Index(load_templates(), a.model).search(a.query, a.n):
    print(f"{score:.3f}  {t.slug:40} {t.usage}")
