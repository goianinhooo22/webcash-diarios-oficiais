from app.utils.text_normalization import normalize_text


class ClassificationService:
    def classify(self, text: str) -> str:
        normalized = normalize_text(text)

        if any(term in normalized for term in ["EXONERACAO", "EXONERAR", "EXONERADO", "EXONERADA"]):
            return "EXONERATION"
        if any(term in normalized for term in ["DEMITIR", "DEMITIDO", "DEMITIDA", "DEMISSAO"]):
            return "DISMISSAL"
        if any(term in normalized for term in ["VACANCIA", "DECLARAR VAGO", "DECLARAR VACANCIA", "CARGO VAGO"]):
            return "VACANCY"
        if any(term in normalized for term in ["APOSENTADORIA", "CONCESSAO DE APOSENTADORIA", "APOSENTADO", "APOSENTADA"]):
            return "RETIREMENT"
        if any(term in normalized for term in ["PENSAO", "PENSIONISTA", "BENEFICIO DE PENSAO"]):
            return "PENSION"
        if any(term in normalized for term in ["REQUISICAO", "REQUISITADO", "REQUISITADA"]):
            return "REQUISITION"
        if any(term in normalized for term in ["CESSAO", "CEDIDO", "CEDIDA", "COLOCAR A DISPOSICAO", "A DISPOSICAO DE"]):
            return "CESSION"
        if any(term in normalized for term in ["LICENCA", "AFASTAMENTO", "INTERESSE PARTICULAR", "SEM REMUNERACAO"]):
            return "RELEVANT_LEAVE"

        movement_signals = [
            "MUNICIPIO PARA O ESTADO",
            "MUNICIPAL PARA O ESTADO",
            "DO MUNICIPIO AO ESTADO",
            "CEDIDO AO ESTADO",
            "CEDIDA AO ESTADO",
            "A DISPOSICAO DO ESTADO",
        ]
        if any(term in normalized for term in movement_signals):
            return "MUNICIPAL_TO_STATE"

        if "MUNICIP" in normalized and "ESTADO" in normalized and any(
            term in normalized for term in ["CESSAO", "CEDIDO", "CEDIDA", "REQUISICAO", "REQUISITADO", "REQUISITADA"]
        ):
            return "POSSIBLE_INTERGOVERNMENTAL_MOVEMENT"

        return "UNKNOWN"

    def classify_with_effect(self, text: str) -> tuple[str, str]:
        category = self.classify(text)
        normalized = normalize_text(text)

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
        if any(term in normalized for term in ["SOLICITADA", "SOLICITADO", "REQUERIDA", "REQUERIDO", "PEDIDO DE"]):
            return category, "REQUESTED"
        if any(term in normalized for term in ["CONCEDIDA", "CONCEDIDO", "DEFERIDA", "DEFERIDO"]):
            return category, "GRANTED"
        if any(term in normalized for term in ["INFORMACAO", "INFORMATIVO"]):
            return category, "INFORMATIONAL"
        return category, "UNKNOWN"
