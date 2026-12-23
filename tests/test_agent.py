from mematore.agent import rerank
from mematore.dataset import Template


def T(slug):
    return Template(slug, slug, [], "d", "u", f"images/{slug}.png", {})


C = [(T("a"), .9), (T("b"), .8), (T("c"), .7)]


def test_picks_in_order():
    r = rerank("q", C, lambda s, u: 'ok {"picks": [{"id": 3, "why": "x"}, {"id": 1, "why": "y"}]}')
    assert [t.slug for t, _ in r] == ["c", "a"]


def test_ignores_bad_ids_duplicates_and_garbage():
    r = rerank("q", C, lambda s, u: '{"picks": [{"id": 9}, {"id": 2}, {"id": 2}, {"why": "z"}]}')
    assert [t.slug for t, _ in r] == ["b"]
    assert rerank("q", C, lambda s, u: "no json") == []
    assert rerank("q", C, lambda s, u: '{"picks": []}') == []
