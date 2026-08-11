from fastapi import APIRouter

router = APIRouter(prefix="/ai", tags=["ai"])


@router.get("/status")
def ai_status() -> dict[str, object]:
    return {"enabled": False, "provider": "disabled"}
