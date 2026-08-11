from app.utils.names import normalize_name

try:
    from rapidfuzz import fuzz
except ImportError:  # pragma: no cover - optional dependency fallback
    fuzz = None


class NameMatchingService:
    def match(self, searched_name: str, candidate_name: str) -> tuple[str, float]:
        normalized_searched = normalize_name(searched_name)
        normalized_candidate = normalize_name(candidate_name)

        if normalized_searched == normalized_candidate:
            return "EXACT", 1.0

        if normalized_searched and normalized_candidate:
            if normalized_searched in normalized_candidate or normalized_candidate in normalized_searched:
                return "NORMALIZED", 0.95

        if fuzz is not None:
            similarity = fuzz.ratio(normalized_searched, normalized_candidate) / 100.0
            if similarity >= 0.8:
                return "FUZZY", round(similarity, 2)

        return "FUZZY", 0.72
