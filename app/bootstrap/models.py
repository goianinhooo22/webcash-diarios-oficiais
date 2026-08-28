from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class CompatibilityStatus(str, Enum):
    COMPATIBLE = "COMPATIBLE"
    REUSABLE = "REUSABLE"
    MIGRATION_REQUIRED = "MIGRATION_REQUIRED"
    OUTDATED = "OUTDATED"
    CONFLICT = "CONFLICT"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class PreflightCheck:
    key: str
    label: str
    status: CompatibilityStatus
    summary: str
    blocking: bool = False
    details: dict[str, Any] = field(default_factory=dict)
    remediation: str | None = None

    def as_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["status"] = self.status.value
        return payload


@dataclass
class PreflightReport:
    application_version: str
    checks: list[PreflightCheck]
    actions: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    existing_compatible_instance: bool = False

    @property
    def ready(self) -> bool:
        return not any(check.blocking for check in self.checks)

    @property
    def status(self) -> str:
        return "READY" if self.ready else "BLOCKED"

    def get(self, key: str) -> PreflightCheck | None:
        return next((check for check in self.checks if check.key == key), None)

    def as_dict(self) -> dict[str, Any]:
        return {
            "application_version": self.application_version,
            "status": self.status,
            "ready": self.ready,
            "existing_compatible_instance": self.existing_compatible_instance,
            "checks": [check.as_dict() for check in self.checks],
            "actions": list(self.actions),
            "metadata": dict(self.metadata),
        }

    def render(self) -> str:
        width = max((len(check.label) for check in self.checks), default=20)
        lines = ["SYSTEM PREFLIGHT", "-" * 47]
        for check in self.checks:
            marker = "BLOCKED" if check.blocking else check.status.value
            lines.append(f"{check.label:<{width}}  {marker}")
            lines.append(f"  {check.summary}")
            if check.remediation:
                lines.append(f"  Ação: {check.remediation}")
        if self.actions:
            lines.extend(["", "SAFE ACTIONS"])
            lines.extend(f"- {action}" for action in self.actions)
        lines.extend(["", f"STATUS: {self.status}"])
        return "\n".join(lines)
