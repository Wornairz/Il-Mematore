"""Vector index over the templates, kept in memory: a few thousand rows need no database."""
import hashlib
import os
from pathlib import Path

import numpy as np

from .phrases import load_phrases

CACHE_DIR = Path(__file__).resolve().parents[2] / ".cache"

# name -> (fastembed model, query prefix, passage prefix). All multilingual: requests are in Italian,
# the dataset is in English.
MODELS = {
    "minilm": ("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2", "", ""),
    "mpnet": ("sentence-transformers/paraphrase-multilingual-mpnet-base-v2", "", ""),
    "e5-large": ("intfloat/multilingual-e5-large", "query: ", "passage: "),
    "potion": ("minishlab/potion-multilingual-128M", "", ""),
}
DEFAULT_MODEL = "e5-large"


class Embedder:
    def __init__(self, name):
        from fastembed import TextEmbedding
        model, self.query_prefix, self.passage_prefix = MODELS[name]
        self.model = TextEmbedding(
            model_name=model,
            # fastembed would use the temporary folder, which macOS empties: 2 GB to download again.
            cache_dir=os.environ.get("FASTEMBED_CACHE_PATH", str(CACHE_DIR / "models")),
        )

    def _encode(self, texts):
        v = np.array(list(self.model.embed(texts)), dtype=np.float32)
        return v / np.linalg.norm(v, axis=1, keepdims=True)

    def passages(self, texts):
        return self._encode([self.passage_prefix + t for t in texts])

    def query(self, text):
        return self._encode([self.query_prefix + text])[0]


class Index:
    """One vector per template: its text in the dataset plus its Italian phrases, with the same weight.
    A template without phrases is still found, only by its text."""

    def __init__(self, templates, model=DEFAULT_MODEL, embedder=None, phrases=None):
        self.templates = templates
        self.embedder = embedder or Embedder(model)
        phrases = load_phrases() if phrases is None else phrases
        texts = [t.text() for t in templates]
        extra = [phrases.get(t.slug, t.text()) for t in templates]
        if embedder:
            self.vectors = self._vectors(texts, extra)
            return
        # The cache is keyed by the texts, so it is rebuilt by itself when they change.
        key = hashlib.sha1("\n".join([model, *texts, *extra]).encode()).hexdigest()[:16]
        cached = CACHE_DIR / f"{model}-{key}.npy"
        if cached.exists():
            self.vectors = np.load(cached)
        else:
            self.vectors = self._vectors(texts, extra)
            CACHE_DIR.mkdir(exist_ok=True)
            np.save(cached, self.vectors)

    def _vectors(self, texts, extra):
        return (self.embedder.passages(texts) + self.embedder.passages(extra)) / 2

    def search(self, query, k=10):
        """The k closest templates, as [(Template, similarity)], best first."""
        scores = self.vectors @ self.embedder.query(query)
        return [(self.templates[i], float(scores[i])) for i in np.argsort(-scores)[:k]]
