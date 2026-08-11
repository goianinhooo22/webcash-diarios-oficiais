from app.ai.base import AIProvider


class DisabledProvider(AIProvider):
    def analyze(self, text: str) -> dict[str, object]:
        return {
            "person_name": None,
            "registration": None,
            "agency": None,
            "act_type": None,
            "act_number": None,
            "position": None,
            "summary": None,
            "effective_status": None,
            "confidence": 0.0,
            "ambiguities": ["AI disabled"],
        }
