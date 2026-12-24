import io

import pytest
from PIL import Image

from mematore.render import RenderError, _fit, blank, capacities, render


def picture(result):
    return Image.open(io.BytesIO(result)).convert("RGB")


def test_small_images_are_enlarged_and_text_is_drawn_where_it_belongs(templates):
    cat, _ = templates
    im, empty = picture(render(cat, "ttbt", ["ciao", ""])), picture(blank(cat))
    assert im.size == empty.size == (800, 533)
    half = (0, 266, 800, 533)
    assert im.crop((0, 0, 800, 266)).tobytes() != empty.crop((0, 0, 800, 266)).tobytes()
    assert im.crop(half).tobytes() == empty.crop(half).tobytes()


def test_black_text_on_a_white_area(templates):
    colors = {c for _, c in picture(render(templates[1], "boxes", ["ciao", ""])).convert("L").getcolors()}
    assert min(colors) < 20


def test_a_text_up_to_the_declared_capacity_fits_and_a_longer_one_explains(templates):
    dog = templates[1]
    room = capacities(dog, "boxes")
    assert room[0] > room[1]
    render(dog, "boxes", [("parola " * 200)[:room[0] - 10], ""])
    with pytest.raises(RenderError, match=r"text 2 \(the tag\) does not fit.*about \d+ fit"):
        render(dog, "boxes", ["ok", "questo testo non ci sta proprio"])


@pytest.mark.parametrize("layout, texts, message", [
    ("ttbt", ["a", "b"], "no 'ttbt' layout, only: boxes"),
    ("boxes", ["a"], "takes 2 texts, got 1. In order: the sign; the tag"),
    ("boxes", ["", " "], "empty"),
    ("boxes", ["ciao 😂", ""], "cannot draw: 😂"),
])
def test_errors_say_how_to_fix_the_call(templates, layout, texts, message):
    with pytest.raises(RenderError, match=message):
        render(templates[1], layout, texts)


def test_a_caption_prefers_fewer_lines_and_never_leaves_a_word_alone(templates):
    top = templates[0].slots("ttbt")[0]
    _, lines = _fit("QUANDO SCOPRI CHE LA RIUNIONE POTEVA ESSERE UNA EMAIL", top, (800, 533))
    assert len(lines) == 2
    assert min(map(len, lines)) > 0.7 * max(map(len, lines))
    assert _fit("UNO\nDUE TRE QUATTRO", top, (800, 533))[1] == ["UNO", "DUE TRE QUATTRO"]
