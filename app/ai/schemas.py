from pydantic import BaseModel, Field


class AIInterpretation(BaseModel):
    person_name: str | None = None
    registration: str | None = None
    agency: str | None = None
    act_type: str | None = None
    act_number: str | None = None
    position: str | None = None
    summary: str | None = None
    effective_status: str | None = None
    confidence: float = Field(ge=0.0, le=1.0)
    ambiguities: list[str] = []
