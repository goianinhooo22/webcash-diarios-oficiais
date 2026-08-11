from datetime import datetime
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.database.models.evidence import Evidence
from app.database.models.search import Search
from app.database.models.search_person import SearchPerson
from app.database.models.search_result import SearchResult
from app.database.models.search_source import SearchSource
from app.database.session import SessionLocal
from app.utils.names import normalize_name


class SearchRepository:
    def __init__(self, session: Any | None = None) -> None:
        self._session: Session = session or SessionLocal()

    def create_search(
        self,
        names: list[str],
        start_date: datetime,
        end_date: datetime,
        source_codes: list[str],
    ) -> Search:
        search_id = f"search-{uuid4().hex}"
        search = Search(
            id=search_id,
            start_date=start_date,
            end_date=end_date,
            created_at=datetime.now(),
            updated_at=datetime.now(),
            status="PENDING",
            total_sources=len(source_codes),
            total_editions=0,
            total_results=0,
            progress_percentage=0,
        )
        self._session.add(search)

        for index, name in enumerate(names, start=1):
            person = SearchPerson(
                id=f"{search_id}-person-{index}",
                search_id=search_id,
                name=name,
                normalized_name=normalize_name(name),
            )
            self._session.add(person)

        for source_code in source_codes:
            source = SearchSource(
                id=f"{search_id}-source-{source_code}",
                search_id=search_id,
                source_id=source_code,
                selected="true",
            )
            self._session.add(source)

        self._session.commit()
        return search

    def list_searches(self) -> list[Search]:
        return self._session.query(Search).order_by(Search.created_at.desc()).all()

    def get_search(self, search_id: str) -> Search | None:
        return self._session.get(Search, search_id)

    def get_person(self, search_id: str, person_name: str) -> SearchPerson | None:
        normalized = normalize_name(person_name)
        return (
            self._session.query(SearchPerson)
            .filter(
                SearchPerson.search_id == search_id,
                SearchPerson.normalized_name == normalized,
            )
            .one_or_none()
        )

    def save_result(
        self,
        *,
        search_id: str,
        person_name: str,
        source_code: str,
        original_name: str,
        found_name: str,
        normalized_found_name: str,
        match_type: str,
        similarity: float,
        category: str,
        act_effect: str,
        publication_date: Any,
        page: str,
        excerpt: str,
        original_url: str,
        edition_id: str | None,
        publication_id: str | None,
    ) -> SearchResult:
        search_person = self.get_person(search_id, person_name)
        if search_person is None:
            raise ValueError(f"Person {person_name!r} not found in search {search_id}")

        result = SearchResult(
            id=f"result-{uuid4().hex}",
            search_id=search_id,
            person_id=search_person.id,
            source_id=source_code,
            edition_id=edition_id,
            publication_id=publication_id,
            original_name=original_name,
            found_name=found_name,
            normalized_found_name=normalized_found_name,
            match_type=match_type,
            similarity=similarity,
            category=category,
            act_effect=act_effect,
            ai_category=None,
            ai_confidence=None,
            publication_date=publication_date,
            page=page,
            excerpt=excerpt,
            original_url=original_url,
            reviewed="false",
            review_status="PENDING_REVIEW",
            created_at=datetime.now(),
        )
        self._session.add(result)
        self._session.flush()
        return result

    def save_evidence(
        self,
        *,
        result_id: str,
        edition: str,
        source: str,
        page: str,
        excerpt: str,
        original_url: str,
        file_hash: str | None,
    ) -> Evidence:
        evidence = Evidence(
            id=f"evidence-{uuid4().hex}",
            result_id=result_id,
            edition=edition,
            source=source,
            page=page,
            excerpt=excerpt,
            original_url=original_url,
            file_hash=file_hash,
            captured_at=datetime.now(),
        )
        self._session.add(evidence)
        return evidence

    def update_search(self, search_id: str, **kwargs: Any) -> Search:
        search = self.get_search(search_id)
        if search is None:
            raise ValueError(f"Search {search_id} not found")

        for key, value in kwargs.items():
            setattr(search, key, value)
        search.updated_at = datetime.now()
        self._session.commit()
        return search

    def get_person_timeline(self, person_id: str) -> list[dict[str, Any]]:
        results = (
            self._session.query(SearchResult)
            .filter(SearchResult.person_id == person_id)
            .order_by(SearchResult.publication_date.asc(), SearchResult.created_at.asc())
            .all()
        )
        return [
            {
                "person_id": person_id,
                "source_id": result.source_id,
                "category": result.category,
                "act_effect": result.act_effect,
                "excerpt": result.excerpt,
                "publication_date": result.publication_date,
                "original_url": result.original_url,
                "created_at": result.created_at,
            }
            for result in results
        ]
