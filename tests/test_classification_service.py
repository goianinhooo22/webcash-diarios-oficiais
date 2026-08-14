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


def test_retirement_reversal_distinguishes_granted_from_denied() -> None:
    service = ClassificationService()

    assert service.classify_with_effect(
        "Resolve conceder a reversão de aposentadoria da servidora MARIA DA SILVA."
    ) == ("RETIREMENT", "REVERSED")
    assert service.classify_with_effect(
        "Indefere o pedido de reversão da aposentadoria do servidor JOÃO DA SILVA."
    ) == ("RETIREMENT", "DENIED")


def test_retirement_renunciation_and_transformation_are_relevant() -> None:
    service = ClassificationService()

    assert service.classify_with_effect(
        "A segurada renuncia à aposentadoria anteriormente concedida."
    ) == ("RETIREMENT", "RENOUNCED")
    assert service.classify_with_effect(
        "Resolve transformar a aposentadoria por incapacidade permanente em aposentadoria voluntária."
    ) == ("RETIREMENT", "TRANSFORMED")


def test_generic_transformation_near_retirement_is_not_an_act() -> None:
    service = ClassificationService()
    text = "Dispõe sobre transformação do cargo e requisitos futuros para aposentadoria."
    assert service.classify(text) == "UNKNOWN"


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


def test_ceder_and_requisition_require_server_context() -> None:
    service = ClassificationService()

    cession = service.classify("Resolve ceder a servidora MARIA DA SILVA para outro órgão.")
    requisition = service.classify("Resolve requisitar o servidor JOÃO DA SILVA para esta Secretaria.")

    assert cession == "CESSION"
    assert requisition == "REQUISITION"
    assert category_allowed_for_scope("GURUPI_PREF", requisition) is True
    assert category_allowed_for_scope("GURUPI_PREV", requisition) is False


def test_material_requisition_and_space_cession_are_not_functional_events() -> None:
    service = ClassificationService()

    assert service.classify(
        "Processo de requisição de materiais destinados ao servidor responsável."
    ) == "UNKNOWN"
    assert service.classify(
        "Autoriza ceder espaço para atendimento do servidor público."
    ) == "UNKNOWN"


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


def test_license_prize_is_not_payment_interruption_by_itself() -> None:
    service = ClassificationService()
    assert service.classify("Concede licença-prêmio à servidora pelo prazo de 90 dias.") == "UNKNOWN"


def test_abandonment_of_position_is_functional_event() -> None:
    service = ClassificationService()
    category = service.classify("Aplica demissão por abandono de cargo ao servidor público.")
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
    assert category_allowed_for_scope("GURUPI_PREV", category) is False


def test_retiree_death_is_relevant_only_for_prev() -> None:
    service = ClassificationService()
    category = service.classify("Registra o óbito do aposentado JOÃO DA SILVA.")
    assert category == "BENEFICIARY_DEATH"
    assert category_allowed_for_scope("GURUPI_PREV", category) is True
    assert category_allowed_for_scope("GURUPI_PREF", category) is False


def test_pensioner_death_is_relevant_for_prev() -> None:
    service = ClassificationService()
    category = service.classify("Registra o óbito da pensionista MARIA DA SILVA e encerra o benefício.")
    assert category == "PENSION"
    assert category_allowed_for_scope("PALMAS_PREV", category) is True


def test_isolated_pension_terms_are_not_events() -> None:
    service = ClassificationService()

    assert service.classify(
        "A lei disciplina a aposentadoria e a pensão por morte dos segurados."
    ) == "UNKNOWN"
    assert service.classify(
        "Relação cadastral de aposentados, pensionistas e dependentes do regime próprio."
    ) == "UNKNOWN"


def test_pension_grant_restoration_and_review_are_events() -> None:
    service = ClassificationService()

    assert service.classify_with_effect(
        "Resolve conceder pensão por morte à beneficiária MARIA DA SILVA."
    ) == ("PENSION", "GRANTED")
    assert service.classify_with_effect(
        "Dispõe sobre o restabelecimento da pensão por morte de MARIA DA SILVA."
    ) == ("PENSION", "RESTORED")
    assert service.classify_with_effect(
        "Promove a revisão do benefício de pensão de MARIA DA SILVA."
    ) == ("PENSION", "REVISED")


def test_pension_death_distinguishes_deceased_from_pension_recipient() -> None:
    service = ClassificationService()
    text = (
        "Art. 1º CONCEDER a MARIA CELESTE SANTA CRUZ FERREIRA o benefício "
        "de Pensão por Morte do ex-segurado MOISES FERREIRA DOS SANTOS, "
        "com efeitos a partir da data do óbito."
    )

    assert service.classify_with_effect_for_person(
        text,
        "MOISES FERREIRA DOS SANTOS",
    ) == ("BENEFICIARY_DEATH", "DEATH_RECORDED")
    assert service.classify_with_effect_for_person(
        text,
        "MARIA CELESTE SANTA CRUZ FERREIRA",
    ) == ("PENSION", "GRANTED")


def test_structured_ex_insured_record_is_classified_as_death() -> None:
    service = ClassificationService()
    text = (
        "CONCEDER à viúva o benefício de pensão por morte. "
        "PROCESSO Nº 2013/2483/000119. "
        "EX-SEGURADO: EDMUNDO MACARIO DA CRUZ. "
        "ÓRGÃO: Secretaria da Saúde."
    )

    assert service.classify_with_effect_for_person(
        text,
        "EDMUNDO MACARIO DA CRUZ",
    ) == ("BENEFICIARY_DEATH", "DEATH_RECORDED")


def test_ex_server_act_with_later_death_conclusion_is_classified_as_death() -> None:
    service = ClassificationService()
    text = (
        "PORTARIA Nº 1125/2021/GASEC. Art. 1º CONCEDER a evolução funcional "
        "ao ex-servidor público ADELMO TOSTA DE LACERDA, Número Funcional "
        "221299/3. Art. 2º Incumbirá ao IGEPREV a implementação do efeito "
        "financeiro em razão do falecimento."
    )

    assert service.classify_with_effect_for_person(
        text,
        "ADELMO TOSTA DE LACERDA",
    ) == ("DEATH", "DEATH_RECORDED")


def test_person_named_only_as_official_does_not_inherit_someone_elses_death() -> None:
    service = ClassificationService()
    text = (
        "A servidora ANA PEREIRA instruiu o processo que concedeu pensão por "
        "morte do ex-segurado JOAO DA SILVA."
    )

    assert service.classify_with_effect_for_person(
        text,
        "ANA PEREIRA",
    )[0] != "BENEFICIARY_DEATH"


def test_restored_pension_is_not_mistaken_for_historical_suspension() -> None:
    service = ClassificationService()
    text = (
        "Dispõe sobre o reestabelecimento de pensão por morte. "
        "A decisão determinou o restabelecimento do benefício com efeitos retroativos "
        "à data da suspensão. Art. 1º Restabelecer o benefício de pensão por morte."
    )
    assert service.classify_with_effect(text) == ("PENSION", "RESTORED")


def test_pension_extinction_by_marriage_is_an_event() -> None:
    service = ClassificationService()
    category, effect = service.classify_with_effect(
        "Determina a extinção da pensão da dependente em razão de casamento ou união estável."
    )
    assert category == "PENSION"
    assert effect == "ENDED"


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
    assert category == "BENEFIT_SUSPENSION"
    assert effect == "SUSPENDED"
    assert category_allowed_for_scope("TOCANTINS_IGEPREV", category) is True


def test_proof_of_life_warning_is_not_an_actual_suspension() -> None:
    service = ClassificationService()
    text = (
        "A falta de prova de vida poderá acarretar a suspensão do pagamento do benefício."
    )
    assert service.classify(text) == "UNKNOWN"


def test_actual_proof_of_life_suspension_and_payment_block_are_events() -> None:
    service = ClassificationService()

    assert service.classify_with_effect(
        "Fica suspenso o pagamento do benefício da pensionista por ausência de prova de vida."
    ) == ("BENEFIT_SUSPENSION", "SUSPENDED")
    assert service.classify_with_effect(
        "Fica bloqueado o pagamento da aposentadoria por ausência de recadastramento."
    ) == ("BENEFIT_SUSPENSION", "BLOCKED")
    assert service.classify("Campanha anual de prova de vida e recadastramento.") == "UNKNOWN"


def test_generic_previdentiary_benefit_change_is_relevant_only_for_prev() -> None:
    service = ClassificationService()

    cancelled = service.classify_with_effect(
        "Fica cancelado o benefício previdenciário de JOÃO DA SILVA."
    )
    restored = service.classify_with_effect(
        "Fica restabelecido o benefício previdenciário de MARIA DA SILVA."
    )

    assert cancelled == ("BENEFIT_CHANGE", "CANCELLED")
    assert restored == ("BENEFIT_CHANGE", "RESTORED")
    assert category_allowed_for_scope("PALMAS_PREV", "BENEFIT_CHANGE") is True
    assert category_allowed_for_scope("PALMAS_PREF", "BENEFIT_CHANGE") is False


def test_contract_cancellation_is_not_a_previdentiary_benefit_change() -> None:
    service = ClassificationService()
    assert service.classify("Cancelamento do contrato de fornecimento de vale-benefício.") == "UNKNOWN"


def test_improper_accumulation_needs_an_actual_payment_action() -> None:
    service = ClassificationService()

    assert service.classify("É vedada a acumulação indevida de benefícios.") == "UNKNOWN"
    assert service.classify_with_effect(
        "Fica suspenso o pagamento do benefício previdenciário por acumulação indevida."
    ) == ("BENEFIT_SUSPENSION", "SUSPENDED")


def test_vacation_suspension_is_functional_only() -> None:
    service = ClassificationService()
    category, effect = service.classify_with_effect(
        "Determina a suspensão de férias do servidor público municipal."
    )
    assert category == "SUSPENSION"
    assert effect == "SUSPENDED"
    assert category_allowed_for_scope("GURUPI_PREF", category) is True
    assert category_allowed_for_scope("GURUPI_PREV", category) is False


def test_beneficiary_exclusion_is_previdenciary_only() -> None:
    service = ClassificationService()
    category = service.classify("Fica a beneficiária excluída da relação previdenciária.")
    assert category == "BENEFIT_EXCLUSION"
    assert category_allowed_for_scope("PALMAS_PREV", category) is True
    assert category_allowed_for_scope("PALMAS_PREF", category) is False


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
