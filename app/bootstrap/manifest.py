from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import shutil
import uuid


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def default_state_directory() -> Path:
    configured = os.getenv("WEBCASH_STATE_DIR")
    if configured:
        return Path(configured).expanduser().resolve()
    if os.name == "nt" and os.getenv("LOCALAPPDATA"):
        return (Path(os.environ["LOCALAPPDATA"]) / "WebCash").resolve()
    if os.getenv("XDG_STATE_HOME"):
        return (Path(os.environ["XDG_STATE_HOME"]) / "webcash").resolve()
    if sys_platform() == "darwin":
        return (Path.home() / "Library" / "Application Support" / "WebCash").resolve()
    return (Path.home() / ".local" / "state" / "webcash").resolve()


def sys_platform() -> str:
    import sys

    return sys.platform


@dataclass
class InstallationManifest:
    application_version: str
    installation_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    schema_version: str | None = None
    config_version: int = 1
    python_version: str = ""
    project_root: str = ""
    database_path: str | None = None
    last_successful_start: str | None = None
    last_preflight: str | None = None
    last_migration: str | None = None
    last_backup: str | None = None
    migration_state: str = "IDLE"
    previous_project_roots: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> "InstallationManifest":
        allowed = set(cls.__dataclass_fields__)
        values = {key: value for key, value in payload.items() if key in allowed}
        return cls(**values)

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


class ManifestStore:
    def __init__(self, state_directory: Path | None = None) -> None:
        self.state_directory = (state_directory or default_state_directory()).resolve()
        self.path = self.state_directory / "installation.json"

    def load(self) -> tuple[InstallationManifest | None, str | None]:
        if not self.path.exists():
            return None, None
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("manifest root is not an object")
            return InstallationManifest.from_dict(payload), None
        except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
            return None, f"Manifesto inválido: {exc}"

    def save(self, manifest: InstallationManifest) -> None:
        self.state_directory.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            _current, error = self.load()
            if error:
                preserved = self.path.with_name(
                    f"installation.corrupt.{datetime.now(UTC).strftime('%Y%m%d%H%M%S')}.json"
                )
                shutil.copy2(self.path, preserved)
        temporary = self.path.with_suffix(".json.tmp")
        text = json.dumps(manifest.as_dict(), ensure_ascii=False, indent=2, sort_keys=True)
        temporary.write_text(text + "\n", encoding="utf-8")
        os.replace(temporary, self.path)
