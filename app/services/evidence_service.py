class EvidenceService:
    def __init__(self) -> None:
        self.evidence: list[dict[str, object]] = []

    def add_evidence(self, evidence: dict[str, object]) -> dict[str, object]:
        self.evidence.append(evidence)
        return evidence
