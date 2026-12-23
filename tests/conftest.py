import json

import numpy as np
import pytest
from PIL import Image

from mematore.catalog import load_templates


class WordEmbedder:
    """Stands in for the real model: texts are close when they share words."""

    def _vector(self, text):
        v = np.zeros(512, dtype=np.float32)
        for w in text.lower().replace(".", " ").replace(",", " ").split():
            v[sum(map(ord, w)) % 512] += 1
        return v / (np.linalg.norm(v) or 1)

    def passages(self, texts):
        return np.array([self._vector(t) for t in texts])

    def query(self, text):
        return self._vector(text)


@pytest.fixture
def dataset(tmp_path):
    (tmp_path / "templates").mkdir()
    (tmp_path / "images").mkdir()

    def add(slug, usage, layout, color="navy", size=(600, 400)):
        Image.new("RGB", size, color).save(tmp_path / "images" / f"{slug}.png")
        (tmp_path / "templates" / f"{slug}.json").write_text(json.dumps({
            "name": slug.title(), "description": f"a {slug}", "usage": usage,
            "image": {"file": f"images/{slug}.png", "width": size[0], "height": size[1]}, "layout": layout}))

    add("cat", "when you cry", {"ttbt": {"top": "the setup", "bottom": "the punchline"}})
    add("dog", "when everything burns", {"boxes": [
        {"role": "the sign", "x": 0.1, "y": 0.1, "w": 0.4, "h": 0.3},
        {"role": "the tag", "x": 0.6, "y": 0.6, "w": 0.1, "h": 0.06}]}, color="white")
    return tmp_path


@pytest.fixture
def templates(dataset):
    return load_templates(dataset)
