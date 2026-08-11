from app.utils.text_normalization import normalize_text


class ClassificationService:
    def classify(self, text: str) -> str:
        normalized = normalize_text(text)

        if any(term in normalized for term in ["EXONERACAO", "EXONERAR", "EXONERADO", "A PEDIDO"]):
            return "DISMISSAL"
        if any(term in normalized for term in ["VACANCIA", "DECLARAR VAGO", "DECLARAR VACANCIA"]):
            return "VACANCY"
        if any(term in normalized for term in ["APOSENTADORIA", "CONCESSAO DE APOSENTADORIA"]):
            return "RETIREMENT"
        if any(term in normalized for term in ["PENSAO", "PENSIONISTA", "BENEFICIO DE PENSAO"]):
            return "PENSION"
        if any(term in normalized for term in ["CESSAO", "CEDIDO", "COLOCAR A DISPOSICAO", "REQUISICAO", "REQUISITADO", "LOTACAO", "RELOTACAO"]):
            return "CESSION"
        if any(term in normalized for term in ["LICENCA", "AFASTAMENTO", "INTERESSE PARTICULAR", "SEM REMUNERACAO"]):
            return "RELEVANT_LEAVE"
        if any(term in normalized for term in ["MUNICIPAL", "ESTADO", "NOMEACAO", "DESIGNACAO"]):
            return "MUNICIPAL_TO_STATE"
        return "UNKNOWN"

    def classify_with_effect(self, text: str) -> tuple[str, str]:
        category = self.classify(text)
        normalized = normalize_text(text)

        if any(term in normalized for term in ["REVOGADA", "REVOGADO", "CANCELADA", "CANCELADO"]):
            return category, "REVOKED"
        if any(term in normalized for term in ["CONCEDIDA", "CONCEDIDO", "DEFERIDA", "DEFERIDO"]):
            return category, "GRANTED"
        if any(term in normalized for term in ["SOLICITADA", "SOLICITADO", "PEDIDO"]):
            return category, "REQUESTED"
        if any(term in normalized for term in ["NEGADA", "NEGADO", "INDEFERIDA", "INDEFERIDO"]):
            return category, "DENIED"
        if any(term in normalized for term in ["PRORROGADA", "PRORROGADO", "EXTENSAO"]):
            return category, "EXTENDED"
        if any(term in normalized for term in ["ENCERRADA", "ENCERRADO", "FINALIZADA", "FINALIZADO"]):
            return category, "ENDED"
        if any(term in normalized for term in ["ALTERADA", "ALTERADO", "MODIFICADA", "MODIFICADO"]):
            return category, "MODIFIED"
        if any(term in normalized for term in ["INFORMACAO", "INFORMATIVO"]):
            return category, "INFORMATIONAL"
        return category, "UNKNOWN"
