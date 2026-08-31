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
    )
    return any(re.search(pattern, normalized) for pattern in patterns)


def _is_pension_event(normalized: str) -> bool:
    if any(
        _contains_exact(normalized, term)
        for term in ("PENSAO", "PENSIONISTA", "PENSIONISTAS")
    ):
        return True

    dependent_end_patterns = (
        r"\bPERDA\s+DA\s+QUALIDADE\s+DE\s+DEPENDENTE\b",
        r"\bCESSA\w*\s+(?:A\s+)?COTA\s+(?:POR|DO)\s+DEPENDENTE\b",
        r"\bEXTING\w*\s+(?:A\s+)?COTA\s+(?:POR|DO)\s+DEPENDENTE\b",
        r"\bPENSIONISTA\s+TEMPORARI[OA]\b",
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
    patterns = (
        r"\bSUSPEND(?:ER|E|A|IDO|IDA)\b.{0,180}\b(?:SERVIDOR(?:A)?|PAGAMENTO|BENEFICIO|PROVENTO|APOSENTADORIA|PENSAO)\b",
        r"\bSUSPENSAO\b.{0,180}\b(?:DO\s+PAGAMENTO|DE\s+PAGAMENTO|DO\s+BENEFICIO|DA\s+APOSENTADORIA|DA\s+PENSAO|DO\s+SERVIDOR|DA\s+SERVIDORA)\b",
        r"\bPENALIDADE\s+DE\s+SUSPENSAO\b",
        r"\bFICA\s+SUSPENS[OA]\b.{0,180}\b(?:PAGAMENTO|BENEFICIO|PROVENTO|APOSENTADORIA|PENSAO)\b",
    )
    if any(re.search(pattern, normalized) for pattern in patterns):
        return True
    return False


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
            "RETIREMENT",
            "PENSION",
            "RELEVANT_LEAVE",
            "CESSION",
            "MUNICIPAL_TO_STATE",
            "POSSIBLE_INTERGOVERNMENTAL_MOVEMENT",
            "FUNCTION_DISPENSATION",
            "DESIGNATION",
            "EXCLUSION",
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
        if _is_retirement_act(normalized):
            return "RETIREMENT"
        if _is_pension_event(normalized):
            return "PENSION"
        if _is_direct_death_event(normalized):
            return "DEATH"
        if any(term in normalized for term in ["VACANCIA", "DECLARAR VAGO", "DECLARAR VACANCIA", "CARGO VAGO", "FICA VAGO"]):
            return "VACANCY"
        if _is_suspension_event(normalized):
            return "SUSPENSION"
        if _relevant_leave_reason(normalized) is not None:
            return "RELEVANT_LEAVE"

        movement_actions = [
            "CESSAO",
            "CEDIDO",
            "CEDIDA",
            "REQUISICAO",
            "REQUISITADO",
            "REQUISITADA",
            "A DISPOSICAO",
            "TRANSFERENCIA",
            "TRANSFERIDO",
            "TRANSFERIDA",
        ]
        municipality_signals = ["MUNICIPIO", "MUNICIPAL", "PREFEITURA"]

        has_movement_action = any(_contains_exact(normalized, term) for term in movement_actions)
        has_state_target = _movement_targets_state(normalized)
        has_municipality_context = any(term in normalized for term in municipality_signals)

        if has_movement_action and has_state_target and has_municipality_context:
            return "MUNICIPAL_TO_STATE"
        if has_movement_action and has_state_target:
            return "POSSIBLE_INTERGOVERNMENTAL_MOVEMENT"

        if any(_contains_exact(normalized, term) for term in ["REQUISICAO", "REQUISITADO", "REQUISITADA"]):
            return "REQUISITION"
        if any(
            _contains_exact(normalized, term)
            for term in ["CESSAO", "CEDIDO", "CEDIDA", "COLOCAR A DISPOSICAO", "A DISPOSICAO DE"]
        ):
            return "CESSION"

        if _is_function_dispensation(normalized):
            return "FUNCTION_DISPENSATION"
        if _is_designation(normalized):
            return "DESIGNATION"
        if _is_exclusion_event(normalized):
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

    def is_retirement_act(self, text: str) -> bool:
        return _is_retirement_act(_normalize_for_classification(text))

    def classify_relevant_leave_reason(self, text: str) -> str | None:
        return _relevant_leave_reason(_normalize_for_classification(text))

    def is_relevant(self, category: str) -> bool:
        return category in self.RELEVANT_CATEGORIES

    def classify_with_effect(self, text: str) -> tuple[str, str]:
        category = self.classify(text)
        normalized = _normalize_for_classification(text)

        if any(term in normalized for term in ["REVOGADA", "REVOGADO"]):
            return category, "REVOKED"
        if any(term in normalized for term in ["CANCELADA", "CANCELADO"]):
            return category, "CANCELLED"
        if any(term in normalized for term in ["NEGADA", "NEGADO", "INDEFERIDA", "INDEFERIDO"]):
            return category, "DENIED"
        if category == "SUSPENSION" or any(
            term in normalized for term in ["SUSPENSA", "SUSPENSO", "SUSPENSAO", "SUSPENDER"]
        ):
            return category, "SUSPENDED"
        if any(
            term in normalized
            for term in [
                "RESTABELECIDA",
                "RESTABELECIDO",
                "RESTABELECIMENTO",
                "REATIVADA",
                "REATIVADO",
                "REATIVACAO",
            ]
        ):
            return category, "RESTORED"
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
        if any(term in normalized for term in ["A PEDIDO", "SOLICITADA", "SOLICITADO", "REQUERIDA", "REQUERIDO", "PEDIDO DE"]):
            return category, "REQUESTED"
        if any(term in normalized for term in ["CONCEDIDA", "CONCEDIDO", "DEFERIDA", "DEFERIDO"]):
            return category, "GRANTED"
        if category == "RETIREMENT" and _is_retirement_act(normalized):
            return category, "GRANTED"
        if any(term in normalized for term in ["INFORMACAO", "INFORMATIVO"]):
            return category, "INFORMATIONAL"
        return category, "UNKNOWN"
