from app.utils.names import normalize_name
from app.utils.text_normalization import normalize_text


def test_normalize_name_removes_accents_and_punctuation() -> None:
    assert normalize_name("João Antônio da Silva") == "JOAO ANTONIO DA SILVA"


def test_normalize_text_collapses_whitespace() -> None:
    assert normalize_text("  aposentadoria   concedida  ") == "APOSENTADORIA CONCEDIDA"
