from __future__ import annotations

from dataclasses import dataclass
import re

from app.services.classification_service import ClassificationService
from app.utils.names import normalize_name


_RETIREMENT_SIGNAL = re.compile(
    r"\bAPOSENT(?:AR|ADORIA|ADO|ADA|ADOS|ADAS)\b|"
    r"(?<![A-Z])A\s+P\s+O\s+S\s+E\s+N\s+T\s+A\s+R(?![A-Z])",
    flags=re.IGNORECASE,
)
_NAME_WORD = r"(?:[A-ZÁÀÂÃÉÈÊÍÌÎÓÒÔÕÚÙÛÇ][A-ZÁÀÂÃÉÈÊÍÌÎÓÒÔÕÚÙÛÇ'’-]+|[A-ZÁÀÂÃÉÈÊÍÌÎÓÒÔÕÚÙÛÇ][a-záàâãéèêíìîóòôõúùûç'’-]+)"
_NAME_PARTICLE = r"(?:d[aeo]s?|e)"
_NAME_EXPRESSION = rf"{_NAME_WORD}(?:\s+(?:{_NAME_PARTICLE}|{_NAME_WORD})){{1,9}}"
_NAME_PATTERNS = (
    re.compile(
        rf"\b(?:SERVIDOR|SERVIDORA|SEGURADO|SEGURADA|BENEFICIARIO|BENEFICIARIA)\s+"
        rf"(?P<name>{_NAME_EXPRESSION})",
        flags=re.IGNORECASE,
    ),
    re.compile(
        rf"\bEM\s+FAVOR\s+DE\s+(?P<name>{_NAME_EXPRESSION})",
        flags=re.IGNORECASE,
    ),
    re.compile(
        rf"\bAPOSENTAR\s+(?:(?:O|A|AO|À|À)\s+)?(?P<name>{_NAME_EXPRESSION})",
        flags=re.IGNORECASE,
    ),
    re.compile(
        rf"\bFICA\s+APOSENTAD[OA]\s+(?:(?:O|A)\s+)?(?P<name>{_NAME_EXPRESSION})",
        flags=re.IGNORECASE,
    ),
)

_LEADING_WORDS = {"A", "AO", "O", "SERVIDOR", "SERVIDORA", "SEGURADO", "SEGURADA"}
_STOP_WORDS = {
    "ART",
    "ARTIGO",
    "APOSENTADORIA",
    "APOSENTAR",
    "BENEFICIO",
    "CARGO",
    "CPF",
    "DECRETO",
    "ESTADO",
    "INSTITUTO",
    "MATRICULA",
    "MUNICIPIO",
    "NA",
    "NO",
    "PORTARIA",
    "PREFEITURA",
    "PROCESSO",
    "PROVENTOS",
    "PUBLICA",
    "PUBLICO",
    "RESOLVE",
    "SECRETARIA",
}
_REJECT_WORDS = {
    "CONCEDER",
    "CONTRIBUICAO",
    "IDADE",
    "INVALIDEZ",
    "VOLUNTARIA",
    "VOLUNTARIO",
}
_ACCEPTED_EFFECTS = {"GRANTED", "REQUESTED", "UNKNOWN"}


@dataclass(frozen=True)
class RetirementAct:
    name: str
    excerpt: str
    act_effect: str


class RetirementActExtractor:
    """Extract conservatively identified retirees from official publication text."""

    def __init__(self, classification: ClassificationService | None = None) -> None:
        self._classification = classification or ClassificationService()

    def extract(self, text: str) -> list[RetirementAct]:
        lines = [" ".join(line.split()) for line in str(text or "").splitlines() if line.strip()]
        if not lines:
            return []

        normalized_text = "\n".join(lines)
        signals = list(_RETIREMENT_SIGNAL.finditer(normalized_text))

        acts: list[RetirementAct] = []
        seen: set[tuple[str, str]] = set()
        for index, signal in enumerate(signals):
            start = max(0, signal.start() - 600)
            end = min(len(normalized_text), signal.end() + 1400)
            if index > 0:
                previous = signals[index - 1]
                start = max(start, (previous.end() + signal.start()) // 2)
            if index + 1 < len(signals):
                following = signals[index + 1]
                end = min(end, (signal.end() + following.start()) // 2)

            excerpt = normalized_text[start:end].strip()[:2500]
            if not self._classification.is_retirement_act(excerpt):
                continue

            category, effect = self._classification.classify_with_effect(excerpt)
            if category != "RETIREMENT" or effect not in _ACCEPTED_EFFECTS:
                continue

            local_signal = _RETIREMENT_SIGNAL.search(excerpt)
            name = self._extract_closest_name(
                excerpt,
                local_signal.start() if local_signal else 0,
            )
            if not name:
                continue

            key = (normalize_name(name), normalize_name(excerpt)[:500])
            if key in seen:
                continue
            seen.add(key)
            acts.append(RetirementAct(name=name, excerpt=excerpt, act_effect=effect))
        return acts

    @classmethod
    def _extract_closest_name(cls, excerpt: str, signal_position: int) -> str | None:
        candidates: list[tuple[int, str]] = []
        for pattern in _NAME_PATTERNS:
            for match in pattern.finditer(excerpt):
                clean_name = cls._clean_name(match.group("name"))
                if clean_name:
                    distance = abs(match.start("name") - signal_position)
                    candidates.append((distance, clean_name))
        if not candidates:
            return None
        candidates.sort(key=lambda item: (item[0], len(item[1].split())))
        return candidates[0][1]

    @staticmethod
    def _clean_name(candidate: str) -> str | None:
        tokens = [token.strip(" ,.;:()[]{}") for token in candidate.split()]
        while tokens and normalize_name(tokens[0]) in _LEADING_WORDS:
            tokens.pop(0)

        clean_tokens: list[str] = []
        for token in tokens:
            normalized = normalize_name(token)
            if normalized in _STOP_WORDS:
                break
            clean_tokens.append(token)

        normalized_tokens = [normalize_name(token) for token in clean_tokens]
        if not 2 <= len(clean_tokens) <= 8:
            return None
        if any(token in _REJECT_WORDS for token in normalized_tokens):
            return None
        content_tokens = [
            token for token in normalized_tokens if token not in {"DE", "DA", "DO", "DAS", "DOS", "E"}
        ]
        if len(content_tokens) < 2:
            return None
        return " ".join(clean_tokens)
