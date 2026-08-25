from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import urljoin, urlparse

from app.core.security import validate_url


class SourceConfigError(ValueError):
    pass


SUPPORTED_BEHAVIORS = {
    "generic",
    "araguaina_api",
    "gurupi_portal",
    "nucleogov_api",
    "sjc_portal",
    "wordpress_diary",
    "sigpub_portal",
}


@dataclass(frozen=True)
class SourceConfigDefinition:
    source_id: str
    name: str
    city: str
    state: str
    entity_type: str
    base_url: str
    search_path: str
    download_path_template: str
    download_base_url: str | None = None
    transport: str = "GET"
    parser: str = "HTML"
    behavior: str = "generic"
    legacy_adapter_name: str = "DynamicSearchEngine"
    list_path: str | None = None
    enabled: bool = True
    version: int = 1
    request: dict[str, object] = field(default_factory=dict)
    parsing: dict[str, object] = field(default_factory=dict)
    normalization: dict[str, object] = field(default_factory=dict)

    def endpoint(self, *, listing: bool = False) -> str:
        path = self.list_path if listing and self.list_path else self.search_path
        return urljoin(self.base_url.rstrip("/") + "/", path.lstrip("/"))

    def validate(self) -> list[str]:
        errors: list[str] = []
        if not self.source_id.strip():
            errors.append("source_id is required")
        if self.behavior not in SUPPORTED_BEHAVIORS:
            errors.append("behavior is not supported")
        if self.transport.upper() not in {"GET", "POST"}:
            errors.append("transport must be GET or POST")
        if self.parser.upper() not in {"HTML", "JSON"}:
            errors.append("parser must be HTML or JSON")
        if "{edition_id}" not in self.download_path_template:
            errors.append("download_path_template must contain {edition_id}")
        try:
            validate_url(self.base_url)
            validate_url(self.endpoint())
        except ValueError as exc:
            errors.append(str(exc))
        if self.behavior != "generic":
            return errors
        if self.parser.upper() == "HTML":
            for key in ("row_pattern", "edition_id_pattern", "date_pattern"):
                if not self.parsing.get(key):
                    errors.append(f"parsing.{key} is required for HTML")
        else:
            if not self.parsing.get("items_path"):
                errors.append("parsing.items_path is required for JSON")
        return errors

    def assert_valid(self) -> None:
        errors = self.validate()
        if errors:
            raise SourceConfigError("; ".join(errors))

    def public_dict(self) -> dict[str, object]:
        return {
            "source_id": self.source_id,
            "enabled": self.enabled,
            "version": self.version,
            "transport": self.transport.upper(),
            "parser": self.parser.upper(),
            "behavior": self.behavior,
            "base_url": self.base_url,
            "search_path": self.search_path,
            "list_path": self.list_path,
        }

    def build_download_url(self, edition_id: str) -> str:
        value = str(edition_id).strip()
        if not value or not value.isdigit():
            raise ValueError("Invalid numeric edition id")
        download_base = self.download_base_url or self.base_url
        url = urljoin(download_base.rstrip("/") + "/", self.download_path_template.format(edition_id=value).lstrip("/"))
        if urlparse(url).hostname != urlparse(download_base).hostname:
            raise ValueError("Download URL must use the configured download host")
        return validate_url(url)
