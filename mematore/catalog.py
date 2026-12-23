"""Load the meme templates from a local checkout of the meme-dataset repo."""
import json
import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_DIR = Path(__file__).resolve().parent.parent.parent / "meme-dataset"

# Where the classic top/bottom captions go: (x, y, w, h) as fractions of the image.
TTBT_AREAS = {"top": (0.02, 0.02, 0.96, 0.28), "bottom": (0.02, 0.70, 0.96, 0.28)}


@dataclass(frozen=True)
class Slot:
    """A place of the image where one text goes."""
    role: str
    x: float
    y: float
    w: float
    h: float
    valign: str = "middle"


@dataclass
class Template:
    slug: str
    name: str
    aliases: list
    description: str
    usage: str
    image: Path
    layout: dict

    def text(self) -> str:
        """The text that gets embedded: everything that says what the meme is and when to use it."""
        parts = [self.name]
        if self.aliases:
            parts.append("Also known as: " + ", ".join(self.aliases) + ".")
        parts += [self.description, self.usage]
        return " ".join(parts)

    def slots(self, layout: str) -> list:
        """The texts a layout ("ttbt" or "boxes") takes, in the order they must be given."""
        if layout not in self.layout:
            raise ValueError(f"{self.slug} has no '{layout}' layout, only: {', '.join(self.layout)}")
        if layout == "ttbt":
            return [Slot(f"{pos}: {self.layout['ttbt'][pos]}", *TTBT_AREAS[pos], valign=pos)
                    for pos in ("top", "bottom") if pos in self.layout["ttbt"]]
        return [Slot(b["role"], b["x"], b["y"], b["w"], b["h"]) for b in self.layout["boxes"]]

    def roles(self) -> dict:
        return {name: [s.role for s in self.slots(name)] for name in self.layout}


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
            description=d["description"],
            usage=d["usage"],
            image=root / d["image"]["file"],
            layout=d["layout"],
        ))
    if not out:
        raise FileNotFoundError(f"No templates in {root}: clone meme-dataset there or set MEME_DATASET_DIR")
    return out
