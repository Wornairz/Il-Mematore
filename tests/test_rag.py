from conftest import WordEmbedder
from mematore.rag import Index
from mematore.rag.phrases import load_phrases


def found(templates, query, phrases):
    return Index(templates, embedder=WordEmbedder(), phrases=phrases).search(query, 1)[0][0].slug


def test_a_template_is_found_by_its_text_and_by_its_phrases(templates):
    phrases = {"cat": "il gatto che piange"}
    assert found(templates, "il gatto che piange", phrases) == "cat"
    assert found(templates, "when everything burns", phrases) == "dog"


def test_the_phrases_file_is_well_formed():
    phrases = load_phrases()
    assert len(phrases) > 400 and all(len(p) > 5 for p in phrases.values())
