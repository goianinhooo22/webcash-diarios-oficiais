from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.services.search_service import SearchService

router = APIRouter(prefix="/results", tags=["results"])


class ReviewRequest(BaseModel):
    review_status: str


def _serialize_result(result: object) -> dict[str, object]:
    evidence_items = []
    for item in getattr(result, "evidence", []) or []:
        evidence_items.append(
            {
                "evidence_id": getattr(item, "id", None),
                "edition": getattr(item, "edition", None),
                "source": getattr(item, "source", None),
                "page": getattr(item, "page", None),
                "excerpt": getattr(item, "excerpt", None),
                "original_url": getattr(item, "original_url", None),
                "file_hash": getattr(item, "file_hash", None),
                "captured_at": getattr(item, "captured_at", None),
            }
        )

    return {
        "result_id": getattr(result, "id", None),
        "search_id": getattr(result, "search_id", None),
        "person_id": getattr(result, "person_id", None),
        "source_id": getattr(result, "source_id", None),
        "edition_id": getattr(result, "edition_id", None),
        "publication_id": getattr(result, "publication_id", None),
        "original_name": getattr(result, "original_name", None),
        "found_name": getattr(result, "found_name", None),
        "normalized_found_name": getattr(result, "normalized_found_name", None),
        "match_type": getattr(result, "match_type", None),
        "similarity": getattr(result, "similarity", None),
        "category": getattr(result, "category", None),
        "act_effect": getattr(result, "act_effect", None),
        "ai_category": getattr(result, "ai_category", None),
        "ai_confidence": getattr(result, "ai_confidence", None),
        "publication_date": getattr(result, "publication_date", None),
        "page": getattr(result, "page", None),
        "excerpt": getattr(result, "excerpt", None),
        "original_url": getattr(result, "original_url", None),
        "reviewed": getattr(result, "reviewed", False),
        "review_status": getattr(result, "review_status", None),
        "created_at": getattr(result, "created_at", None),
        "evidence": evidence_items,
    }


@router.get("/{result_id}")
def get_result(result_id: str) -> dict[str, object]:
    service = SearchService()
    try:
        result = service.get_result(result_id)
        if result is None:
            raise HTTPException(status_code=404, detail="Result not found")
        return _serialize_result(result)
    finally:
        service.close()


@router.post("/{result_id}/review")
def review_result(result_id: str, payload: ReviewRequest) -> dict[str, object]:
    service = SearchService()
    try:
        try:
            result = service.review_result(result_id, payload.review_status)
        except ValueError as exc:
            message = str(exc)
            status_code = 404 if "not found" in message.lower() else 400
            raise HTTPException(status_code=status_code, detail=message) from exc
        return _serialize_result(result)
    finally:
        service.close()
