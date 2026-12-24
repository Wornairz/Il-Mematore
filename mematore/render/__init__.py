"""Write the texts on a template. Plain code: no AI, no search."""
import io
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageStat

FONT = str(Path(__file__).with_name("fonts") / "Anton-Regular.ttf")
MIN_SIDE, MAX_SIDE = 800, 1600   # the longer side of the result
MIN_FONT, MAX_FONT = 0.022, 0.11  # font size, as a fraction of the longer / shorter side


class RenderError(ValueError):
    """The texts cannot be drawn as asked. The message says how to fix them."""


@lru_cache(maxsize=256)
def _font(size):
    return ImageFont.truetype(FONT, size)


def _size(template):
    with Image.open(template.image) as im:
        w, h = im.size
    longer = max(w, h)
    k = min(max(longer, MIN_SIDE), MAX_SIDE) / longer
    return round(w * k), round(h * k)


def _wrap(text, font, width):
    """Lines that fit the width, or None if a single word is too wide."""
    lines = []
    for paragraph in text.split("\n"):
        line = ""
        for word in paragraph.split():
            if font.getlength(word) > width:
                return None
            longer = f"{line} {word}".strip()
            if font.getlength(longer) <= width:
                line = longer
            else:
                lines.append(line)
                line = word
        lines.append(line)
    return lines


def _line_height(size):
    return round(size * 1.18)


def _stroke(size):
    return max(1, round(size / 14))


def _font_range(size):
    W, H = size
    lo = max(10, round(max(W, H) * MIN_FONT))
    return lo, max(lo, round(min(W, H) * MAX_FONT))


def _lines_at(text, slot, size, px):
    """The lines of the text at that font size, or None if they don't fit in the slot."""
    pad = 2 * _stroke(px)
    lines = _wrap(text, _font(px), slot.w * size[0] - pad)
    return lines if lines and len(lines) * _line_height(px) <= slot.h * size[1] - pad else None


def _fit(text, slot, size):
    """The font size and the lines to use in the slot, or None if not even the smallest font fits."""
    lo, hi = _font_range(size)
    best = next(((px, lines) for px in range(hi, lo - 1, -1) if (lines := _lines_at(text, slot, size, px))), None)
    if best and slot.valign != "middle" and len(best[1]) > 1:
        # Captions sit where faces often are: a slightly smaller font that saves a line covers less.
        for px in range(best[0] - 1, max(lo, round(best[0] * 0.7)) - 1, -1):
            lines = _lines_at(text, slot, size, px)
            if lines and len(lines) < len(best[1]):
                best = px, lines
                break
    return best and (best[0], _balance(text, best[1], _font(best[0])))


def _balance(text, lines, font):
    """Break the text in the same number of lines, but of similar width: no single word left at the end."""
    if len(lines) < 2 or "\n" in text:
        return lines
    lo, hi = max(font.getlength(w) for w in text.split()), max(font.getlength(x) for x in lines)
    while hi - lo > 2:
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if len(_wrap(text, font, mid)) <= len(lines) else (mid, hi)
    return _wrap(text, font, hi)


def capacity(slot, size):
    """Roughly how many characters fit in the slot, at the smallest font."""
    words = ("PAROLA COME TANTE ALTRE " * 40).split()
    smallest = _font_range(size)[0]
    lo, hi = 0, len(words)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        lo, hi = (mid, hi) if _lines_at(" ".join(words[:mid]), slot, size, smallest) else (lo, mid - 1)
    return len(" ".join(words[:lo]))


def capacities(template, layout):
    size = _size(template)
    return [capacity(s, size) for s in template.slots(layout)]


@lru_cache(maxsize=1024)
def _drawable(ch):
    f = _font(40)
    return ch.isspace() or bytes(f.getmask(ch)) != bytes(f.getmask("\uffff"))


def _colors(base, box):
    """Black on a flat light area, otherwise white with a black outline."""
    grey = ImageStat.Stat(base.convert("L").crop(box))
    return ("black", None) if grey.mean[0] > 200 and grey.stddev[0] < 30 else ("white", "black")


def _overlay(base, slots, texts):
    W, H = base.size
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    problems = []
    for n, (slot, text) in enumerate(zip(slots, texts), 1):
        text = text.strip().upper()
        if not text:
            continue
        bad = sorted({c for c in text if not _drawable(c)})
        if bad:
            problems.append(f"text {n} has characters the font cannot draw: {' '.join(bad)}")
            continue
        fit = _fit(text, slot, base.size)
        if not fit:
            problems.append(f"text {n} ({slot.role}) does not fit: it has {len(text)} characters, "
                            f"about {capacity(slot, base.size)} fit, and very long words may not")
            continue
        px, lines = fit
        x, y, w, h = slot.x * W, slot.y * H, slot.w * W, slot.h * H
        fill, outline = _colors(base, (int(x), int(y), max(int(x) + 1, int(x + w)), max(int(y) + 1, int(y + h))))
        lh = _line_height(px)
        free = h - lh * len(lines)
        cy = y + {"top": 0, "middle": free / 2, "bottom": free}[slot.valign] + lh / 2
        for line in lines:
            draw.text((x + w / 2, cy), line, font=_font(px), fill=fill, anchor="mm",
                      stroke_width=_stroke(px) if outline else 0, stroke_fill=outline)
            cy += lh
    if problems:
        raise RenderError("; ".join(problems))
    return layer


def render(template, layout, texts):
    """Returns the meme as JPEG bytes. `texts` follows template.slots(layout); "" leaves a slot empty."""
    try:
        slots = template.slots(layout)
    except ValueError as e:
        raise RenderError(str(e)) from e
    if len(texts) != len(slots):
        raise RenderError(f"{layout} takes {len(slots)} texts, got {len(texts)}. In order: "
                          + "; ".join(s.role for s in slots))
    if not any(t.strip() for t in texts):
        raise RenderError("all the texts are empty")
    return _draw(template, slots, texts)


def blank(template):
    """The template with no texts, in the same size and format as a finished meme."""
    return _draw(template, [], [])


def _draw(template, slots, texts):
    """JPEG and, for GIFs, only the first frame: some MCP clients refuse results over 1 MB."""
    size = _size(template)
    with Image.open(template.image) as im:
        base = Image.alpha_composite(Image.new("RGBA", size, "white"), im.convert("RGBA").resize(size, Image.LANCZOS))
    out = io.BytesIO()
    Image.alpha_composite(base, _overlay(base, slots, texts)).convert("RGB").save(out, "JPEG", quality=88)
    return out.getvalue()
