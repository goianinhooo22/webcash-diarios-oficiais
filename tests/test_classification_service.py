from app.services.classification_service import ClassificationService


def test_exoneration_is_not_dismissal() -> None:
    service = ClassificationService()
    assert service.classify("Fica exonerado João Silva do cargo em comissão") == "EXONERATION"
    assert service.is_relevant("EXONERATION") is True


def test_exoneration_at_request_effect() -> None:
    service = ClassificationService()
    assert service.classify_with_effect("É exonerada, a pedido, ANICE DE SOUZA MOURA") == (
        "EXONERATION",
        "REQUESTED",
    )


def test_spaced_exoneration_verb_from_official_gazette_is_recognized() -> None:
    service = ClassificationService()
    text = "resolve E X O N E R A R JOSÉ DHONATA DA SILVA de suas funções"
    assert service.classify(text) == "EXONERATION"


def test_spaced_retirement_verb_from_official_gazette_is_recognized() -> None:
    service = ClassificationService()
    text = "resolve A P O S E N T A R MARIA DA SILVA no cargo efetivo"
    assert service.classify(text) == "RETIREMENT"


def test_dismissal_is_distinct() -> None:
    service = ClassificationService()
    assert service.classify("Aplicar pena de demissão ao servidor") == "DISMISSAL"
    assert service.is_relevant("DISMISSAL") is True


def test_hypothetical_dismissal_mention_is_not_a_dismissal_act() -> None:
    service = ClassificationService()
    text = (
        "em caso de prescrição da pretensão punitiva, não sendo mais possível aplicar qualquer "
        "penalidade ao servidor, nem instaurar PAD com vistas à demissão"
    )
    assert service.classify(text) == "UNKNOWN"


def test_retirement_revoked_effect() -> None:
    service = ClassificationService()
    assert service.classify_with_effect("Fica revogada a aposentadoria concedida anteriormente") == (
        "RETIREMENT",
        "REVOKED",
    )


def test_appointment_is_classified_but_not_relevant() -> None:
    service = ClassificationService()
    category = service.classify("É nomeado João Silva para cargo no Estado do Tocantins")
    assert category == "APPOINTMENT"
    assert service.is_relevant(category) is False


def test_intergovernmental_movement_is_relevant() -> None:
    service = ClassificationService()
    category = service.classify("Servidor municipal cedido ao Estado do Tocantins")
    assert category == "MUNICIPAL_TO_STATE"
    assert service.is_relevant(category) is True


def test_state_target_without_municipal_word_is_possible_movement() -> None:
    service = ClassificationService()
    category = service.classify("Fica cedido à Secretaria de Estado da Saúde")
    assert category == "POSSIBLE_INTERGOVERNMENTAL_MOVEMENT"
    assert service.is_relevant(category) is True


def test_isolated_cession_is_not_final_business_result() -> None:
    service = ClassificationService()
    category = service.classify("Servidor cedido para outro órgão municipal")
    assert category == "CESSION"
    assert service.is_relevant(category) is False


def test_concessao_does_not_match_cessao() -> None:
    service = ClassificationService()
    category = service.classify(
        "Município de Gurupi, Estado do Tocantins. Dispõe sobre concessão de Progressão Vertical aos servidores."
    )
    assert category == "UNKNOWN"


def test_municipal_cession_is_not_promoted_to_state_by_generic_header() -> None:
    service = ClassificationService()
    text = (
        "MUNICÍPIO DE GURUPI, ESTADO DO TOCANTINS. Fica revogada a prorrogação da cessão do "
        "servidor MARCOS VINICIUS CARDOSO DE FARIA ao Município de Porto Nacional, Estado do Tocantins."
    )
    assert service.classify(text) == "CESSION"


def test_iptu_mention_is_not_relevant() -> None:
    service = ClassificationService()
    category = service.classify(
        "IPTU cadastro imobiliário 02023072121 GILMAR BARBOSA lançamento tributário"
    )
    assert category == "ADMINISTRATIVE_MENTION"
    assert service.is_relevant(category) is False


def test_unknown_name_list_is_not_relevant() -> None:
    service = ClassificationService()
    category = service.classify("02023072176 JUAREZ DA SILVA ALVES XERENTE 02023072121 GILMAR BARBOSA")
    assert category == "UNKNOWN"
    assert service.is_relevant(category) is False
