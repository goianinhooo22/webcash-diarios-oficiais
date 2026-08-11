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
        if any(term in normalized for term in ["DEMITIR", "DEMITIDO", "DEMITIDA", "DEMISSAO"]):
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
        state_targets = [
            "AO ESTADO",
            "DO ESTADO",
            "ESTADO DO TOCANTINS",
            "GOVERNO DO ESTADO",
            "SECRETARIA DE ESTADO",
            "PODER EXECUTIVO ESTADUAL",
        ]
        municipality_signals = ["MUNICIPIO", "MUNICIPAL", "PREFEITURA"]

        has_movement_action = any(term in normalized for term in movement_actions)
        has_state_target = any(term in normalized for term in state_targets)
        has_municipality_context = any(term in normalized for term in municipality_signals)

        if has_movement_action and has_state_target and has_municipality_context:
            return "MUNICIPAL_TO_STATE"
        if has_movement_action and has_state_target:
            return "POSSIBLE_INTERGOVERNMENTAL_MOVEMENT"

        if any(term in normalized for term in ["REQUISICAO", "REQUISITADO", "REQUISITADA"]):
            return "REQUISITION"
        if any(term in normalized for term in ["CESSAO", "CEDIDO", "CEDIDA", "COLOCAR A DISPOSICAO", "A DISPOSICAO DE"]):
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
