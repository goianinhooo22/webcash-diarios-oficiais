from datetime import date, datetime
import hashlib
from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.adapters.registry import get_enabled_adapter_codes
from app.database.models import Base
from app.database.repositories.search_repository import SearchRepository
from app.services.search_service import SearchService


def test_search_service_persists_search_and_persons_in_db() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = Session()

    repository = SearchRepository(session=session)
    service = SearchService(repository=repository)
    payload = SimpleNamespace(
        names=["João Silva"],
        start_date=date(2026, 1, 1),
        end_date=date(2026, 1, 31),
        sources=None,
        unknown_convenio=False,
    )

    search = service.create_search(payload)

    enabled_sources = get_enabled_adapter_codes()
    assert search.id.startswith("search-")
    assert search.total_sources == len(enabled_sources)
    assert search.status == "PENDING"
    assert search.created_at is not None

    stored_sources = repository.get_search_sources(search.id)
    assert {item.source_id for item in stored_sources} == set(enabled_sources)

    stored_search = session.query(type(search)).filter_by(id=search.id).one()
    assert stored_search.id == search.id


def test_process_search_does_not_execute_same_search_twice(monkeypatch) -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    repository = SearchRepository(session=session)
    service = SearchService(repository=repository)
    search = repository.create_search(
        names=["Maria Teste"],
        start_date=datetime(2026, 1, 1),
        end_date=datetime(2026, 1, 2),
        source_codes=["PALMAS_PREF"],
    )
    executions = []

    def fake_execute(current_search, names, sources, start_date, end_date):
        executions.append((current_search.id, names, sources))
        repository.update_search(current_search.id, status="COMPLETED", progress_percentage=100)

    monkeypatch.setattr(service, "_execute_search", fake_execute)

    service.process_search(search.id)
    service.process_search(search.id)

    assert executions == [(search.id, ["Maria Teste"], ["PALMAS_PREF"])]
    assert repository.get_search(search.id).status == "COMPLETED"


def test_shared_tocantins_physical_source_is_discovered_downloaded_and_parsed_once(monkeypatch) -> None:
    counters = {"discover": 0, "download": 0, "parse": 0}

    candidate = {
        "edition_id": "9999",
        "edition_number": "7000",
        "publication_date": datetime(2026, 1, 15),
        "original_url": "https://diariooficial.to.gov.br/busca",
        "file_url": "https://doe.to.gov.br/diario/9999/download",
    }

    class FakeAdapter:
        def get_source_info(self):
            return {
                "id": "TOCANTINS_DOE",
                "code": "TOCANTINS_DOE",
                "name": "Diário Oficial do Estado do Tocantins",
            }

        def normalize_metadata(self, raw):
            return dict(raw)

        def download_edition(self, edition_id: str) -> bytes:
            assert edition_id == "9999"
            counters["download"] += 1
            return b"%PDF-fake-tocantins"

    class FakeRepository:
        def __init__(self):
            self.final_search_update = None
            self.saved_results = []
            self.source_updates = []

        def update_search(self, search_id, **values):
            if values.get("progress_percentage") == 100:
                self.final_search_update = values

        def update_search_source(self, search_id, source_code, **values):
            self.source_updates.append((source_code, values))

        def ensure_source(self, source_info):
            return SimpleNamespace(id=source_info.get("id"))

        def ensure_edition(self, source_id, metadata):
            assert source_id == "TOCANTINS_DOE"
            return SimpleNamespace(id=f"{source_id}:{metadata['edition_id']}")

        def ensure_publication(self, **values):
            return SimpleNamespace(id="publication-test")

        def save_result(self, **values):
            self.saved_results.append(values)
            return SimpleNamespace(id=f"result-{len(self.saved_results)}")

        def save_evidence(self, **values):
            return None

    fake_adapter = FakeAdapter()
    repository = FakeRepository()
    service = SearchService(repository=repository)

    def fake_get_adapter(source_code: str):
        assert source_code in {"TOCANTINS_SECAD", "TOCANTINS_IGEPREV"}
        return fake_adapter

    def fake_discover_candidates(adapter, name, start_date, end_date):
        assert adapter is fake_adapter
        assert name == "MARIA TESTE"
        counters["discover"] += 1
        return [candidate]

    def fake_extract_pages(pdf_bytes: bytes):
        assert pdf_bytes == b"%PDF-fake-tocantins"
        counters["parse"] += 1
        return [
            {
                "page": 1,
                "text": "PORTARIA Nº 1. A P O S E N T A R MARIA TESTE. Concessão de aposentadoria.",
            }
        ]

    monkeypatch.setattr("app.services.search_service.get_adapter", fake_get_adapter)
    monkeypatch.setattr("app.services.search_service.discover_candidates", fake_discover_candidates)
    monkeypatch.setattr(service._pdf_parser, "extract_pages", fake_extract_pages)

    search = SimpleNamespace(id="search-shared-doe")
    service._execute_search(
        search,
        ["MARIA TESTE"],
        ["TOCANTINS_SECAD", "TOCANTINS_IGEPREV"],
        datetime(2026, 1, 15),
        datetime(2026, 1, 15),
    )

    assert counters == {"discover": 1, "download": 1, "parse": 1}
    assert len(repository.saved_results) == 1
    assert repository.saved_results[0]["source_code"] == "TOCANTINS_IGEPREV"
    assert repository.saved_results[0]["category"] == "RETIREMENT"
    assert repository.final_search_update is not None
    assert repository.final_search_update["status"] == "COMPLETED"
    assert repository.final_search_update["total_editions"] == 1
    assert repository.final_search_update["total_results"] == 1


def test_shared_discovery_failure_is_not_repeated_for_two_scopes(monkeypatch) -> None:
    counters = {"discover": 0}

    class FakeRepository:
        def __init__(self):
            self.source_updates = []
            self.final_search_update = None

        def update_search(self, search_id, **values):
            if values.get("progress_percentage") == 100:
                self.final_search_update = values

        def update_search_source(self, search_id, source_code, **values):
            self.source_updates.append((source_code, values))

    def fail_discovery(adapter, name, start_date, end_date):
        counters["discover"] += 1
        raise RuntimeError("fonte indisponível")

    monkeypatch.setattr("app.services.search_service.get_adapter", lambda _code: object())
    monkeypatch.setattr("app.services.search_service.discover_candidates", fail_discovery)
    repository = FakeRepository()
    service = SearchService(repository=repository)

    service._execute_search(
        SimpleNamespace(id="search-shared-error"),
        ["MARIA TESTE"],
        ["TOCANTINS_SECAD", "TOCANTINS_IGEPREV"],
        datetime(2026, 1, 15),
        datetime(2026, 1, 15),
    )

    assert counters["discover"] == 1
    finished = [values for _code, values in repository.source_updates if values["status"] == "FAILED"]
    assert len(finished) == 2
    assert repository.final_search_update["status"] == "FAILED"


def test_process_candidate_uses_official_html_and_preserves_evidence_hash() -> None:
    official_text = "PORTARIA Nº 12. EXONERAR MARIA TESTE do cargo em comissão."

    class HtmlAdapter:
        def get_source_info(self):
            return {"id": "GUARAI_DIARIO", "code": "GUARAI_DIARIO", "name": "Diário Oficial de Guaraí"}

        def normalize_metadata(self, raw):
            return dict(raw)

        def load_candidate_text(self, raw):
            return official_text

        def download_edition(self, edition_id):
            raise AssertionError("PDF não deve ser baixado quando o ato oficial já está no HTML")

    class HtmlRepository:
        def __init__(self):
            self.results = []
            self.evidences = []

        def ensure_source(self, source_info):
            return SimpleNamespace(id=source_info["id"])

        def ensure_edition(self, source_id, metadata):
            return SimpleNamespace(id=f"{source_id}:{metadata['edition_id']}")

        def ensure_publication(self, **values):
            assert values["page"] == "7"
            return SimpleNamespace(id="publication-html")

        def save_result(self, **values):
            self.results.append(values)
            return SimpleNamespace(id="result-html")

        def save_evidence(self, **values):
            self.evidences.append(values)

    repository = HtmlRepository()
    service = SearchService(repository=repository)
    saved = service._process_candidate(
        search_id="search-html",
        person_name="MARIA TESTE",
        source_code="GUARAI_PREF",
        adapter=HtmlAdapter(),
        raw_result={
            "edition_id": "2361",
            "edition_number": "2361",
            "publication_date": datetime(2026, 8, 24),
            "original_url": "https://guarai.to.gov.br/portal/diario-oficial/",
            "file_url": "https://guarai.to.gov.br/portal/diario-oficial/edicao-2361/",
            "content_page": "7",
        },
        edition_cache={},
    )

    assert saved == 1
    assert repository.results[0]["category"] == "EXONERATION"
    assert repository.results[0]["page"] == "7"
    assert repository.evidences[0]["file_hash"] == hashlib.sha256(official_text.encode("utf-8")).hexdigest()
