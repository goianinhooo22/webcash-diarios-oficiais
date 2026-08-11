from app.services.found_name_extractor import extract_found_name


def test_extracts_full_uppercase_name_from_partial_search() -> None:
    text = "Art. 1º É nomeado JOELSON SOARES DA SILVA no cargo em comissão"
    assert extract_found_name(text, "Joelson Soares") == "JOELSON SOARES DA SILVA"


def test_keeps_searched_name_when_no_safe_uppercase_candidate_exists() -> None:
    text = "Art. 1º É exonerado Joelson Soares do cargo em comissão"
    assert extract_found_name(text, "Joelson Soares") == "Joelson Soares"


def test_keeps_full_searched_name_when_it_already_matches() -> None:
    text = "Art. 1º É exonerada, a pedido, ANICE DE SOUZA MOURA"
    assert extract_found_name(text, "ANICE DE SOUZA MOURA") == "ANICE DE SOUZA MOURA"
