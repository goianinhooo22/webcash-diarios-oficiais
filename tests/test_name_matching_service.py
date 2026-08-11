from app.services.name_matching_service import NameMatchingService


def test_exact_match() -> None:
    service = NameMatchingService()
    assert service.match("João Silva", "João Silva") == ("EXACT", 1.0)


def test_normalized_match() -> None:
    service = NameMatchingService()
    match_type, similarity = service.match("João Antônio da Silva", "JOAO ANTONIO DA SILVA")
    assert match_type == "NORMALIZED"
    assert similarity == 1.0


def test_no_match_uses_real_similarity() -> None:
    service = NameMatchingService()
    match_type, similarity = service.match("João Antônio da Silva", "Maria Pereira Costa")
    assert match_type == "NO_MATCH"
    assert 0.0 <= similarity < service.fuzzy_threshold
