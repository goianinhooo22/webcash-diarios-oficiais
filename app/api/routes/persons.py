from fastapi import APIRouter, HTTPException

from app.services.search_service import SearchService

router = APIRouter(prefix="/persons", tags=["persons"])


@router.get("/{person_id}/timeline")
def get_person_timeline(person_id: str) -> dict[str, object]:
    service = SearchService()
    try:
        timeline = service.get_person_timeline(person_id)
        if not timeline:
            raise HTTPException(status_code=404, detail="Timeline not found")
        return {"person_id": person_id, "timeline": timeline}
    finally:
        service.close()
