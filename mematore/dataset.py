"""Load the meme templates from a local checkout of the meme-dataset repo."""
import json
import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_DIR = Path(__file__).resolve().parent.parent.parent / "meme-dataset"


@dataclass
class Template:
    slug: str
    name: str
    aliases: list
    description: str
    usage: str
    image: str
    layout: dict

    def text(self) -> str:
        """The text that gets embedded: everything that says what the meme is and when to use it."""
        parts = [self.name]
        if self.aliases:
            parts.append("Also known as: " + ", ".join(self.aliases) + ".")
        parts += [self.description, self.usage]
        return " ".join(parts)


def dataset_dir() -> Path:
    return Path(os.environ.get("MEME_DATASET_DIR", DEFAULT_DIR))


def load_templates(root=None):
    root = Path(root) if root else dataset_dir()
    out = []
    for f in sorted((root / "templates").glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        out.append(Template(
            slug=f.stem,
            name=d["name"],
            aliases=d.get("aliases", []),
            description=d.get("description", ""),
            usage=d.get("usage", ""),
            image=d["image"]["file"],
            layout=d.get("layout", {}),
        ))
    return out
