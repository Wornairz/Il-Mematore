"""Extra phrases in Italian that help the search. They live here because the dataset is only in English."""
from pathlib import Path

FILE = Path(__file__).with_name("phrases_it.txt")


def load_phrases(path=FILE):
    """{slug: phrases, as one text}"""
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            slug, phrases = line.split(": ", 1)
            if slug in out:
                raise ValueError(f"{path.name}: '{slug}' is there twice")
            out[slug] = ". ".join(p.strip() for p in phrases.split(";"))
    return out
