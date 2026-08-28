from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import shutil

from sqlalchemy.engine import make_url

from app.bootstrap.models import CompatibilityStatus, PreflightCheck


@dataclass(frozen=True)
class EnvironmentConfiguration:
    current_path: Path
    default_path: Path
    current_keys: frozenset[str]
    default_keys: frozenset[str]
    missing_keys: frozenset[str]
    extra_keys: frozenset[str]
    errors: tuple[str, ...]


def _read_env(path: Path) -> tuple[dict[str, str], list[str]]:
    values: dict[str, str] = {}
    errors: list[str] = []
    if not path.exists():
        return values, errors
    for number, raw_line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        if "=" not in line:
            errors.append(f"linha {number} não contém '='")
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if not key or not key.replace("_", "").isalnum():
            errors.append(f"linha {number} possui chave inválida")
            continue
        values[key] = value.strip()
    return values, errors


class ConfigurationInspector:
    def __init__(self, project_root: Path) -> None:
        self.project_root = project_root.resolve()
        self.current_path = self.project_root / ".env"
        self.default_path = self.project_root / ".env.example"

    def inspect(self) -> tuple[EnvironmentConfiguration, PreflightCheck]:
        defaults, default_errors = _read_env(self.default_path)
        current, current_errors = _read_env(self.current_path)
        errors = [*default_errors, *current_errors]
        database_url = current.get("DATABASE_URL") or defaults.get("DATABASE_URL")
        if database_url:
            try:
                make_url(database_url)
            except Exception:
                errors.append("DATABASE_URL possui formato inválido")

        snapshot = EnvironmentConfiguration(
            current_path=self.current_path,
            default_path=self.default_path,
            current_keys=frozenset(current),
            default_keys=frozenset(defaults),
            missing_keys=frozenset(defaults) - frozenset(current),
            extra_keys=frozenset(current) - frozenset(defaults),
            errors=tuple(errors),
        )
        details = {
            "default_config": str(self.default_path),
            "current_config": str(self.current_path),
            "migrated_config": None,
            "deprecated_config": [],
            "current_keys": sorted(snapshot.current_keys),
            "missing_keys": sorted(snapshot.missing_keys),
            "extra_keys": sorted(snapshot.extra_keys),
        }
        if errors:
            check = PreflightCheck(
                key="configuration",
                label="Environment Variables",
                status=CompatibilityStatus.CONFLICT,
                summary="A configuração existente contém erros estruturais.",
                blocking=True,
                details={**details, "errors": list(errors)},
                remediation="Corrija apenas as linhas indicadas; o arquivo existente não será substituído.",
            )
        elif not self.current_path.exists():
            check = PreflightCheck(
                key="configuration",
                label="Environment Variables",
                status=CompatibilityStatus.MIGRATION_REQUIRED,
                summary="Nenhum .env atual foi encontrado; os padrões podem ser copiados com segurança.",
                details=details,
            )
        elif snapshot.missing_keys:
            check = PreflightCheck(
                key="configuration",
                label="Environment Variables",
                status=CompatibilityStatus.REUSABLE,
                summary="O .env existente será preservado; chaves ausentes continuarão usando padrões.",
                details=details,
            )
        else:
            check = PreflightCheck(
                key="configuration",
                label="Environment Variables",
                status=CompatibilityStatus.COMPATIBLE,
                summary="Configuração atual compatível e preservada.",
                details=details,
            )
        return snapshot, check

    def database_url(self, fallback: str) -> str:
        current, _current_errors = _read_env(self.current_path)
        defaults, _default_errors = _read_env(self.default_path)
        return current.get("DATABASE_URL") or defaults.get("DATABASE_URL") or fallback

    def apply_safe_defaults(self) -> str | None:
        if self.current_path.exists() or not self.default_path.exists():
            return None
        shutil.copy2(self.default_path, self.current_path)
        return f"Configuração padrão copiada para {self.current_path}, sem sobrescrever arquivo existente."
