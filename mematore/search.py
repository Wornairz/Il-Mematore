"""Find candidate templates for a request, by meaning (embeddings), by words (BM25) or both."""
import hashlib
import re
from pathlib import Path

import numpy as np

CACHE_DIR = Path(__file__).resolve().parent.parent / ".cache"

# name -> (fastembed model, query prefix, passage prefix)
MODELS = {
    "minilm": ("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2", "", ""),
    "mpnet": ("sentence-transformers/paraphrase-multilingual-mpnet-base-v2", "", ""),
    "e5-large": ("intfloat/multilingual-e5-large", "query: ", "passage: "),
    "potion": ("minishlab/potion-multilingual-128M", "", ""),
}


class Embedder:
    def __init__(self, name):
        from fastembed import TextEmbedding
        self.name = name
        model, self.qp, self.pp = MODELS[name]
        self.model = TextEmbedding(model_name=model)

    def _enc(self, texts):
        v = np.array(list(self.model.embed(texts)), dtype=np.float32)
        return v / np.linalg.norm(v, axis=1, keepdims=True)

    def passages(self, texts):
        return self._enc([self.pp + t for t in texts])

    def queries(self, texts):
        return self._enc([self.qp + t for t in texts])


def _tok(s):
    return re.findall(r"[a-z0-9]+", s.lower())


class Index:
    """Vector index over the templates, kept in memory (a few thousand rows is nothing)."""

    def __init__(self, templates, model="minilm", use_cache=True):
        self.templates = templates
        self.embedder = Embedder(model)
        texts = [t.text() for t in templates]
        key = hashlib.sha1((model + "\n" + "\n".join(texts)).encode()).hexdigest()[:16]
        f = CACHE_DIR / f"{model}-{key}.npy"
        if use_cache and f.exists():
            self.vecs = np.load(f)
        else:
            self.vecs = self.embedder.passages(texts)
            if use_cache:
                CACHE_DIR.mkdir(exist_ok=True)
                np.save(f, self.vecs)
        from rank_bm25 import BM25Okapi
        self.bm25 = BM25Okapi([_tok(t) for t in texts])

    def scores(self, query):
        return self.vecs @ self.embedder.queries([query])[0]

    def search(self, query, k=5, mode="vector"):
        """mode: vector | bm25 | hybrid (reciprocal rank fusion)."""
        n = len(self.templates)
        if mode == "vector":
            order = np.argsort(-self.scores(query))
            score = self.scores(query)
        elif mode == "bm25":
            score = np.array(self.bm25.get_scores(_tok(query)))
            order = np.argsort(-score)
        else:
            sv, sb = self.scores(query), np.array(self.bm25.get_scores(_tok(query)))
            rv = np.empty(n); rv[np.argsort(-sv)] = np.arange(n)
            rb = np.empty(n); rb[np.argsort(-sb)] = np.arange(n)
            score = 1 / (60 + rv) + 1 / (60 + rb)
            order = np.argsort(-score)
        return [(self.templates[i], float(score[i])) for i in order[:k]]
