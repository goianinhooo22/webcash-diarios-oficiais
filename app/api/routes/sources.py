from fastapi import APIRouter, HTTPException

from app.adapters import list_sources as get_sources
from app.adapters.registry import get_adapter
from app.services.coverage_service import get_coverage_catalog

router = APIRouter(prefix="/sources", tags=["sources"])


@router.get("")
def list_sources() -> list[dict[str, object]]:
    return get_sources()


@router.get("/coverage")
def get_sources_coverage() -> dict[str, object]:
    catalog = get_coverage_catalog()
    return {
        "coverage": catalog,
        "total_defined": len(catalog),
        "searchable_now": sum(1 for item in catalog if item["searchable_now"]),
        "notice": (
            "O sistema só pesquisa convênios definidos na cobertura WebCash. "
            "Itens PLANNED ainda não são consultados e não representam resultado negativo."
        ),
    }


@router.get("/{source_id}/health")
def get_source_health(source_id: str) -> dict[str, object]:
    try:
        adapter = get_adapter(source_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return adapter.get_health() if hasattr(adapter, "get_health") else {"status": "UNKNOWN"}
