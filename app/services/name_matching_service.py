from app.utils.names import normalize_name

try:
    from rapidfuzz import fuzz
except ImportError:  # pragma: no cover - optional dependency fallback
    fuzz = None


class NameMatchingService:
    def __init__(self, fuzzy_threshold: float = 0.85) -> None:
        self.fuzzy_threshold = fuzzy_threshold

    def match(self, searched_name: str, candidate_name: str) -> tuple[str, float]:
        searched_raw = (searched_name or "").strip()
        candidate_raw = (candidate_name or "").strip()

        if not searched_raw or not candidate_raw:
            return "NO_MATCH", 0.0

        if searched_raw == candidate_raw:
            return "EXACT", 1.0

        normalized_searched = normalize_name(searched_raw)
        normalized_candidate = normalize_name(candidate_raw)

        if normalized_searched == normalized_candidate:
            return "NORMALIZED", 1.0

        if not normalized_searched or not normalized_candidate:
            return "NO_MATCH", 0.0

        if fuzz is None:
            return "NO_MATCH", 0.0

        similarity = fuzz.ratio(normalized_searched, normalized_candidate) / 100.0
        similarity = round(similarity, 4)
        if similarity >= self.fuzzy_threshold:
            return "FUZZY", similarity

        return "NO_MATCH", similarity
