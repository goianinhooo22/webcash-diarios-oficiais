from datetime import date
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
