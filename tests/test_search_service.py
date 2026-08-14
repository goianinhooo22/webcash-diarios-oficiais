from datetime import date, datetime
from pathlib import Path
from threading import Event, Lock
from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.adapters.registry import get_enabled_adapter_codes
from app.database.models import Base
from app.database.repositories.search_repository import SearchRepository
from app.services.search_service import SearchService
from app.services.edition_content_cache import EditionContentCache
from app.services.edition_text_index import EditionTextIndex


def test_pdf_editions_are_prefetched_in_parallel_and_reused(
    monkeypatch,
    tmp_path: Path,
) -> None:
    active_downloads = 0
    maximum_active_downloads = 0
    download_calls = 0
    calls_lock = Lock()
    overlap = Event()

    class FakeAdapter:
        def normalize_metadata(self, raw):
            return dict(raw)

        def download_edition(self, edition_id: str):
            nonlocal active_downloads, maximum_active_downloads, download_calls
            with calls_lock:
                download_calls += 1
                active_downloads += 1
                maximum_active_downloads = max(maximum_active_downloads, active_downloads)
                if active_downloads >= 2:
                    overlap.set()
            overlap.wait(1)
            with calls_lock:
                active_downloads -= 1
            return f"%PDF-{edition_id}".encode()

    monkeypatch.setattr("app.services.search_service.get_adapter", lambda _code: FakeAdapter())
    monkeypatch.setattr(
        "app.services.search_service.PDFParser.extract_pages",
        lambda _self, pdf: [{"page": 1, "text": pdf.decode()}],
    )
    monkeypatch.setattr(
        "app.services.search_service.settings",
        SimpleNamespace(search_edition_workers=3),
    )

    service = SearchService(
        repository=SimpleNamespace(),
        edition_cache=EditionContentCache(root=tmp_path),
    )
    candidates = [{"edition_id": str(index)} for index in range(1, 4)]

    first_errors = service._prefetch_candidate_batch(
        source_code="TOCANTINS_SECAD",
        physical_source_id="TOCANTINS_DOE",
        candidates=candidates,
    )
    second_errors = service._prefetch_candidate_batch(
        source_code="TOCANTINS_SECAD",
        physical_source_id="TOCANTINS_DOE",
        candidates=candidates,
    )

    assert first_errors == {}
    assert second_errors == {}
    assert maximum_active_downloads >= 2
    assert download_calls == 3


def test_candidate_discovery_prepares_multiple_names_in_parallel(monkeypatch) -> None:
    active_calls = 0
    maximum_active_calls = 0
    calls_lock = Lock()
    overlap = Event()

    class FakeAdapter:
        pass

    def fake_discover(_adapter, name, _start_date, _end_date):
        nonlocal active_calls, maximum_active_calls
        with calls_lock:
            active_calls += 1
            maximum_active_calls = max(maximum_active_calls, active_calls)
            if active_calls >= 2:
                overlap.set()
        overlap.wait(1)
        with calls_lock:
            active_calls -= 1
        return [{"edition_id": name}]

    monkeypatch.setattr("app.services.search_service.get_adapter", lambda _code: FakeAdapter())
    monkeypatch.setattr("app.services.search_service.discover_candidates", fake_discover)
    monkeypatch.setattr(
        "app.services.search_service.settings",
        SimpleNamespace(search_discovery_workers=3),
    )

    service = SearchService(repository=SimpleNamespace())
    cache = {}
    service._prepare_discovery_batch(
        source_code="TOCANTINS_SECAD",
        physical_source_id="TOCANTINS_DOE",
        work_items=[(None, "ANA"), (None, "BIA"), (None, "CARLA")],
        start_date=datetime(2026, 1, 1),
        end_date=datetime(2026, 1, 31),
        discovery_cache=cache,
    )

    assert maximum_active_calls >= 2
    assert len(cache) == 3


def test_state_sources_reuse_local_index_and_skip_remote_name_search(
    monkeypatch,
    tmp_path: Path,
) -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    repository = SearchRepository(session=Session())
    downloads = 0

    candidate = {
        "edition_id": "7000",
        "edition_number": "7000",
        "publication_date": datetime(2026, 7, 10),
        "original_url": "https://example.test/7000",
        "file_url": "https://example.test/7000.pdf",
    }

    class FakeAdapter:
        def get_source_info(self):
            return {
                "id": "TOCANTINS_DOE",
                "code": "TOCANTINS_DOE",
                "name": "DOE Tocantins",
                "city": "Palmas",
                "state": "TO",
                "entity_type": "STATE_DIARY",
                "official_url": "https://example.test",
                "adapter_name": "FakeAdapter",
                "active": True,
                "status": "ACTIVE",
            }

        def normalize_metadata(self, raw):
            return dict(raw)

        def download_edition(self, _edition_id: str):
            nonlocal downloads
            downloads += 1
            return b"%PDF-local-index"

        def search_remote(self, *_args, **_kwargs):
            raise AssertionError("remote name search should not run")

    fake_adapter = FakeAdapter()
    monkeypatch.setattr("app.services.search_service.get_adapter", lambda _code: fake_adapter)
    monkeypatch.setattr(
        "app.services.search_service.list_editions_complete",
        lambda *_args, **_kwargs: [candidate],
    )
    monkeypatch.setattr(
        "app.services.search_service.PDFParser.extract_pages",
        lambda _self, _pdf: [
            {
                "page": 4,
                "text": "Registra o óbito da aposentada MARIA TESTE e encerra o benefício.",
            }
        ],
    )

    cache = EditionContentCache(root=tmp_path / "cache")
    text_index = EditionTextIndex(path=tmp_path / "index.db")
    service = SearchService(
        repository=repository,
        edition_cache=cache,
        text_index=text_index,
    )
    payload = SimpleNamespace(
        names=["MARIA TESTE"],
        start_date=date(2026, 7, 1),
        end_date=date(2026, 7, 31),
        sources=["TOCANTINS_IGEPREV"],
        unknown_convenio=False,
    )

    first = service.create_search(payload)
    service._execute_search(
        first,
        ["MARIA TESTE"],
        ["TOCANTINS_IGEPREV"],
        datetime(2026, 7, 1),
        datetime(2026, 7, 31),
    )
    second = service.create_search(payload)
    service._execute_search(
        second,
        ["MARIA TESTE"],
        ["TOCANTINS_IGEPREV"],
        datetime(2026, 7, 1),
        datetime(2026, 7, 31),
    )
    secad_payload = SimpleNamespace(
        names=["MARIA TESTE"],
        start_date=date(2026, 7, 1),
        end_date=date(2026, 7, 31),
        sources=["TOCANTINS_SECAD"],
        unknown_convenio=False,
    )
    secad = service.create_search(secad_payload)
    service._execute_search(
        secad,
        ["MARIA TESTE"],
        ["TOCANTINS_SECAD"],
        datetime(2026, 7, 1),
        datetime(2026, 7, 31),
    )

    assert downloads == 1
    assert repository.get_search(first.id).status == "COMPLETED"
    assert repository.get_search(second.id).status == "COMPLETED"
    assert repository.list_results(first.id)[0].category == "BENEFICIARY_DEATH"
    assert repository.list_results(second.id)[0].category == "BENEFICIARY_DEATH"
    assert repository.get_search(secad.id).status == "COMPLETED"
    assert repository.list_results(secad.id) == []
    assert text_index.status()["editions"] == 1


def test_source_progress_is_mapped_to_its_share_of_the_total_search() -> None:
    assert SearchService._source_progress(0, 5, 50) == 5
    assert SearchService._source_progress(50, 5, 50) == 27
    assert SearchService._source_progress(100, 5, 50) == 50
    assert SearchService._source_progress(0, 50, 95) == 50
    assert SearchService._source_progress(100, 50, 95) == 95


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


def test_igeprev_verifies_unresolved_name_in_all_official_editions(monkeypatch) -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    repository = SearchRepository(session=Session())
    downloads = 0

    candidate = {
        "edition_id": "igeprev-1",
        "edition_number": "7100",
        "publication_date": datetime(2026, 7, 1),
        "original_url": "https://diariooficial.to.gov.br/busca",
        "file_url": "https://doe.to.gov.br/diario/igeprev-1/download",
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

        def list_editions(self, start_date, end_date):
            return [candidate]

        def download_edition(self, edition_id: str) -> bytes:
            nonlocal downloads
            assert edition_id == "igeprev-1"
            downloads += 1
            return b"%PDF-fake-igeprev"

    fake_adapter = FakeAdapter()
    monkeypatch.setattr("app.services.search_service.get_adapter", lambda _code: fake_adapter)
    monkeypatch.setattr(
        "app.services.search_service.discover_candidates",
        lambda _adapter, _name, _start, _end: [],
    )

    service = SearchService(repository=repository)
    monkeypatch.setattr(
        service._pdf_parser,
        "extract_pages",
        lambda _pdf: [
            {
                "page": 3,
                "text": "Registra o óbito da aposentada MARIA TESTE e encerra o benefício.",
            }
        ],
    )
    search = service.create_search(
        SimpleNamespace(
            names=["MARIA TESTE"],
            start_date=date(2026, 7, 1),
            end_date=date(2026, 7, 31),
            sources=["TOCANTINS_IGEPREV"],
            unknown_convenio=False,
        )
    )

    service._execute_search(
        search,
        ["MARIA TESTE"],
        ["TOCANTINS_IGEPREV"],
        datetime(2026, 7, 1),
        datetime(2026, 7, 31),
    )

    results = repository.list_results(search.id)
    source = repository.get_search_sources(search.id)[0]
    assert downloads == 1
    assert len(results) == 1
    assert results[0].category == "BENEFICIARY_DEATH"
    assert source.verification_status == "COMPLETED"
    assert source.verification_processed == 1
    assert source.verification_total == 1


def test_resumed_search_processes_only_the_unfinished_name(monkeypatch) -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    repository = SearchRepository(session=Session())
    discovered_names: list[str] = []

    class FakeAdapter:
        def get_source_info(self):
            return {
                "id": "GURUPI_DIARIO",
                "code": "GURUPI_DIARIO",
                "name": "Diário Oficial de Gurupi",
            }

        def normalize_metadata(self, raw):
            return dict(raw)

        def download_edition(self, edition_id: str) -> bytes:
            return b"%PDF-fake-gurupi"

    fake_adapter = FakeAdapter()

    def fake_discover_candidates(adapter, name, start_date, end_date):
        assert adapter is fake_adapter
        discovered_names.append(name)
        return [
            {
                "edition_id": "2001",
                "edition_number": "1999",
                "publication_date": datetime(2026, 1, 15),
                "original_url": "https://diariooficial.gurupi.to.gov.br/2001",
                "file_url": "https://diariooficial.gurupi.to.gov.br/2001.pdf",
            }
        ]

    monkeypatch.setattr("app.services.search_service.get_adapter", lambda source_code: fake_adapter)
    monkeypatch.setattr("app.services.search_service.discover_candidates", fake_discover_candidates)

    service = SearchService(repository=repository)
    monkeypatch.setattr(
        service._pdf_parser,
        "extract_pages",
        lambda pdf: [
            {
                "page": 1,
                "text": "PORTARIA. Fica EXONERADA BEATRIZ LIMA, a pedido, do cargo municipal.",
            }
        ],
    )
    search = service.create_search(
        SimpleNamespace(
            names=["ANA SOUZA", "BEATRIZ LIMA"],
            start_date=date(2026, 1, 1),
            end_date=date(2026, 1, 31),
            sources=["GURUPI_PREF"],
            unknown_convenio=False,
        )
    )
    people = repository.list_search_people(search.id)
    repository.update_search_task(
        search.id,
        people[0].id,
        "GURUPI_PREF",
        status="COMPLETED",
        total_candidates=1,
        processed_candidates=1,
    )
    repository.update_search_task(
        search.id,
        people[1].id,
        "GURUPI_PREF",
        status="CANCELLED",
    )
    repository.update_search_source(search.id, "GURUPI_PREF", status="CANCELLED")
    repository.update_search(search.id, status="CANCELLED", progress_percentage=50)

    service.prepare_resume(search.id)
    resumed = service.run_search(search.id)

    assert discovered_names == ["BEATRIZ LIMA"]
    assert resumed.status == "COMPLETED"
    assert resumed.progress_percentage == 100
    assert [task.status for task in repository.get_search_tasks(search.id)] == [
        "COMPLETED",
        "COMPLETED",
    ]
    assert len(repository.list_results(search.id)) == 1


def test_table_excerpt_keeps_searched_person_record_and_excludes_previous_person() -> None:
    page_text = """
12/02/2026
83
11842130/2
JORDANNA DA SILVA NEVES
Analista II
Licença Maternidade - INSS
22/01/2026 a
20/07/2026
84
666509/2
JOSE JEAN OLIVEIRA
NEVES
Assistente Administrativo
Licença para Tratamento
de Saúde
08/02/2026 a
08/04/2026
85
998877/1
MARIA DA SILVA
Analista Técnico
Licença Maternidade
"""

    excerpt = SearchService._find_excerpt(
        page_text,
        "JOSE JEAN OLIVEIRA NEVES",
    )

    assert excerpt is not None
    assert excerpt.startswith("84\n666509/2\nJOSE JEAN OLIVEIRA\nNEVES")
    assert "Assistente Administrativo" in excerpt
    assert "Licença para Tratamento\nde Saúde" in excerpt
    assert "08/02/2026 a\n08/04/2026" in excerpt
    assert "JORDANNA DA SILVA NEVES" not in excerpt
    assert "MARIA DA SILVA" not in excerpt


def test_excerpt_finds_later_death_act_when_name_appears_twice_on_page() -> None:
    page_text = "\n".join(
        [
            "PORTARIA Nº 10",
            "Designa JOAO DA SILVA para comissão administrativa.",
            *[f"Linha intermediária {index}" for index in range(20)],
            "PORTARIA Nº 11",
            "Dispõe sobre a concessão do benefício de Pensão por Morte",
            "do ex-segurado JOAO DA SILVA.",
            "Art. 1º Conceder o benefício à dependente habilitada.",
        ]
    )

    excerpts = SearchService._find_excerpts(page_text, "JOAO DA SILVA")

    assert len(excerpts) == 2
    assert "Designa JOAO DA SILVA" in excerpts[0]
    assert "Pensão por Morte" in excerpts[1]
    assert "ex-segurado JOAO DA SILVA" in excerpts[1]


def test_prose_excerpt_reaches_death_conclusion_and_stops_before_next_act() -> None:
    page_text = "\n".join(
        [
            "PORTARIA Nº 1125/2021/GASEC, DE 22 DE SETEMBRO DE 2021.",
            "O SECRETÁRIO DE ESTADO DA ADMINISTRAÇÃO resolve:",
            "Art. 1º CONCEDER a evolução funcional ao ex-servidor público",
            "ADELMO TOSTA DE LACERDA, Número Funcional 221299/3, Motorista,",
            *[f"Informação funcional {index}" for index in range(14)],
            "Art. 2º Incumbirá ao IGEPREV a implementação do efeito financeiro",
            "em razão do falecimento.",
            "Art. 3º Esta Portaria entra em vigor na data de sua publicação.",
            "ATO DECLARATÓRIO DE EXTINÇÃO Nº 792/2021/GASEC/SECAD",
            "NOME DE OUTRA PESSOA",
        ]
    )

    excerpt = SearchService._find_excerpt(
        page_text,
        "ADELMO TOSTA DE LACERDA",
    )

    assert excerpt is not None
    assert excerpt.startswith("PORTARIA Nº 1125/2021/GASEC")
    assert "em razão do falecimento" in excerpt
    assert "ATO DECLARATÓRIO DE EXTINÇÃO" not in excerpt
    assert "NOME DE OUTRA PESSOA" not in excerpt
