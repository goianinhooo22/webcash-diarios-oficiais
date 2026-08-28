from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

from app.api.routes import admin, ai, gurupi_bulk, persons, publications, results, searches, sources
from app.bootstrap.manifest import default_state_directory
from app.bootstrap.preflight import PreflightService
from app.bootstrap.runtime import RuntimeLock
from app.core.config import PROJECT_ROOT, settings
from app.core.logging import configure_logging
from app.core.tls import configure_system_trust_store
from app.version import APPLICATION_VERSION

configure_logging()
configure_system_trust_store()

FRONTEND_INDEX = Path(__file__).resolve().parent.parent / "frontend" / "index.html"


@asynccontextmanager
async def application_lifespan(_app: FastAPI):
    state_directory = default_state_directory()
    with RuntimeLock(state_directory):
        preflight = PreflightService(
            project_root=PROJECT_ROOT,
            database_url=settings.database_url,
            state_directory=state_directory,
        )
        report = preflight.run(apply_safe=True, check_port=False)
        if not report.ready:
            blockers = "; ".join(
                check.summary for check in report.checks if check.blocking
            )
            raise RuntimeError(
                f"Inicialização bloqueada pelo diagnóstico do ambiente: {blockers}. "
                "Execute `python -m app doctor`."
            )
        preflight.record_successful_start()
        yield


app = FastAPI(
    title="Diários Oficiais Search",
    version=APPLICATION_VERSION,
    lifespan=application_lifespan,
)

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
    return {
        "status": "ok",
        "app": "diarios-oficiais-search",
        "version": APPLICATION_VERSION,
        "preflight": "ready",
        "environment": settings.environment,
        "database_migrations": "alembic",
        "tls_trust_store": "system",
    }
