from fastapi import APIRouter, HTTPException

from app.services.search_service import SearchService

router = APIRouter(prefix="/publications", tags=["publications"])


@router.get("/{publication_id}")
def get_publication(publication_id: str) -> dict[str, object]:
    service = SearchService()
    try:
        publication = service.get_publication(publication_id)
        if publication is None:
            raise HTTPException(status_code=404, detail="Publication not found")
        return {
            "publication_id": getattr(publication, "id", None),
            "edition_id": getattr(publication, "edition_id", None),
            "agency": getattr(publication, "agency", None),
            "title": getattr(publication, "title", None),
            "publication_type": getattr(publication, "publication_type", None),
            "page_start": getattr(publication, "page_start", None),
            "page_end": getattr(publication, "page_end", None),
            "raw_text": getattr(publication, "raw_text", None),
            "normalized_text": getattr(publication, "normalized_text", None),
            "original_url": getattr(publication, "original_url", None),
        }
    finally:
        service.close()
