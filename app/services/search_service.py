from datetime import date, datetime
from typing import Any

from app.adapters.registry import get_adapter, get_enabled_adapter_codes
from app.database.repositories.search_repository import SearchRepository
from app.services.classification_service import ClassificationService
from app.services.name_matching_service import NameMatchingService
from app.utils.names import normalize_name


class SearchService:
    def __init__(self, repository: Any | None = None) -> None:
        self._repository = repository or SearchRepository()
        self._name_matching = NameMatchingService()
        self._classification = ClassificationService()

    def create_search(self, payload: Any, run_processing: bool = False) -> Any:
        names = self._extract_names(payload)
        if not names:
            raise ValueError("At least one name is required")

        sources = self._extract_sources(payload)
        allowed_sources = get_enabled_adapter_codes()
        invalid_sources = [source for source in sources if source not in allowed_sources]
        if invalid_sources:
            raise ValueError(f"Invalid sources: {', '.join(invalid_sources)}")

        start_date = self._parse_date(getattr(payload, "start_date", None))
        end_date = self._parse_date(getattr(payload, "end_date", None))
        if start_date > end_date:
            raise ValueError("start_date must not be after end_date")

        search = self._repository.create_search(
            names=names,
            start_date=start_date,
            end_date=end_date,
            source_codes=sources,
        )

        if run_processing:
            self._execute_search(search, names, sources, start_date, end_date)

        return search

    def list_searches(self) -> list[Any]:
        return self._repository.list_searches()

    def get_person_timeline(self, person_id: str) -> list[dict[str, Any]]:
        return self._repository.get_person_timeline(person_id)

    def _extract_names(self, payload: Any) -> list[str]:
        if payload is None:
            return []

        if isinstance(payload, dict):
            if payload.get("persons"):
                return [self._extract_name(person) for person in payload["persons"]]
            if payload.get("names"):
                return payload["names"]
            return []

        if hasattr(payload, "model_dump"):
            payload_dict = payload.model_dump()
            return self._extract_names(payload_dict)

        persons = getattr(payload, "persons", None)
        if persons:
            return [self._extract_name(person) for person in persons]

        names = getattr(payload, "names", None)
        if names:
            return [str(name) for name in names]

        return []

    def _extract_sources(self, payload: Any) -> list[str]:
        if payload is None:
            return get_enabled_adapter_codes()

        if isinstance(payload, dict):
            if payload.get("sources"):
                return payload["sources"]
            return get_enabled_adapter_codes()

        if hasattr(payload, "model_dump"):
            payload_dict = payload.model_dump()
            return self._extract_sources(payload_dict)

        sources = getattr(payload, "sources", None)
        if sources:
            return list(sources)
        return get_enabled_adapter_codes()

    @staticmethod
    def _extract_name(person: Any) -> str:
        if isinstance(person, str):
            return person
        if isinstance(person, dict):
            return str(person.get("name") or "")
        name = getattr(person, "name", None)
        return str(name or "")

    def _execute_search(self, search: Any, names: list[str], sources: list[str], start_date: datetime, end_date: datetime) -> None:
        total_results = 0
        for name in names:
            for source_code in sources:
                adapter = get_adapter(source_code)
                try:
                    raw_results = adapter.search_remote(name, start_date.strftime("%d/%m/%Y"), end_date.strftime("%d/%m/%Y"))
                except Exception:
                    raw_results = []

                for raw_result in raw_results:
                    match_type, similarity = self._name_matching.match(name, str(raw_result.get("found_name") or raw_result.get("edition_number") or name))
                    category, act_effect = self._classification.classify_with_effect(str(raw_result.get("excerpt") or raw_result.get("edition_number") or name))
                    normalized_found_name = normalize_name(str(raw_result.get("found_name") or name))
                    result = self._repository.save_result(
                        search_id=search.id,
                        person_name=name,
                        source_code=source_code,
                        original_name=name,
                        found_name=str(raw_result.get("found_name") or name),
                        normalized_found_name=normalized_found_name,
                        match_type=match_type,
                        similarity=similarity,
                        category=category,
                        act_effect=act_effect,
                        publication_date=raw_result.get("publication_date"),
                        page=str(raw_result.get("page") or ""),
                        excerpt=str(raw_result.get("excerpt") or ""),
                        original_url=str(raw_result.get("original_url") or ""),
                        edition_id=str(raw_result.get("edition_id") or ""),
                        publication_id=str(raw_result.get("edition_id") or ""),
                    )
                    total_results += 1
                    if result and getattr(result, "id", None):
                        self._repository.save_evidence(
                            result_id=result.id,
                            edition=str(raw_result.get("edition_number") or ""),
                            source=source_code,
                            page=str(raw_result.get("page") or ""),
                            excerpt=str(raw_result.get("excerpt") or ""),
                            original_url=str(raw_result.get("original_url") or ""),
                            file_hash=None,
                        )

        progress_percentage = min(100, int((total_results / max(1, len(names) * len(sources))) * 100))
        self._repository.update_search(search.id, status="COMPLETED", total_results=total_results, progress_percentage=progress_percentage)

    @staticmethod
    def _parse_date(value: Any) -> datetime:
        if isinstance(value, datetime):
            return value
        if isinstance(value, date):
            return datetime(value.year, value.month, value.day)
        if isinstance(value, str):
            return datetime.fromisoformat(value)
        raise ValueError("Invalid date value")
