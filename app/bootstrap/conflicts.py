from __future__ import annotations

from dataclasses import dataclass

from app.bootstrap.models import PreflightCheck
from app.bootstrap.system import SystemInspector


@dataclass(frozen=True)
class ConflictScan:
    checks: tuple[PreflightCheck, ...]
    existing_compatible_instance: bool = False


class ConflictScanner:
    """Collects read-only runtime conflict checks without performing remediation."""

    def __init__(self, system_inspector: SystemInspector) -> None:
        self.system_inspector = system_inspector

    def scan(
        self,
        *,
        port: int,
        application_version: str,
        check_port: bool = True,
    ) -> ConflictScan:
        checks = list(self.system_inspector.related_system_checks())
        existing_instance = False
        if check_port:
            port_check, existing_instance = self.system_inspector.inspect_port(
                port, application_version
            )
            checks.append(port_check)
        return ConflictScan(tuple(checks), existing_instance)
