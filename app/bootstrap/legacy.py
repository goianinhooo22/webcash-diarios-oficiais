from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import re

from app.bootstrap.manifest import InstallationManifest
from app.bootstrap.models import CompatibilityStatus, PreflightCheck


@dataclass(frozen=True)
class LegacyInstallation:
    root: Path
    version: str | None
    database_files: tuple[Path, ...]
    has_environment: bool
    virtual_environments: tuple[Path, ...]
    classification: CompatibilityStatus


class LegacyInstallationDiscovery:
    def __init__(self, project_root: Path, application_version: str) -> None:
        self.project_root = project_root.resolve()
        self.application_version = application_version

    def discover(self, manifest: InstallationManifest | None) -> list[LegacyInstallation]:
        candidates: set[Path] = set()
        if manifest and manifest.project_root:
            candidates.add(Path(manifest.project_root).expanduser().resolve())
            candidates.update(Path(path).expanduser().resolve() for path in manifest.previous_project_roots)
        configured = os.getenv("WEBCASH_LEGACY_PATHS", "")
        candidates.update(
            Path(value).expanduser().resolve()
            for value in configured.split(os.pathsep)
            if value.strip()
        )
        parent = self.project_root.parent
        try:
            for sibling in parent.iterdir():
                if sibling.is_dir() and "webcash" in sibling.name.casefold():
                    candidates.add(sibling.resolve())
        except OSError:
            pass

        installations: list[LegacyInstallation] = []
        for root in sorted(candidates, key=lambda path: str(path).casefold()):
            if root == self.project_root or not root.exists():
                continue
            databases = tuple(
                path for path in (root / "diarios.db", root / "data" / "diarios.db") if path.is_file()
            )
            virtual_environments = tuple(
                path for path in (root / ".venv", root / "venv") if path.is_dir()
            )
            has_environment = (root / ".env").is_file()
            version = self._read_version(root)
            if not databases and not virtual_environments and not has_environment and version is None:
                continue
            installations.append(
                LegacyInstallation(
                    root=root,
                    version=version,
                    database_files=databases,
                    has_environment=has_environment,
                    virtual_environments=virtual_environments,
                    classification=self._classify(version),
                )
            )
        return installations

    def as_check(
        self,
        installations: list[LegacyInstallation],
        *,
        selection_required: bool,
    ) -> PreflightCheck:
        database_roots = [item for item in installations if item.database_files]
        ambiguous = selection_required and len(database_roots) > 1
        if ambiguous:
            status = CompatibilityStatus.CONFLICT
            summary = "Mais de uma instalação anterior com banco foi encontrada; adoção automática bloqueada."
        elif installations:
            status = max(
                (item.classification for item in installations),
                key=lambda value: list(CompatibilityStatus).index(value),
            )
            summary = f"{len(installations)} instalação(ões) anterior(es) encontrada(s)."
        else:
            status = CompatibilityStatus.COMPATIBLE
            summary = "Nenhuma instalação anterior conhecida foi encontrada."
        return PreflightCheck(
            key="legacy_installations",
            label="Previous Installation",
            status=status,
            summary=summary,
            blocking=ambiguous,
            details={
                "installations": [
                    {
                        "root": str(item.root),
                        "version": item.version,
                        "databases": [str(path) for path in item.database_files],
                        "environment": item.has_environment,
                        "virtual_environments": [str(path) for path in item.virtual_environments],
                        "classification": item.classification.value,
                    }
                    for item in installations
                ]
            },
            remediation=(
                "Escolha explicitamente uma origem com --adopt-legacy; nenhuma instalação foi removida."
                if ambiguous
                else None
            ),
        )

    def unknown_files_check(self) -> PreflightCheck:
        patterns = ("*.old", "*.bak", "*.legacy", "*.tmp")
        files = sorted(
            {path.resolve() for pattern in patterns for path in self.project_root.glob(pattern)}
        )
        if files:
            return PreflightCheck(
                key="unknown_legacy_files",
                label="Unknown Legacy Files",
                status=CompatibilityStatus.UNKNOWN,
                summary="Arquivos antigos desconhecidos foram preservados.",
                details={"files": [str(path) for path in files]},
            )
        return PreflightCheck(
            key="unknown_legacy_files",
            label="Unknown Legacy Files",
            status=CompatibilityStatus.COMPATIBLE,
            summary="Nenhum arquivo legado desconhecido foi encontrado no diretório atual.",
        )

    def _classify(self, version: str | None) -> CompatibilityStatus:
        current = self._version_tuple(self.application_version)
        previous = self._version_tuple(version or "")
        if not previous:
            return CompatibilityStatus.UNKNOWN
        if previous == current:
            return CompatibilityStatus.REUSABLE
        if previous[:2] == current[:2] or (current and previous and previous < current):
            return CompatibilityStatus.MIGRATION_REQUIRED if previous >= (0, 3, 0) else CompatibilityStatus.OUTDATED
        return CompatibilityStatus.UNKNOWN

    @staticmethod
    def _read_version(root: Path) -> str | None:
        for path in (root / "app" / "version.py", root / "app" / "main.py", root / "README.md"):
            if not path.is_file():
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")[:10000]
            except OSError:
                continue
            match = re.search(r"(?:APPLICATION_VERSION\s*=\s*[\"']|version[=:]\s*[\"']?|Versão atual:\s*\*\*)(v?\d+\.\d+\.\d+(?:-beta)?)", text, re.IGNORECASE)
            if match:
                return match.group(1).lstrip("v")
        return None

    @staticmethod
    def _version_tuple(value: str) -> tuple[int, int, int] | tuple[()]:
        match = re.search(r"(\d+)\.(\d+)\.(\d+)", value)
        return tuple(int(part) for part in match.groups()) if match else ()
