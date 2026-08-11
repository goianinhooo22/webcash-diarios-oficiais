from app.services.classification_service import ClassificationService


def test_exoneration_is_not_dismissal() -> None:
    service = ClassificationService()
    assert service.classify("Fica exonerado João Silva do cargo em comissão") == "EXONERATION"


def test_dismissal_is_distinct() -> None:
    service = ClassificationService()
    assert service.classify("Aplicar pena de demissão ao servidor") == "DISMISSAL"


def test_retirement_revoked_effect() -> None:
    service = ClassificationService()
    assert service.classify_with_effect("Fica revogada a aposentadoria concedida anteriormente") == (
        "RETIREMENT",
        "REVOKED",
    )


def test_isolated_state_word_does_not_create_municipal_to_state_event() -> None:
    service = ClassificationService()
    assert service.classify("Nomeação para cargo no Estado do Tocantins") == "UNKNOWN"


def test_intergovernmental_movement_requires_context() -> None:
    service = ClassificationService()
    assert service.classify("Servidor municipal cedido ao Estado do Tocantins") == "CESSION"
