from fastapi import APIRouter

router = APIRouter(prefix="/results", tags=["results"])


@router.get("/{result_id}")
def get_result(result_id: str) -> dict[str, object]:
    return {"result_id": result_id, "status": "pending"}
