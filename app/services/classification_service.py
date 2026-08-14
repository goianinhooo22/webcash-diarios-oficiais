from __future__ import annotations

import re

from app.utils.text_normalization import normalize_text


_SPACED_WORD_RE = re.compile(r"(?<![A-Z0-9])(?:[A-Z]\s+){3,}[A-Z](?![A-Z0-9])")


def _normalize_for_classification(text: str) -> str:
    """Normaliza texto e recompõe palavras diagramadas com letras espaçadas."""
    normalized = normalize_text(text)

    def collapse(match: re.Match[str]) -> str:
        return re.sub(r"\s+", "", match.group(0))

    return _SPACED_WORD_RE.sub(collapse, normalized)


def _contains_exact(normalized: str, term: str) -> bool:
    return bool(
        re.search(
            rf"(?<![A-Z0-9]){re.escape(term)}(?![A-Z0-9])",
            normalized,
        )
    )


def _is_dismissal_act(normalized: str) -> bool:
    if any(_contains_exact(normalized, term) for term in ("DEMITIR", "DEMITIDO", "DEMITIDA")):
        return True

    strong_patterns = (
        r"\bPENA\s+DE\s+DEMISSAO\b",
        r"\bPENALIDADE\s+DE\s+DEMISSAO\b",
        r"\bDISPOE\s+SOBRE\s+(?:A\s+)?DEMISSAO\b",
        r"\bDEMISSAO\s+(?:DO|DA|DE)\s+SERVIDOR(?:A)?\b",
    )
    if any(re.search(pattern, normalized) for pattern in strong_patterns):
        return True

    hypothetical_or_negative_patterns = (
        r"\bNAO\s+SENDO\s+(?:MAIS\s+)?POSSIVEL\b.{0,220}\bDEMISSAO\b",
        r"\bNAO\s+(?:E|ERA|FOI|SERA|SERIA)?\s*POSSIVEL\b.{0,220}\bDEMISSAO\b",
        r"\bNEM\b.{0,160}\bDEMISSAO\b",
        r"\bCOM\s+VISTAS\s+A\s+DEMISSAO\b",
        r"\bHIPOTESE\s+DE\s+DEMISSAO\b",
        r"\bPOSSIBILIDADE\s+DE\s+DEMISSAO\b",
    )
    if any(re.search(pattern, normalized) for pattern in hypothetical_or_negative_patterns):
        return False

    return bool(
        re.search(
            r"\b(?:APLICAR|APLICA|APLICADA|APLICADO|DECRETA|DETERMINA|RESOLVE)\b.{0,120}\bDEMISSAO\b",
            normalized,
        )
    )


def _is_retirement_act(normalized: str) -> bool:
    """Distingue aposentadoria efetiva de mera menção a requisito previdenciário."""
    if _contains_exact(normalized, "APOSENTAR"):
        return True

    patterns = (
        r"\bFICA\s+APOSENTAD[OA]\b",
        r"\bCONCEDER\s+(?:A\s+)?APOSENTADORIA\b",
        r"\bCONCEDE\s+(?:A\s+)?APOSENTADORIA\b",
        r"\bCONCEDID[AO]\s+(?:A\s+)?APOSENTADORIA\b",
        r"\bAPOSENTADORIA\s+CONCEDIDA\b",
        r"\bREVOGAD[AO]\s+(?:A\s+)?APOSENTADORIA\b",
        r"\bCASSAD[AO]\s+(?:A\s+)?APOSENTADORIA\b",
        r"\bSUSPENS[AO]\w*\s+(?:DO\s+PAGAMENTO\s+DA\s+)?APOSENTADORIA\b",
        r"\bRESTABELEC\w*\s+(?:O\s+PAGAMENTO\s+DA\s+)?APOSENTADORIA\b",
        r"\bREVERSAO\s+(?:DE|DA)\s+APOSENTADORIA\b",
        r"\bREVERTER\s+(?:A\s+)?APOSENTADORIA\b",
        r"\bFICA\s+REVERTID[AO]\s+(?:A\s+)?APOSENTADORIA\b",
        r"\bAPOSENTADORIA\b.{0,100}\bREVERTID[AO]\b",
        r"\bRENUNCI(?:A|AR|OU)\b.{0,100}\bAPOSENTADORIA\b",
        r"\bANUL(?:AR|AD[AO]|ACAO)\b.{0,100}\bAPOSENTADORIA\b",
        r"\bCANCEL(?:AR|AD[AO]|AMENTO)\b.{0,100}\bAPOSENTADORIA\b",
        r"\bINDEFER(?:IR|E|ID[AO])\b.{0,140}\bAPOSENTADORIA\b",
        r"\bAPOSENTADORIA\b.{0,140}\bINDEFERID[AO]\b",
        r"\b(?:PROMOVER|CONCEDER|DEFERIR|INDEFERIR)\b.{0,100}\bREVISAO\b.{0,140}\bAPOSENTADORIA\b",
        r"\bREVISAO\s+(?:DO\s+BENEFICIO\s+PREVIDENCIARIO\s+DE|DA)\s+APOSENTADORIA\b",
        r"\bTRANSFORMAR\s+(?:A\s+)?APOSENTADORIA\b",
        r"\bTRANSFORMACAO\s+DA\s+APOSENTADORIA\s+(?:POR|DE)\b",
    )
    return any(re.search(pattern, normalized) for pattern in patterns)


def _is_pension_event(normalized: str) -> bool:
    pension_target = (
        r"(?:PENSAO|PENSIONISTA(?:S)?|COTA\s+(?:DA\s+)?PENSAO|"
        r"COTA\s+PREVIDENCIARIA)"
    )
    pension_action = (
        r"(?:CONCEDER|CONCEDE|CONCEDID[AO]|DEFERIR|DEFERID[AO]|"
        r"INDEFERIR|INDEFERID[AO]|IMPLANTAR|IMPLANTAD[AO]|"
        r"SUSPENDER|SUSPENS(?:AO|A|O)|BLOQUEAR|BLOQUEAD[AO]|BLOQUEIO|"
        r"CESSAR|CESSAD[AO]|CESSACAO|EXTINGUIR|EXTINGUE|EXTINT[AO]|EXTINCAO|"
        r"ENCERRAR|ENCERRAD[AO]|ENCERRAMENTO|CANCELAR|CANCELAD[AO]|CANCELAMENTO|"
        r"ANULAR|ANULAD[AO]|ANULACAO|RESTABELEC\w*|REESTABELEC\w*|"
        r"REATIVAR|REATIVAD[AO]|"
        r"REVISAR|REVISAO|RETIFICAR|RETIFICACAO|REAJUSTAR|REAJUSTE)"
    )
    action_patterns = (
        rf"\b{pension_action}\b.{{0,200}}\b{pension_target}\b",
        rf"\b{pension_target}\b.{{0,200}}\b{pension_action}\b",
    )
    if any(re.search(pattern, normalized) for pattern in action_patterns):
        return True

    dependent_end_patterns = (
        r"\b(?:DETERMINA|DECLARA|RECONHECE|FORMALIZA)\b.{0,160}\bPERDA\s+DA\s+QUALIDADE\s+DE\s+(?:DEPENDENTE|BENEFICIARI[OA])\b",
        r"\bCESSA\w*\s+(?:A\s+)?COTA\s+(?:POR|DO)\s+DEPENDENTE\b",
        r"\bEXTING\w*\s+(?:A\s+)?COTA\s+(?:POR|DO)\s+DEPENDENTE\b",
        r"\b(?:MORTE|OBITO|FALECIMENTO)\s+(?:DO|DA|DE)\s+PENSIONISTA\b",
        r"\bPENSIONISTA\b.{0,120}\b(?:MORTE|OBITO|FALECIMENTO)\b",
        r"\bCESSACAO\s+DA\s+(?:INCAPACIDADE|INVALIDEZ)\b.{0,180}\b(?:DEPENDENTE|PENSIONISTA|PENSAO)\b",
        r"\b(?:DEPENDENTE|PENSIONISTA|PENSAO)\b.{0,180}\bCESSACAO\s+DA\s+(?:INCAPACIDADE|INVALIDEZ)\b",
    )
    return any(re.search(pattern, normalized) for pattern in dependent_end_patterns)


def _is_direct_death_event(normalized: str) -> bool:
    """Reconhece falecimento diretamente ligado ao vínculo/benefício pesquisado.

    Evita classificar como DEATH toda pensão por morte apenas porque o ato
    menciona o óbito do instituidor.
    """
    patterns = (
        r"\bSERVIDOR(?:A)?\b.{0,100}\bFALECEU\b",
        r"\bFALECID[OA]\b.{0,100}\bSERVIDOR(?:A)?\b",
        r"\bVACANCIA\b.{0,160}\bFALECIMENTO\b",
        r"\bCARGO\s+VAGO\b.{0,160}\bFALECIMENTO\b",
        r"\bFALECIMENTO\b.{0,120}\bSERVIDOR(?:A)?\b",
        r"\bOBITO\b.{0,120}\b(?:SERVIDOR(?:A)?|APOSENTAD[OA]|PENSIONISTA|BENEFICIARI[OA])\b",
        r"\b(?:APOSENTAD[OA]|PENSIONISTA|BENEFICIARI[OA])\b.{0,120}\bOBITO\b",
    )
    return any(re.search(pattern, normalized) for pattern in patterns)


def _is_abandonment_event(normalized: str) -> bool:
    patterns = (
        r"\bABANDONO\s+DE\s+CARGO\b",
        r"\bABANDONOU\s+(?:O\s+)?CARGO\b",
        r"\bABANDONO\s+DO\s+CARGO\b",
    )
    if not any(re.search(pattern, normalized) for pattern in patterns):
        return False

    # Menção puramente hipotética não é evento funcional.
    if re.search(r"\b(?:HIPOTESE|POSSIBILIDADE|CARACTERIZACAO)\b.{0,120}\bABANDONO\s+(?:DE|DO)\s+CARGO\b", normalized):
        return False
    return True


def _is_suspension_event(normalized: str) -> bool:
    target = r"(?:SERVIDOR(?:A)?|PAGAMENTO|BENEFICIO|PROVENTO|APOSENTADORIA|PENSAO|REMUNERACAO)"
    conclusive_patterns = (
        rf"\bFICA\s+(?:SUSPENS[OA]|BLOQUEAD[OA])\b.{{0,220}}\b{target}\b",
        rf"\b{target}\b.{{0,220}}\bFICA\s+(?:SUSPENS[OA]|BLOQUEAD[OA])\b",
        rf"\b(?:RESOLVE|DETERMINA|DECIDE|APLICA|IMPOE)\b.{{0,100}}\b(?:SUSPENDER|BLOQUEAR)\b.{{0,220}}\b{target}\b",
        rf"\b(?:SUSPENDER|BLOQUEAR)\s+(?:O|A|OS|AS)\b.{{0,80}}\b{target}\b",
        r"\b(?:APLICA|IMPOE|IMPOSTA)\b.{0,100}\bPENALIDADE\s+DE\s+SUSPENSAO\b",
    )
    if any(re.search(pattern, normalized) for pattern in conclusive_patterns):
        return True

    prospective_patterns = (
        r"\b(?:PODERA|PODERAO|SUJEIT[OA]S?|EVITAR|ACARRETARA|IMPLICARA)\b.{0,180}\b(?:SUSPENSAO|BLOQUEIO)\b",
        r"\bSOB\s+PENA\s+DE\s+(?:SUSPENSAO|BLOQUEIO)\b",
        r"\bCASO\s+NAO\b.{0,220}\b(?:SUSPENS[AO]|BLOQUEIO)\b",
        r"\bNAO\s+(?:REALIZAR|EFETUAR|COMPARECER)\b.{0,220}\b(?:SUSPENS[AO]|BLOQUEIO)\b",
    )
    if any(re.search(pattern, normalized) for pattern in prospective_patterns):
        return False

    restoration_patterns = (
        r"\b(?:RESTABELEC|REESTABELEC)\w*\b.{0,220}\b(?:BENEFICIO|APOSENTADORIA|PENSAO|PROVENTO)\b",
        r"\b(?:BENEFICIO|APOSENTADORIA|PENSAO|PROVENTO)\b.{0,220}\b(?:RESTABELEC|REESTABELEC)\w*\b",
    )
    if any(re.search(pattern, normalized) for pattern in restoration_patterns):
        return False

    descriptive_patterns = (
        rf"\b(?:SUSPENSAO|BLOQUEIO)\b.{{0,180}}\b{target}\b",
        rf"\b{target}\b.{{0,180}}\b(?:SUSPENS[OA]|SUSPENSAO|BLOQUEAD[OA]|BLOQUEIO)\b",
    )
    return any(re.search(pattern, normalized) for pattern in descriptive_patterns)


def _is_previdenciary_suspension(normalized: str) -> bool:
    previdenciary_signals = (
        "APOSENTADORIA",
        "APOSENTADO",
        "APOSENTADA",
        "PENSAO",
        "PENSIONISTA",
        "BENEFICIO PREVIDENCIARIO",
        "COTA PREVIDENCIARIA",
        "PROVENTO",
        "PROVENTOS",
        "PROVA DE VIDA",
        "CENSO PREVIDENCIARIO",
        "RECADASTRAMENTO PREVIDENCIARIO",
    )
    return any(_contains_exact(normalized, term) for term in previdenciary_signals)


def _is_previdenciary_death(normalized: str) -> bool:
    return any(
        _contains_exact(normalized, term)
        for term in (
            "APOSENTADO",
            "APOSENTADA",
            "PENSIONISTA",
            "BENEFICIARIO",
            "BENEFICIARIA",
        )
    )


def _death_category_for_person(normalized: str, person_name: str) -> str | None:
    """Identifica se o nome pesquisado e o sujeito do obito mencionado.

    Atos de pensao por morte normalmente trazem, no mesmo trecho, o nome do
    dependente que recebe o beneficio e o nome do ex-segurado falecido. A
    classificacao generica nao consegue distinguir esses papeis; esta rotina
    exige que o indicador de obito esteja ligado ao nome pesquisado.
    """
    normalized_person = _normalize_for_classification(person_name)
    if not normalized_person or normalized_person not in normalized:
        return None

    person_pattern = r"\s+".join(re.escape(part) for part in normalized_person.split())
    person = rf"(?<![A-Z0-9]){person_pattern}(?![A-Z0-9])"

    previdenciary_patterns = (
        rf"\bPENSAO\s+POR\s+MORTE\s+(?:DO|DA|DE)\s+"
        rf"(?:EX[\s-]*)?SEGURAD[OA]\s+{person}",
        rf"\b(?:EX[\s-]*)?SEGURAD[OA]\s*:?\s*{person}",
        rf"\b(?:APOSENTAD[OA]|PENSIONISTA|BENEFICIARI[OA]|INSTITUIDOR[A]?)\s*:?\s*"
        rf"{person}.{{0,180}}\b(?:OBITO|FALECIMENTO|FALECEU|FALECID[OA])\b",
        rf"\b(?:OBITO|FALECIMENTO)\s+(?:DO|DA|DE)\s+"
        rf"(?:APOSENTAD[OA]|PENSIONISTA|BENEFICIARI[OA]|INSTITUIDOR[A]?)\s+{person}",
    )
    has_pension_death_context = "PENSAO POR MORTE" in normalized
    for index, pattern in enumerate(previdenciary_patterns):
        if not re.search(pattern, normalized):
            continue
        # "EX-SEGURADO: NOME" so comprova o obito quando o proprio ato trata
        # de pensao por morte. Nos demais padroes o vinculo com o obito e direto.
        if index == 1 and not has_pension_death_context:
            continue
        return "BENEFICIARY_DEATH"

    functional_patterns = (
        rf"\b(?:OBITO|FALECIMENTO|MORTE)\s+(?:DO|DA|DE)\s+"
        rf"(?:(?:EX[\s-]*)?SERVIDOR(?:A)?\s+)?{person}",
        rf"\b(?:SERVIDOR(?:A)?|EX[\s-]*SERVIDOR(?:A)?)\s+{person}.{{0,100}}"
        rf"\b(?:FALECEU|FALECID[OA]|VEIO\s+A\s+OBITO)\b",
        rf"\b{person}.{{0,80}}\b(?:FALECEU|VEIO\s+A\s+OBITO)\b",
        rf"\b(?:FALECID[OA]|MORT[OA])\s+{person}",
        rf"\bEX[\s-]*SERVIDOR(?:A)?(?:\s+PUBLIC[OA])?\s+{person}.{{0,900}}"
        rf"\bEM\s+RAZAO\s+DO\s+FALECIMENTO\b",
    )
    if any(re.search(pattern, normalized) for pattern in functional_patterns):
        return "DEATH"
    return None


def _is_previdenciary_exclusion(normalized: str) -> bool:
    return any(
        _contains_exact(normalized, term)
        for term in (
            "APOSENTADO",
            "APOSENTADA",
            "PENSIONISTA",
            "BENEFICIARIO",
            "BENEFICIARIA",
            "BENEFICIO PREVIDENCIARIO",
        )
    )


def _is_benefit_change_event(normalized: str) -> bool:
    """Reconhece mudança previdenciária sem confundir contratos/licitações."""
    action = (
        r"(?:CESSAR|CESSAD[AO]|CESSACAO|EXTINGUIR|EXTINGUE|EXTINT[AO]|EXTINCAO|"
        r"ENCERRAR|ENCERRAD[AO]|ENCERRAMENTO|CANCELAR|CANCELAD[AO]|CANCELAMENTO|"
        r"ANULAR|ANULAD[AO]|ANULACAO|RESTABELEC\w*|REESTABELEC\w*|"
        r"REATIVAR|REATIVAD[AO]|"
        r"REVISAR|REVISAO|RETIFICAR|RETIFICACAO|REAJUSTAR|REAJUSTE)"
    )
    target = r"(?:BENEFICIO\s+PREVIDENCIARIO|PROVENTO|COTA\s+PREVIDENCIARIA)"
    patterns = (
        rf"\b{action}\b.{{0,200}}\b{target}\b",
        rf"\b{target}\b.{{0,200}}\b{action}\b",
        r"\b(?:DETERMINA|DECLARA|RECONHECE|FORMALIZA)\b.{0,160}\bPERDA\s+DA\s+QUALIDADE\s+DE\s+BENEFICIARI[OA]\b",
    )
    return any(re.search(pattern, normalized) for pattern in patterns)


def _is_requisition_event(normalized: str) -> bool:
    patterns = (
        r"\bREQUISITAR\b.{0,140}\b(?:O|A)\s+SERVIDOR(?:A)?\b",
        r"\bREQUISICAO\s+(?:DO|DA|DE)\s+SERVIDOR(?:A)?\b",
        r"\bSERVIDOR(?:A)?\b.{0,120}\bFICA\s+REQUISITAD[OA]\b",
        r"\bFICA\s+REQUISITAD[OA]\b",
    )
    return any(re.search(pattern, normalized) for pattern in patterns)


def _is_cession_event(normalized: str) -> bool:
    if any(
        _contains_exact(normalized, term)
        for term in ("CESSAO", "CEDIDO", "CEDIDA", "COLOCAR A DISPOSICAO")
    ):
        return True

    ceder_patterns = (r"\bCEDER\b.{0,140}\b(?:O|A)\s+SERVIDOR(?:A)?\b",)
    return any(re.search(pattern, normalized) for pattern in ceder_patterns)


def _is_function_dispensation(normalized: str) -> bool:
    patterns = (
        r"\bDISPENSAR\b.{0,220}\b(?:SERVIDOR(?:A)?|FUNCAO|CARGO|ENCARGO|DESIGNACAO)\b",
        r"\bFICA\s+DISPENSAD[OA]\b.{0,220}\b(?:FUNCAO|CARGO|ENCARGO|DESIGNACAO)\b",
        r"\b(?:SERVIDOR(?:A)?|OCUPANTE)\b.{0,180}\bDISPENSAD[OA]\b",
    )
    return any(re.search(pattern, normalized) for pattern in patterns)


def _is_designation(normalized: str) -> bool:
    patterns = (
        r"\bDESIGNAR\b.{0,220}\b(?:SERVIDOR(?:A)?|FUNCAO|CARGO|ENCARGO)\b",
        r"\bFICA\s+DESIGNAD[OA]\b.{0,220}\b(?:FUNCAO|CARGO|ENCARGO)\b",
        r"\b(?:SERVIDOR(?:A)?|OCUPANTE)\b.{0,180}\bDESIGNAD[OA]\b",
    )
    return any(re.search(pattern, normalized) for pattern in patterns)


def _is_exclusion_event(normalized: str) -> bool:
    patterns = (
        r"\bEXCLUIR\b.{0,220}\b(?:SERVIDOR(?:A)?|QUADRO|FOLHA|CARGO|RELACAO)\b",
        r"\bEXCLUID[OA]\b.{0,220}\b(?:QUADRO|FOLHA|CARGO|RELACAO)\b",
        r"\b(?:SERVIDOR(?:A)?|BENEFICIARI[OA])\b.{0,180}\bEXCLUID[OA]\b",
    )
    return any(re.search(pattern, normalized) for pattern in patterns)


def _relevant_leave_reason(normalized: str) -> str | None:
    """Retorna o motivo de licença/afastamento relevante para folha ativa.

    LICENCA/AFASTAMENTO isolados não bastam. A regra exige um dos motivos
    funcionais definidos para reduzir falsos positivos em Diários Oficiais.
    """
    rules: tuple[tuple[str, tuple[str, ...]], ...] = (
        (
            "HEALTH_TREATMENT",
            (
                r"\bTRATAMENTO\s+(?:DA\s+PROPRIA\s+)?SAUDE\b",
                r"\bLICENCA\s+(?:PARA\s+)?TRATAMENTO\s+DE\s+SAUDE\b",
                r"\bAFASTAMENTO\s+(?:PARA\s+)?TRATAMENTO\s+DE\s+SAUDE\b",
                r"\bLICENCA\s+MEDICA\b",
                r"\bACIDENTE\s+EM\s+SERVICO\b",
                r"\bDOENCA\s+PROFISSIONAL\b",
            ),
        ),
        (
            "FAMILY_ILLNESS",
            (
                r"\bDOENCA\s+(?:EM|DE)\s+(?:PESSOA\s+DA\s+)?FAMILIA\b",
                r"\bMOTIVO\s+DE\s+DOENCA\s+(?:EM|DE)\s+(?:PESSOA\s+DA\s+)?FAMILIA\b",
                r"\bACOMPANHAMENTO\s+DE\s+FAMILIAR\s+DOENTE\b",
            ),
        ),
        (
            "MATERNITY_PATERNITY",
            (
                r"\bLICENCA\s*[- ]?MATERNIDADE\b",
                r"\bLICENCA\s*[- ]?PATERNIDADE\b",
                r"\bLICENCA\s+(?:A\s+)?GESTANTE\b",
                r"\bLICENCA\s+(?:A\s+)?ADOTANTE\b",
                r"\bAFASTAMENTO\s+(?:POR\s+)?MATERNIDADE\b",
                r"\bAFASTAMENTO\s+(?:POR\s+)?PATERNIDADE\b",
            ),
        ),
        (
            "TRAINING",
            (
                r"\bLICENCA\s+(?:PARA\s+)?CAPACITACAO\b",
                r"\bAFASTAMENTO\s+(?:PARA\s+)?CAPACITACAO\b",
            ),
        ),
        (
            "PRIVATE_INTEREST",
            (
                r"\bINTERESSE\s+PARTICULAR\b",
                r"\bINTERESSES\s+PARTICULARES\b",
                r"\bTRATAR\s+DE\s+INTERESSES\s+PARTICULARES\b",
            ),
        ),
        (
            "CLASS_MANDATE",
            (
                r"\bDESEMPENHO\s+DE\s+MANDATO\s+CLASSISTA\b",
                r"\bMANDATO\s+CLASSISTA\b",
            ),
        ),
        (
            "SPOUSE_ACCOMPANIMENT",
            (
                r"\bAFASTAMENTO\s+DO\s+CONJUGE\b",
                r"\bAFASTAMENTO\s+DA\s+CONJUGE\b",
                r"\bACOMPANHAR\s+(?:O|A)?\s*CONJUGE\b",
                r"\bACOMPANHAR\s+(?:O|A)?\s*COMPANHEIR[OA]\b",
                r"\bMOTIVO\s+DE\s+AFASTAMENTO\s+DO\s+CONJUGE\b",
            ),
        ),
        (
            "MILITARY_SERVICE",
            (
                r"\bLICENCA\s+(?:PARA\s+O\s+)?SERVICO\s+MILITAR\b",
                r"\bCONVOCACAO\s+PARA\s+O\s+SERVICO\s+MILITAR\b",
            ),
        ),
        (
            "POLITICAL_ACTIVITY",
            (
                r"\bLICENCA\s+(?:PARA\s+)?ATIVIDADE\s+POLITICA\b",
                r"\bAFASTAMENTO\s+(?:PARA\s+)?ATIVIDADE\s+POLITICA\b",
            ),
        ),
    )

    for reason, patterns in rules:
        if any(re.search(pattern, normalized) for pattern in patterns):
            return reason
    return None


def _movement_targets_state(normalized: str) -> bool:
    movement_actions = (
        "CESSAO",
        "CEDER",
        "CEDIDO",
        "CEDIDA",
        "REQUISICAO",
        "REQUISITADO",
        "REQUISITADA",
        "A DISPOSICAO",
        "TRANSFERENCIA",
        "TRANSFERIDO",
        "TRANSFERIDA",
    )
    state_targets = (
        "AO ESTADO",
        "PARA O ESTADO",
        "DO ESTADO",
        "ESTADO DO TOCANTINS",
        "GOVERNO DO ESTADO",
        "SECRETARIA DE ESTADO",
        "PODER EXECUTIVO ESTADUAL",
    )
    municipal_destination_patterns = (
        r"\bAO\s+MUNICIPIO\b",
        r"\bA\s+MUNICIPIO\b",
        r"\bPARA\s+O\s+MUNICIPIO\b",
        r"\bPARA\s+A\s+MUNICIPALIDADE\b",
        r"\bMUNICIPIO\s+DE\b",
    )

    for action in movement_actions:
        action_regex = re.compile(rf"(?<![A-Z0-9]){re.escape(action)}(?![A-Z0-9])")
        for match in action_regex.finditer(normalized):
            trailing = normalized[match.end() : match.end() + 360]
            destination_window = trailing[:260]
            if any(re.search(pattern, destination_window) for pattern in municipal_destination_patterns):
                continue
            if any(_contains_exact(trailing[:320], target) for target in state_targets):
                return True
    return False


class ClassificationService:
    RELEVANT_CATEGORIES = frozenset(
        {
            "EXONERATION",
            "DISMISSAL",
            "SEPARATION",
            "VACANCY",
            "ABANDONMENT_OF_POSITION",
            "DEATH",
            "SUSPENSION",
            "BENEFIT_SUSPENSION",
            "BENEFICIARY_DEATH",
            "RETIREMENT",
            "PENSION",
            "BENEFIT_CHANGE",
            "RELEVANT_LEAVE",
            "CESSION",
            "MUNICIPAL_TO_STATE",
            "POSSIBLE_INTERGOVERNMENTAL_MOVEMENT",
            "FUNCTION_DISPENSATION",
            "DESIGNATION",
            "EXCLUSION",
            "BENEFIT_EXCLUSION",
            "REQUISITION",
        }
    )

    def classify(self, text: str) -> str:
        normalized = _normalize_for_classification(text)

        if any(term in normalized for term in ["EXONERACAO", "EXONERAR", "EXONERADO", "EXONERADA"]):
            return "EXONERATION"
        if _is_dismissal_act(normalized):
            return "DISMISSAL"
        if _is_abandonment_event(normalized):
            return "ABANDONMENT_OF_POSITION"
        if any(term in normalized for term in ["DESLIGAMENTO", "DESLIGAR", "DESLIGADO", "DESLIGADA"]):
            return "SEPARATION"
        if _is_suspension_event(normalized):
            if _is_previdenciary_suspension(normalized):
                return "BENEFIT_SUSPENSION"
            return "SUSPENSION"
        if _is_retirement_act(normalized):
            return "RETIREMENT"
        if _is_pension_event(normalized):
            return "PENSION"
        if _is_direct_death_event(normalized):
            if _is_previdenciary_death(normalized):
                return "BENEFICIARY_DEATH"
            return "DEATH"
        if any(term in normalized for term in ["VACANCIA", "DECLARAR VAGO", "DECLARAR VACANCIA", "CARGO VAGO", "FICA VAGO"]):
            return "VACANCY"
        if _is_benefit_change_event(normalized):
            return "BENEFIT_CHANGE"
        if _relevant_leave_reason(normalized) is not None:
            return "RELEVANT_LEAVE"

        municipality_signals = ["MUNICIPIO", "MUNICIPAL", "PREFEITURA"]

        has_movement_action = (
            _is_cession_event(normalized)
            or _is_requisition_event(normalized)
            or any(
                _contains_exact(normalized, term)
                for term in ("TRANSFERENCIA", "TRANSFERIDO", "TRANSFERIDA")
            )
        )
        has_state_target = _movement_targets_state(normalized)
        has_municipality_context = any(term in normalized for term in municipality_signals)

        if has_movement_action and has_state_target and has_municipality_context:
            return "MUNICIPAL_TO_STATE"
        if has_movement_action and has_state_target:
            return "POSSIBLE_INTERGOVERNMENTAL_MOVEMENT"

        if _is_requisition_event(normalized):
            return "REQUISITION"
        if _is_cession_event(normalized):
            return "CESSION"

        if _is_function_dispensation(normalized):
            return "FUNCTION_DISPENSATION"
        if _is_designation(normalized):
            return "DESIGNATION"
        if _is_exclusion_event(normalized):
            if _is_previdenciary_exclusion(normalized):
                return "BENEFIT_EXCLUSION"
            return "EXCLUSION"

        if any(term in normalized for term in ["NOMEACAO", "NOMEAR", "NOMEADO", "NOMEADA", "E NOMEADO", "E NOMEADA"]):
            return "APPOINTMENT"

        if any(
            term in normalized
            for term in [
                "IPTU",
                "IMPOSTO PREDIAL",
                "CADASTRO IMOBILIARIO",
                "INSCRICAO IMOBILIARIA",
                "LANCAMENTO TRIBUTARIO",
                "DIVIDA ATIVA",
            ]
        ):
            return "ADMINISTRATIVE_MENTION"

        return "UNKNOWN"

    def classify_relevant_leave_reason(self, text: str) -> str | None:
        return _relevant_leave_reason(_normalize_for_classification(text))

    def is_relevant(self, category: str) -> bool:
        return category in self.RELEVANT_CATEGORIES

    def classify_for_person(self, text: str, person_name: str) -> str:
        normalized = _normalize_for_classification(text)
        death_category = _death_category_for_person(normalized, person_name)
        if death_category is not None:
            return death_category
        return self.classify(text)

    def classify_with_effect_for_person(
        self,
        text: str,
        person_name: str,
    ) -> tuple[str, str]:
        category = self.classify_for_person(text, person_name)
        if category in {"DEATH", "BENEFICIARY_DEATH"}:
            return category, "DEATH_RECORDED"
        return self.classify_with_effect(text)

    def classify_with_effect(self, text: str) -> tuple[str, str]:
        category = self.classify(text)
        normalized = _normalize_for_classification(text)

        if category in {"DEATH", "BENEFICIARY_DEATH"}:
            return category, "DEATH_RECORDED"

        if any(
            term in normalized
            for term in ["NEGADA", "NEGADO", "INDEFERE", "INDEFERIR", "INDEFERIDA", "INDEFERIDO"]
        ):
            return category, "DENIED"
        if (
            any(
                term in normalized
                for term in [
                    "REVERTER A APOSENTADORIA",
                    "REVERTER APOSENTADORIA",
                    "FICA REVERTIDA A APOSENTADORIA",
                    "FICA REVERTIDO A APOSENTADORIA",
                    "APOSENTADORIA REVERTIDA",
                    "APOSENTADORIA REVERTIDO",
                ]
            )
            or re.search(r"\b(?:CONCEDER|DEFERIR|AUTORIZA|DETERMINA)\b.{0,120}\bREVERSAO\s+(?:DE|DA)\s+APOSENTADORIA\b", normalized)
        ):
            return category, "REVERSED"
        if any(term in normalized for term in ["ANULADA", "ANULADO", "ANULACAO"]):
            return category, "ANNULLED"
        if any(term in normalized for term in ["REVOGADA", "REVOGADO"]):
            return category, "REVOKED"
        if any(term in normalized for term in ["CANCELADA", "CANCELADO", "CANCELAMENTO"]):
            return category, "CANCELLED"
        restoration_terms = [
            "RESTABELECIDA",
            "RESTABELECIDO",
            "RESTABELECIMENTO",
            "REESTABELECIDA",
            "REESTABELECIDO",
            "REESTABELECIMENTO",
            "REATIVADA",
            "REATIVADO",
            "REATIVACAO",
        ]
        if category not in {"SUSPENSION", "BENEFIT_SUSPENSION"} and any(
            term in normalized for term in restoration_terms
        ):
            return category, "RESTORED"
        if any(term in normalized for term in ["BLOQUEADA", "BLOQUEADO", "BLOQUEIO", "BLOQUEAR"]):
            return category, "BLOCKED"
        if category in {"SUSPENSION", "BENEFIT_SUSPENSION"} or any(
            term in normalized for term in ["SUSPENSA", "SUSPENSO", "SUSPENSAO", "SUSPENDER"]
        ):
            return category, "SUSPENDED"
        if any(
            term in normalized for term in restoration_terms
        ):
            return category, "RESTORED"
        if any(term in normalized for term in ["RENUNCIA", "RENUNCIAR", "RENUNCIOU"]):
            return category, "RENOUNCED"
        if any(
            term in normalized
            for term in [
                "ENCERRADA",
                "ENCERRADO",
                "ENCERRAMENTO",
                "FINALIZADA",
                "FINALIZADO",
                "CESSADA",
                "CESSADO",
                "CESSACAO",
                "EXTINTA",
                "EXTINTO",
                "EXTINCAO",
                "TERMINO",
                "PERDA DA QUALIDADE DE DEPENDENTE",
            ]
        ):
            return category, "ENDED"
        if any(term in normalized for term in ["PRORROGADA", "PRORROGADO", "EXTENSAO"]):
            return category, "EXTENDED"
        if any(term in normalized for term in ["ALTERADA", "ALTERADO", "MODIFICADA", "MODIFICADO"]):
            return category, "MODIFIED"
        if any(term in normalized for term in ["REVISAO", "REVISAR", "REVISADA", "REVISADO"]):
            return category, "REVISED"
        if any(term in normalized for term in ["TRANSFORMAR A APOSENTADORIA", "TRANSFORMACAO DA APOSENTADORIA"]):
            return category, "TRANSFORMED"
        if any(term in normalized for term in ["RETIFICAR", "RETIFICACAO", "RETIFICADA", "RETIFICADO"]):
            return category, "RECTIFIED"
        if any(term in normalized for term in ["REAJUSTAR", "REAJUSTE", "REAJUSTADA", "REAJUSTADO"]):
            return category, "ADJUSTED"
        if any(term in normalized for term in ["A PEDIDO", "SOLICITADA", "SOLICITADO", "REQUERIDA", "REQUERIDO", "PEDIDO DE"]):
            return category, "REQUESTED"
        if any(term in normalized for term in ["CONCEDER", "CONCEDE", "CONCEDIDA", "CONCEDIDO", "DEFERIDA", "DEFERIDO"]):
            return category, "GRANTED"
        if any(term in normalized for term in ["INFORMACAO", "INFORMATIVO"]):
            return category, "INFORMATIONAL"
        return category, "UNKNOWN"
