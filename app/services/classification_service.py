from __future__ import annotations

import re

from app.utils.text_normalization import normalize_text


_SPACED_WORD_RE = re.compile(r"(?<![A-Z0-9])(?:[A-Z]\s+){3,}[A-Z](?![A-Z0-9])")


def _normalize_for_classification(text: str) -> str:
    """Normaliza texto e recompõe palavras diagramadas com letras espaçadas.

    Alguns Diários Oficiais publicam o verbo principal do ato como
    ``E X O N E R A R`` ou ``A P O S E N T A R``. A extração do PDF preserva
    esses espaços, então o classificador precisa reconstruir apenas sequências
    longas de letras isoladas. A normalização de nomes não é alterada.
    """
    normalized = normalize_text(text)

    def collapse(match: re.Match[str]) -> str:
        return re.sub(r"\s+", "", match.group(0))

    return _SPACED_WORD_RE.sub(collapse, normalized)


def _contains_exact(normalized: str, term: str) -> bool:
    """Procura palavra/frase sem aceitar substrings acidentais.

    Exemplo importante: ``CESSAO`` não pode casar dentro de ``CONCESSAO``.
    """
    return bool(
        re.search(
            rf"(?<![A-Z0-9]){re.escape(term)}(?![A-Z0-9])",
            normalized,
        )
    )


def _is_dismissal_act(normalized: str) -> bool:
    if any(_contains_exact(normalized, term) for term in ("DEMITIR", "DEMITIDO", "DEMITIDA")):
        return True

    # Expressões fortes de aplicação efetiva da penalidade continuam valendo.
    strong_patterns = (
        r"\bPENA\s+DE\s+DEMISSAO\b",
        r"\bPENALIDADE\s+DE\s+DEMISSAO\b",
        r"\bDISPOE\s+SOBRE\s+(?:A\s+)?DEMISSAO\b",
        r"\bDEMISSAO\s+(?:DO|DA|DE)\s+SERVIDOR(?:A)?\b",
    )
    if any(re.search(pattern, normalized) for pattern in strong_patterns):
        return True

    # "Demissão" também aparece em fundamentos, hipóteses, prescrições e
    # negativas. Esses contextos não representam um ato de desligamento.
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

    action_patterns = (
        r"\b(?:APLICAR|APLICA|APLICADA|APLICADO|DECRETA|DETERMINA|RESOLVE)\b.{0,120}\bDEMISSAO\b",
    )
    return any(re.search(pattern, normalized) for pattern in action_patterns)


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

    # Só aceitamos alvo estadual depois da ação de movimentação. Assim, um
    # cabeçalho genérico como "Município de Gurupi, Estado do Tocantins" não
    # serve como destino. Se a própria frase informa destino municipal, também
    # bloqueamos a promoção para MUNICIPAL_TO_STATE.
    for action in movement_actions:
        action_regex = re.compile(
            rf"(?<![A-Z0-9]){re.escape(action)}(?![A-Z0-9])"
        )
        for match in action_regex.finditer(normalized):
            trailing = normalized[match.end() : match.end() + 360]
            destination_window = trailing[:260]
            if any(
                re.search(pattern, destination_window)
                for pattern in municipal_destination_patterns
            ):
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
            "RETIREMENT",
            "PENSION",
            "RELEVANT_LEAVE",
            "MUNICIPAL_TO_STATE",
            "POSSIBLE_INTERGOVERNMENTAL_MOVEMENT",
        }
    )

    def classify(self, text: str) -> str:
        normalized = _normalize_for_classification(text)

        if any(term in normalized for term in ["EXONERACAO", "EXONERAR", "EXONERADO", "EXONERADA"]):
            return "EXONERATION"
        if _is_dismissal_act(normalized):
            return "DISMISSAL"
        if any(term in normalized for term in ["DESLIGAMENTO", "DESLIGAR", "DESLIGADO", "DESLIGADA"]):
            return "SEPARATION"
        if any(term in normalized for term in ["VACANCIA", "DECLARAR VAGO", "DECLARAR VACANCIA", "CARGO VAGO", "FICA VAGO"]):
            return "VACANCY"
        if any(term in normalized for term in ["APOSENTADORIA", "CONCESSAO DE APOSENTADORIA", "APOSENTADO", "APOSENTADA", "APOSENTAR"]):
            return "RETIREMENT"
        if any(term in normalized for term in ["PENSAO", "PENSIONISTA", "BENEFICIO DE PENSAO"]):
            return "PENSION"
        if any(term in normalized for term in ["LICENCA", "AFASTAMENTO", "INTERESSE PARTICULAR", "SEM REMUNERACAO"]):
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
        if any(term in normalized for term in ["PRORROGADA", "PRORROGADO", "EXTENSAO"]):
            return category, "EXTENDED"
        if any(term in normalized for term in ["ENCERRADA", "ENCERRADO", "FINALIZADA", "FINALIZADO"]):
            return category, "ENDED"
        if any(term in normalized for term in ["ALTERADA", "ALTERADO", "MODIFICADA", "MODIFICADO"]):
            return category, "MODIFIED"
        if any(term in normalized for term in ["A PEDIDO", "SOLICITADA", "SOLICITADO", "REQUERIDA", "REQUERIDO", "PEDIDO DE"]):
            return category, "REQUESTED"
        if any(term in normalized for term in ["CONCEDIDA", "CONCEDIDO", "DEFERIDA", "DEFERIDO"]):
            return category, "GRANTED"
        if any(term in normalized for term in ["INFORMACAO", "INFORMATIVO"]):
            return category, "INFORMATIONAL"
        return category, "UNKNOWN"
