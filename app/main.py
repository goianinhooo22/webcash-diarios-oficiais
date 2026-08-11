from fastapi import FastAPI

from app.api.routes import admin, ai, persons, publications, results, searches, sources
from app.core.config import settings
from app.core.logging import configure_logging
from app.database import init_db

configure_logging()

app = FastAPI(title="Diários Oficiais Search", version="0.1.0")

app.include_router(searches.router, prefix="/api")
app.include_router(sources.router, prefix="/api")
app.include_router(persons.router, prefix="/api")
app.include_router(publications.router, prefix="/api")
app.include_router(results.router, prefix="/api")
app.include_router(ai.router, prefix="/api")
app.include_router(admin.router, prefix="/api")


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.get("/api/health")
def health_check() -> dict[str, object]:
    return {
        "status": "ok",
        "app": "diarios-oficiais-search",
        "environment": settings.environment,
    }
