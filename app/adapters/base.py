from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class AdapterHealth:
    status: str
    last_checked_at: str | None = None
    last_success_at: str | None = None
    last_edition_found: str | None = None
    consecutive_errors: int = 0
    avg_response_ms: float | None = None


class BaseDiarioAdapter(ABC):
    @abstractmethod
    def get_source_info(self) -> dict[str, object]:
        raise NotImplementedError

    @abstractmethod
    def validate_connection(self) -> bool:
        raise NotImplementedError

    @abstractmethod
    def list_editions(self, start_date: str, end_date: str, html_text: str | None = None) -> list[dict[str, object]]:
        raise NotImplementedError

    @abstractmethod
    def get_edition_metadata(self, edition_id: str) -> dict[str, object]:
        raise NotImplementedError

    @abstractmethod
    def download_edition(self, edition_id: str) -> bytes:
        raise NotImplementedError

    @abstractmethod
    def extract_publication_urls(self, edition_id: str) -> list[str]:
        raise NotImplementedError

    @abstractmethod
    def search_remote(self, query: str, start_date: str, end_date: str, html_text: str | None = None) -> list[dict[str, object]]:
        raise NotImplementedError

    @abstractmethod
    def normalize_metadata(self, raw: dict[str, object]) -> dict[str, object]:
        raise NotImplementedError

    def get_health(self) -> dict[str, object]:
        return {
            "status": "UNKNOWN",
            "last_checked_at": datetime.utcnow().isoformat(),
            "last_success": None,
            "last_failure": None,
            "consecutive_failures": 0,
            "response_time": None,
            "structure_valid": True,
        }

    def load_candidate_text(self, raw: dict[str, object]) -> str | None:
        """Return official HTML text when a source does not require a PDF.

        PDF-based adapters keep the existing behavior. Configured portals may
        override this hook so the common search pipeline can hash and classify
        an official publication page directly.
        """
        return None
