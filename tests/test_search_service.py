from datetime import date, datetime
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


def test_identical_searches_create_independent_records() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    repository = SearchRepository(session=Session())
    service = SearchService(repository=repository)
    payload = SimpleNamespace(
        names=["João Silva"],
        start_date=date(2026, 1, 1),
        end_date=date(2026, 1, 31),
        sources=["GURUPI_PREF"],
        unknown_convenio=False,
    )

    first = service.create_search(payload)
    second = service.create_search(payload)

    assert first.id != second.id
    assert len(repository.list_searches()) == 2


def test_spreadsheet_name_header_is_ignored() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    repository = SearchRepository(session=Session())
    service = SearchService(repository=repository)
    payload = SimpleNamespace(
        names=["NOME", "Nome do servidor", "GILLIANNE RODRIGUES SILVA"],
        start_date=date(2026, 3, 31),
        end_date=date(2026, 3, 31),
        sources=["TOCANTINS_SECAD"],
        unknown_convenio=False,
    )

    search = service.create_search(payload)
    people = repository.list_search_people(search.id)

    assert [person.name for person in people] == ["GILLIANNE RODRIGUES SILVA"]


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
            self.progress_updates = []

        def update_search(self, search_id, **values):
            self.progress_updates.append(values.get("progress_percentage"))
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
    assert any(value is not None and 0 < value < 100 for value in repository.progress_updates)
