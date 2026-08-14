from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

from app.api.routes import admin, ai, gurupi_bulk, persons, publications, results, searches, sources
from app.core.config import settings
from app.core.logging import configure_logging
from app.core.tls import configure_system_trust_store
from app.core.version import APP_VERSION
from app.database.repositories.search_repository import SearchRepository
from app.database.session import configure_database
from app.services.search_coordinator import search_coordinator
from app.services.edition_text_index import get_shared_edition_text_index
from app.services.version_history import synchronize_history_version

configure_logging()
configure_system_trust_store()

FRONTEND_INDEX = Path(__file__).resolve().parent.parent / "frontend" / "index.html"


@asynccontextmanager
async def lifespan(_: FastAPI):
    configure_database()
    repository = SearchRepository()
    try:
        repository.recover_interrupted_searches()
        synchronize_history_version(repository)
    finally:
        repository.close()
    try:
        yield
    finally:
        search_coordinator.shutdown()


app = FastAPI(title="Diários Oficiais Search", version=APP_VERSION, lifespan=lifespan)

app.include_router(searches.router, prefix="/api")
app.include_router(gurupi_bulk.router, prefix="/api")
app.include_router(sources.router, prefix="/api")
app.include_router(persons.router, prefix="/api")
app.include_router(publications.router, prefix="/api")
app.include_router(results.router, prefix="/api")
app.include_router(ai.router, prefix="/api")
app.include_router(admin.router, prefix="/api")


@app.get("/", include_in_schema=False)
def application_ui() -> FileResponse:
    return FileResponse(FRONTEND_INDEX)


@app.get("/api/health")
def health_check() -> dict[str, object]:
    local_index = get_shared_edition_text_index()
    return {
        "status": "ok",
        "app": "diarios-oficiais-search",
        "environment": settings.environment,
        "database_migrations": "alembic",
        "tls_trust_store": "system",
        "local_search_index": local_index.status(),
    }
