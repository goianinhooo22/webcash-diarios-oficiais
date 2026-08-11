from datetime import date

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.search_service import SearchService

router = APIRouter(prefix="/searches", tags=["searches"])


class PersonInput(BaseModel):
    name: str


class SearchCreateRequest(BaseModel):
    persons: list[PersonInput] | None = None
    names: list[str] | None = None
    start_date: date
    end_date: date
    sources: list[str] | None = None
    event_categories: list[str] | None = None

    @property
    def resolved_names(self) -> list[str]:
        if self.persons:
            return [person.name for person in self.persons if person.name]
        if self.names:
            return [name for name in self.names if name]
        return []


@router.post("")
def create_search(payload: SearchCreateRequest) -> dict[str, object]:
    if not payload.resolved_names:
        raise HTTPException(status_code=400, detail="At least one name is required")

    service = SearchService()
    try:
        search = service.create_search(payload, run_processing=True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    return {
        "search_id": search.id,
        "status": search.status,
        "message": "Pesquisa registrada e processada com o adapter de Palmas quando disponível.",
    }


@router.get("")
def list_searches() -> list[dict[str, object]]:
    service = SearchService()
    return [
        {
            "search_id": search.id,
            "status": search.status,
            "created_at": search.created_at,
            "total_sources": search.total_sources,
            "total_results": search.total_results,
        }
        for search in service.list_searches()
    ]
