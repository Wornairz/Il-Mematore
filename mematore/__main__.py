"""python -m mematore "il meme del cane che dice wow" [--model e5-large] [-n 5]"""
import argparse

from .dataset import load_templates
from .search import Index


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("query")
    ap.add_argument("--model", default="e5-large")
    ap.add_argument("-n", type=int, default=5)
    a = ap.parse_args()
    for t, s in Index(load_templates(), model=a.model).search(a.query, k=a.n):
        print(f"{s:.3f}  {t.slug:40} {t.usage}")


main()
