from fastapi import APIRouter

router = APIRouter(prefix="/publications", tags=["publications"])


@router.get("/{publication_id}")
def get_publication(publication_id: str) -> dict[str, object]:
    return {"publication_id": publication_id, "status": "pending"}
