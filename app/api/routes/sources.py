from fastapi import APIRouter, HTTPException

from app.adapters import list_sources as get_sources
from app.adapters.registry import get_adapter

router = APIRouter(prefix="/sources", tags=["sources"])


@router.get("")
def list_sources() -> list[dict[str, object]]:
    return get_sources()


@router.get("/{source_id}/health")
def get_source_health(source_id: str) -> dict[str, object]:
    try:
        adapter = get_adapter(source_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return adapter.get_health() if hasattr(adapter, "get_health") else {"status": "UNKNOWN"}
