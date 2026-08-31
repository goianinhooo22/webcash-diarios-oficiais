import hashlib
from datetime import datetime
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.database.models.edition import Edition
from app.database.models.evidence import Evidence
from app.database.models.publication import Publication
from app.database.models.search import Search
from app.database.models.search_person import SearchPerson
from app.database.models.search_result import SearchResult
from app.database.models.search_source import SearchSource
from app.database.models.source import Source
from app.database.session import SessionLocal
from app.utils.names import normalize_name
from app.utils.text_normalization import normalize_text


_EFFECT_PRIORITY = {
    "UNKNOWN": 0,
    "INFORMATIONAL": 1,
    "MODIFIED": 2,
    "EXTENDED": 3,
    "ENDED": 4,
    "DENIED": 5,
    "CANCELLED": 6,
    "REVOKED": 7,
    "GRANTED": 8,
    "REQUESTED": 9,
}


class SearchRepository:
    def __init__(self, session: Any | None = None) -> None:
        self._owns_session = session is None
        self._session: Session = session if session is not None else SessionLocal()

    def close(self) -> None:
        """Release the database connection when this repository created it."""
        if self._owns_session:
            self._session.close()

    def __enter__(self) -> "SearchRepository":
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()

    def ensure_source(self, source_info: dict[str, object]) -> Source:
        source_id = str(source_info.get("id") or source_info.get("code") or "").strip()
        if not source_id:
            raise ValueError("Source must have an id or code")

        source = self._session.get(Source, source_id)
        values = {
            "code": str(source_info.get("code") or source_id),
            "name": str(source_info.get("name") or source_id),
            "city": str(source_info.get("city") or ""),
            "state": str(source_info.get("state") or ""),
            "entity_type": str(source_info.get("entity_type") or "DIARY"),
            "official_url": str(source_info.get("official_url") or ""),
            "adapter_name": str(source_info.get("adapter_name") or ""),
            "active": bool(source_info.get("active", True)),
            "status": str(source_info.get("status") or "ACTIVE"),
        }
        if source is None:
            source = Source(id=source_id, **values)
            self._session.add(source)
        else:
            for key, value in values.items():
                setattr(source, key, value)
        self._session.flush()
        return source

    def ensure_edition(self, source_id: str, metadata: dict[str, object]) -> Edition:
        external_id = str(metadata.get("edition_id") or "").strip()
        if not external_id:
            raise ValueError("Edition metadata must include edition_id")

        internal_id = f"{source_id}:{external_id}"
        edition = self._session.get(Edition, internal_id)
        values = {
            "source_id": source_id,
            "external_id": external_id,
            "edition_number": str(metadata.get("edition_number") or external_id),
            "publication_date": metadata.get("publication_date"),
            "original_url": str(metadata.get("original_url") or ""),
            "file_url": str(metadata.get("file_url") or ""),
            "processing_status": "INDEXED",
            "indexed_at": datetime.now(),
        }
        if edition is None:
            edition = Edition(id=internal_id, **values)
            self._session.add(edition)
        else:
            for key, value in values.items():
                setattr(edition, key, value)
        self._session.flush()
        return edition

    def ensure_publication(
        self,
        *,
        edition_id: str,
        page: str,
        excerpt: str,
        original_url: str,
        category: str,
    ) -> Publication:
        page_number = int(page) if str(page).isdigit() else None
        stable_key = f"{edition_id}:{page}:{normalize_text(excerpt)[:500]}"
        digest = hashlib.sha256(stable_key.encode("utf-8")).hexdigest()[:24]
        publication_id = f"publication-{digest}"
        publication = self._session.get(Publication, publication_id)
        if publication is None:
            publication = Publication(
                id=publication_id,
                edition_id=edition_id,
                agency=None,
                title=None,
                publication_type=category,
                page_start=page_number,
                page_end=page_number,
                raw_text=excerpt,
                normalized_text=normalize_text(excerpt),
                original_url=original_url,
            )
            self._session.add(publication)
            self._session.flush()
        return publication

    def create_search(
        self,
        names: list[str],
        start_date: datetime,
        end_date: datetime,
        source_codes: list[str],
        *,
        search_type: str = "NAMED_PERSON",
    ) -> Search:
        search_id = f"search-{uuid4().hex}"
        search = Search(
            id=search_id,
            start_date=start_date,
            end_date=end_date,
            created_at=datetime.now(),
            updated_at=datetime.now(),
            search_type=search_type,
            status="PENDING",
            total_sources=len(source_codes),
            total_editions=0,
            total_results=0,
            progress_percentage=0,
        )
        self._session.add(search)

        for index, name in enumerate(names, start=1):
            self._session.add(
                SearchPerson(
                    id=f"{search_id}-person-{index}",
                    search_id=search_id,
                    name=name,
                    normalized_name=normalize_name(name),
                )
            )

        for source_code in source_codes:
            self._session.add(
                SearchSource(
                    id=f"{search_id}-source-{source_code}",
                    search_id=search_id,
                    source_id=source_code,
                    selected=True,
                    status="PENDING",
                )
            )

        self._session.commit()
        return search

    def ensure_search_person(self, search_id: str, name: str) -> SearchPerson:
        clean_name = " ".join(str(name or "").split()).strip()
        normalized_name = normalize_name(clean_name)
        if not normalized_name:
            raise ValueError("Discovered retirement must have a person name")

        existing = (
            self._session.query(SearchPerson)
            .filter(
                SearchPerson.search_id == search_id,
                SearchPerson.normalized_name == normalized_name,
            )
            .one_or_none()
        )
        if existing is not None:
            return existing

        digest = hashlib.sha256(normalized_name.encode("utf-8")).hexdigest()[:20]
        person = SearchPerson(
            id=f"{search_id}-person-{digest}",
            search_id=search_id,
            name=clean_name,
            normalized_name=normalized_name,
        )
        self._session.add(person)
        self._session.flush()
        return person

    def list_searches(self) -> list[Search]:
        return self._session.query(Search).order_by(Search.created_at.desc()).all()

    def get_search(self, search_id: str) -> Search | None:
        return self._session.get(Search, search_id)

    def claim_search(self, search_id: str) -> bool:
        """Atomically move a pending search to RUNNING.

        This prevents double clicks, retries or duplicated background tasks from
        processing the same search more than once.
        """
        claimed = (
            self._session.query(Search)
            .filter(Search.id == search_id, Search.status == "PENDING")
            .update(
                {Search.status: "RUNNING", Search.updated_at: datetime.now()},
                synchronize_session=False,
            )
        )
        self._session.commit()
        self._session.expire_all()
        return claimed == 1

    def get_search_sources(self, search_id: str) -> list[SearchSource]:
        return (
            self._session.query(SearchSource)
            .filter(SearchSource.search_id == search_id)
            .order_by(SearchSource.source_id.asc())
            .all()
        )

    def list_search_people(self, search_id: str) -> list[SearchPerson]:
        return (
            self._session.query(SearchPerson)
            .filter(SearchPerson.search_id == search_id)
            .order_by(SearchPerson.id.asc())
            .all()
        )

    def get_person(self, search_id: str, person_name: str) -> SearchPerson | None:
        normalized = normalize_name(person_name)
        return (
            self._session.query(SearchPerson)
            .filter(SearchPerson.search_id == search_id, SearchPerson.normalized_name == normalized)
            .one_or_none()
        )

    def get_result(self, result_id: str) -> SearchResult | None:
        return self._session.get(SearchResult, result_id)

    def list_results(self, search_id: str) -> list[SearchResult]:
        return (
            self._session.query(SearchResult)
            .filter(SearchResult.search_id == search_id)
            .order_by(SearchResult.publication_date.asc(), SearchResult.created_at.asc())
            .all()
        )

    def get_publication(self, publication_id: str) -> Publication | None:
        return self._session.get(Publication, publication_id)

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
        edition_id: str,
        publication_id: str | None,
    ) -> SearchResult:
        search_person = self.get_person(search_id, person_name)
        if search_person is None:
            raise ValueError(f"Person {person_name!r} not found in search {search_id}")

        existing = (
            self._session.query(SearchResult)
            .filter(
                SearchResult.search_id == search_id,
                SearchResult.person_id == search_person.id,
                SearchResult.source_id == source_code,
                SearchResult.edition_id == edition_id,
                SearchResult.category == category,
            )
            .order_by(SearchResult.created_at.asc())
            .first()
        )

        if existing is not None:
            current_priority = _EFFECT_PRIORITY.get(str(existing.act_effect or "UNKNOWN"), 0)
            new_priority = _EFFECT_PRIORITY.get(str(act_effect or "UNKNOWN"), 0)
            current_excerpt = str(existing.excerpt or "")
            new_excerpt = str(excerpt or "")
            should_upgrade = new_priority > current_priority or (
                new_priority == current_priority and len(new_excerpt) > len(current_excerpt)
            )

            if should_upgrade:
                existing.publication_id = publication_id
                existing.original_name = original_name
                existing.found_name = found_name
                existing.normalized_found_name = normalized_found_name
                existing.match_type = match_type
                existing.similarity = similarity
                existing.act_effect = act_effect
                existing.publication_date = publication_date
                existing.page = page
                existing.excerpt = excerpt
                existing.original_url = original_url
                self._session.flush()
            return existing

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
            reviewed=False,
            review_status="PENDING_REVIEW",
            created_at=datetime.now(),
        )
        self._session.add(result)
        self._session.flush()
        return result

    def save_evidence(self, *, result_id: str, edition: str, source: str, page: str, excerpt: str, original_url: str, file_hash: str | None) -> Evidence:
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

        # SearchService conta ocorrências candidatas durante o processamento. O
        # repositório é a autoridade para o total final porque consolida
        # duplicatas do mesmo evento entre páginas da mesma edição.
        if "total_results" in kwargs:
            self._session.flush()
            kwargs["total_results"] = (
                self._session.query(SearchResult)
                .filter(SearchResult.search_id == search_id)
                .count()
            )

        for key, value in kwargs.items():
            setattr(search, key, value)
        search.updated_at = datetime.now()
        self._session.commit()
        return search

    def update_search_source(
        self,
        search_id: str,
        source_id: str,
        *,
        status: str,
        error_type: str | None = None,
        error_message: str | None = None,
    ) -> SearchSource:
        item = (
            self._session.query(SearchSource)
            .filter(SearchSource.search_id == search_id, SearchSource.source_id == source_id)
            .one_or_none()
        )
        if item is None:
            raise ValueError(f"Search source {source_id} not found in search {search_id}")
        item.status = status
        item.error_type = error_type
        item.error_message = error_message[:1000] if error_message else None
        item.processed_at = datetime.now()
        self._session.commit()
        return item

    def review_result(self, result_id: str, review_status: str) -> SearchResult:
        result = self.get_result(result_id)
        if result is None:
            raise ValueError(f"Result {result_id} not found")
        allowed = {"PENDING_REVIEW", "CONFIRMED", "FALSE_POSITIVE", "IGNORED"}
        if review_status not in allowed:
            raise ValueError(f"Invalid review status: {review_status}")
        result.review_status = review_status
        result.reviewed = review_status != "PENDING_REVIEW"
        self._session.commit()
        return result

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
