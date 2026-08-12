from app.adapters.registry import category_allowed_for_scope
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


def test_retirement_word_inside_stay_bonus_is_not_retirement_act() -> None:
    service = ClassificationService()
    text = (
        "Fica concedido abono de permanência à servidora por permanecer em atividade após "
        "completar as exigências para a aposentadoria voluntária."
    )
    assert service.classify(text) == "UNKNOWN"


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


def test_isolated_cession_is_relevant_for_active_payroll_but_not_prev() -> None:
    service = ClassificationService()
    category = service.classify("Servidor cedido para outro órgão municipal")
    assert category == "CESSION"
    assert service.is_relevant(category) is True
    assert category_allowed_for_scope("GURUPI_PREF", category) is True
    assert category_allowed_for_scope("PALMAS_PREV", category) is False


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


def test_health_treatment_leave_is_relevant() -> None:
    service = ClassificationService()
    text = "Concede licença para tratamento de saúde à servidora Maria da Silva."
    assert service.classify(text) == "RELEVANT_LEAVE"
    assert service.classify_relevant_leave_reason(text) == "HEALTH_TREATMENT"


def test_family_illness_leave_is_relevant() -> None:
    service = ClassificationService()
    text = "Concede licença por motivo de doença em pessoa da família ao servidor."
    assert service.classify(text) == "RELEVANT_LEAVE"
    assert service.classify_relevant_leave_reason(text) == "FAMILY_ILLNESS"


def test_maternity_and_paternity_are_relevant() -> None:
    service = ClassificationService()
    maternity = "Concede licença-maternidade à servidora."
    paternity = "Concede licença-paternidade ao servidor."
    assert service.classify(maternity) == "RELEVANT_LEAVE"
    assert service.classify(paternity) == "RELEVANT_LEAVE"
    assert service.classify_relevant_leave_reason(maternity) == "MATERNITY_PATERNITY"
    assert service.classify_relevant_leave_reason(paternity) == "MATERNITY_PATERNITY"


def test_training_leave_is_relevant() -> None:
    service = ClassificationService()
    text = "Concede licença para capacitação ao servidor público."
    assert service.classify(text) == "RELEVANT_LEAVE"
    assert service.classify_relevant_leave_reason(text) == "TRAINING"


def test_private_interest_leave_is_relevant() -> None:
    service = ClassificationService()
    text = "Concede licença para tratar de interesses particulares pelo prazo de dois anos."
    assert service.classify(text) == "RELEVANT_LEAVE"
    assert service.classify_relevant_leave_reason(text) == "PRIVATE_INTEREST"


def test_class_mandate_leave_is_relevant() -> None:
    service = ClassificationService()
    text = "Autoriza afastamento para desempenho de mandato classista."
    assert service.classify(text) == "RELEVANT_LEAVE"
    assert service.classify_relevant_leave_reason(text) == "CLASS_MANDATE"


def test_spouse_accompaniment_leave_is_relevant() -> None:
    service = ClassificationService()
    text = "Concede licença para acompanhar o cônjuge removido para outra localidade."
    assert service.classify(text) == "RELEVANT_LEAVE"
    assert service.classify_relevant_leave_reason(text) == "SPOUSE_ACCOMPANIMENT"


def test_military_service_leave_is_relevant() -> None:
    service = ClassificationService()
    text = "Concede licença para o serviço militar ao servidor."
    assert service.classify(text) == "RELEVANT_LEAVE"
    assert service.classify_relevant_leave_reason(text) == "MILITARY_SERVICE"


def test_political_activity_leave_is_relevant() -> None:
    service = ClassificationService()
    text = "Concede licença para atividade política ao servidor."
    assert service.classify(text) == "RELEVANT_LEAVE"
    assert service.classify_relevant_leave_reason(text) == "POLITICAL_ACTIVITY"


def test_generic_leave_is_not_relevant_without_authorized_reason() -> None:
    service = ClassificationService()
    assert service.classify("Concede licença ao servidor pelo prazo de 30 dias.") == "UNKNOWN"
    assert service.classify("Autoriza afastamento temporário do servidor.") == "UNKNOWN"


def test_abandonment_of_position_is_functional_event() -> None:
    service = ClassificationService()
    category = service.classify("Aplica demissão por abandono de cargo ao servidor público.")
    # Demissão é mais específica e tem precedência quando o próprio ato aplica a penalidade.
    assert category == "DISMISSAL"

    category = service.classify("Processo conclusivo reconhece abandono de cargo pelo servidor.")
    assert category == "ABANDONMENT_OF_POSITION"
    assert category_allowed_for_scope("GURUPI_PREF", category) is True
    assert category_allowed_for_scope("TOCANTINS_IGEPREV", category) is False


def test_server_death_is_relevant_for_active_payroll() -> None:
    service = ClassificationService()
    category = service.classify("Declara vacância em razão do falecimento do servidor JOÃO DA SILVA.")
    assert category == "DEATH"
    assert category_allowed_for_scope("GURUPI_PREF", category) is True


def test_pensioner_death_is_relevant_for_prev() -> None:
    service = ClassificationService()
    category = service.classify("Registra o óbito da pensionista MARIA DA SILVA e encerra o benefício.")
    assert category == "PENSION"
    assert category_allowed_for_scope("PALMAS_PREV", category) is True


def test_pension_end_by_loss_of_dependent_status_is_prev_event() -> None:
    service = ClassificationService()
    category, effect = service.classify_with_effect(
        "Determina a cessação da cota em razão da perda da qualidade de dependente."
    )
    assert category == "PENSION"
    assert effect == "ENDED"
    assert category_allowed_for_scope("TOCANTINS_IGEPREV", category) is True


def test_benefit_suspension_is_prev_event() -> None:
    service = ClassificationService()
    category, effect = service.classify_with_effect(
        "Fica suspenso o pagamento do benefício de aposentadoria do segurado."
    )
    assert category == "RETIREMENT"
    assert effect == "SUSPENDED"
    assert category_allowed_for_scope("TOCANTINS_IGEPREV", category) is True


def test_function_dispensation_and_designation_are_functional_only() -> None:
    service = ClassificationService()

    dispensation = service.classify("Fica dispensado o servidor da função de confiança.")
    designation = service.classify("Fica designada a servidora para função de chefia.")

    assert dispensation == "FUNCTION_DISPENSATION"
    assert designation == "DESIGNATION"
    assert category_allowed_for_scope("GURUPI_PREF", dispensation) is True
    assert category_allowed_for_scope("GURUPI_PREF", designation) is True
    assert category_allowed_for_scope("PALMAS_PREV", dispensation) is False
    assert category_allowed_for_scope("PALMAS_PREV", designation) is False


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
