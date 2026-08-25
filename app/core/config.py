import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
load_dotenv(PROJECT_ROOT / ".env", override=False)


def _parse_source_codes(value: str | None) -> list[str]:
    raw_value = value or (
        "PALMAS_PREF,PALMAS_PREV,"
        "TOCANTINS_SECAD,TOCANTINS_IGEPREV,"
        "ARAGUAINA_PREF,ARAGUAINA_PREV,"
        "GURUPI_PREF,GURUPI_PREV,"
        "CARIRI_PREF,CARIRI_PREV,"
        "SAO_JOSE_DOS_CAMPOS_PREF,SAO_JOSE_DOS_CAMPOS_PREV,"
        "FORMOSO_DO_ARAGUAIA_PREF,FORMOSO_DO_ARAGUAIA_PREV,"
        "ARIQUEMES_PREF,ARIQUEMES_PREV,"
        "GUARAI_PREF,GUARAI_PREV"
    )
    return [code.strip() for code in raw_value.split(",") if code.strip()]


@dataclass(frozen=True)
class Settings:
    environment: str = os.getenv("ENVIRONMENT", "development")
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./diarios.db")
    ai_enabled: bool = os.getenv("AI_ENABLED", "false").lower() == "true"
    ai_provider: str = os.getenv("AI_PROVIDER", "disabled")
    ai_data_minimization: bool = os.getenv("AI_DATA_MINIMIZATION", "true").lower() == "true"
    store_original_pdf: bool = os.getenv("STORE_ORIGINAL_PDF", "true").lower() == "true"
    adapter_timeout_seconds: int = int(os.getenv("ADAPTER_TIMEOUT_SECONDS", "20"))
    enabled_source_codes: list[str] = field(default_factory=lambda: _parse_source_codes(os.getenv("DIARY_SOURCE_CODES")))


settings = Settings()
