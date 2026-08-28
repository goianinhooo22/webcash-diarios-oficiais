from __future__ import annotations

from dataclasses import replace
import hashlib
import json
import logging
from pathlib import Path
import shutil
import sqlite3
import sys

from app.bootstrap.configuration import ConfigurationInspector
from app.bootstrap.conflicts import ConflictScanner
from app.bootstrap.database import DatabaseInspection, DatabaseManager, MigrationBlockedError
from app.bootstrap.legacy import LegacyInstallationDiscovery
from app.bootstrap.manifest import InstallationManifest, ManifestStore, utc_now
from app.bootstrap.migration import MigrationManager
from app.bootstrap.models import CompatibilityStatus, PreflightCheck, PreflightReport
from app.bootstrap.system import SystemInspector, build_system_inspector
from app.search_engine.source_config_service import BUILTIN_CONFIGS, SourceConfigService
from app.version import APPLICATION_VERSION, CONFIG_VERSION


logger = logging.getLogger("app.bootstrap.preflight")


class PreflightService:
    def __init__(
        self,
        *,
        project_root: Path,
        database_url: str | None,
        state_directory: Path,
        port: int = 8000,
        system_inspector: SystemInspector | None = None,
        application_version: str = APPLICATION_VERSION,
    ) -> None:
        self.project_root = project_root.resolve()
        self.database_url_override = database_url
        self.state_directory = state_directory.resolve()
        self.port = port
        self.system_inspector = system_inspector or build_system_inspector()
        self.application_version = application_version
        self.manifest_store = ManifestStore(self.state_directory)
        self.configuration = ConfigurationInspector(self.project_root)

    def run(
        self,
        *,
        apply_safe: bool = False,
        check_port: bool = True,
        adopt_legacy: Path | None = None,
    ) -> PreflightReport:
        actions: list[str] = []
        manifest, manifest_error = self.manifest_store.load()
        database_url = self.database_url_override or self.configuration.database_url(
            "sqlite:///./diarios.db"
        )
        database = DatabaseManager(self.project_root, database_url, self.state_directory)
        database_state = database.inspect()
        config_state, config_check = self.configuration.inspect()
        legacy_discovery = LegacyInstallationDiscovery(self.project_root, self.application_version)
        legacy_installations = legacy_discovery.discover(manifest)
        migration_manager = MigrationManager(self.application_version)

        checks = self.system_inspector.environment_checks(self.project_root, self.state_directory)
        conflict_scan = ConflictScanner(self.system_inspector).scan(
            port=self.port,
            application_version=self.application_version,
            check_port=check_port,
        )
        checks.extend(conflict_scan.checks)
        existing_instance = conflict_scan.existing_compatible_instance
        checks.extend(
            [
                config_check,
                self._source_configuration_check(),
                self._manifest_check(manifest, manifest_error),
                migration_manager.as_check(manifest.application_version if manifest else None),
                legacy_discovery.as_check(
                    legacy_installations,
                    selection_required=(
                        adopt_legacy is None
                        and database_state.path is not None
                        and not database_state.path.exists()
                    ),
                ),
                legacy_discovery.unknown_files_check(),
                database_state.as_check(),
            ]
        )

        report = PreflightReport(
            application_version=self.application_version,
            checks=checks,
            actions=actions,
            metadata={
                "project_root": str(self.project_root),
                "state_directory": str(self.state_directory),
                "database_url_redacted": self._redact_database_url(database_url),
                "diagnosed_at": utc_now(),
            },
            existing_compatible_instance=existing_instance,
        )
        if not apply_safe or existing_instance:
            self._log_report(report, persist=False)
            return report

        hard_blockers = [
            check
            for check in report.checks
            if check.blocking and check.key not in {"database", "installation_manifest"}
        ]
        if hard_blockers:
            self._log_report(report, persist=True)
            return report

        previous_environment = self._configuration_candidate(manifest, adopt_legacy)
        config_action = self._copy_environment(previous_environment)
        if config_action is None:
            config_action = self.configuration.apply_safe_defaults()
        if config_action:
            actions.append(config_action)

        _config_state, config_check = self.configuration.inspect()
        self._replace_check(report.checks, "configuration", config_check)
        if config_check.blocking:
            report.actions = actions
            self._log_report(report, persist=True)
            return report

        database_url = self.database_url_override or self.configuration.database_url(
            "sqlite:///./diarios.db"
        )
        report.metadata["database_url_redacted"] = self._redact_database_url(database_url)
        database = DatabaseManager(self.project_root, database_url, self.state_directory)

        try:
            target = database.sqlite_path()
            previous_database = self._manifest_database_candidate(manifest, target)
            if adopt_legacy is not None:
                actions.append(self._adopt_legacy_database(adopt_legacy, database))
            elif previous_database is not None:
                actions.append(self._copy_database(previous_database, target))

            database_state = database.inspect()
            if database_state.classification == CompatibilityStatus.MIGRATION_REQUIRED:
                working_manifest = self._build_manifest(manifest, database_state)
                working_manifest.migration_state = "IN_PROGRESS"
                working_manifest.last_preflight = utc_now()
                self.manifest_store.save(working_manifest)
                outcome = database.apply_safe_migrations()
                actions.extend(outcome.actions)
                database_state = outcome.inspection
                manifest = working_manifest
                manifest.last_migration = utc_now()
                manifest.last_backup = str(outcome.backup_path) if outcome.backup_path else None
            elif database_state.classification == CompatibilityStatus.CONFLICT:
                raise MigrationBlockedError(database_state.summary)
        except (OSError, sqlite3.Error, MigrationBlockedError, ValueError) as exc:
            database_state = database.inspect()
            failure = replace(
                database_state.as_check(),
                status=CompatibilityStatus.CONFLICT,
                summary=f"Preparação segura do banco falhou: {exc}",
                blocking=True,
                remediation="Use o recovery point informado e execute `python -m app doctor`.",
            )
            self._replace_check(report.checks, "database", failure)
            report.actions = actions
            self._log_report(report, persist=True)
            return report

        _config_state, config_check = self.configuration.inspect()
        self._replace_check(report.checks, "configuration", config_check)
        self._replace_check(report.checks, "database", database_state.as_check())
        manifest = self._build_manifest(manifest, database_state)
        manifest.migration_state = "IDLE"
        manifest.last_preflight = utc_now()
        try:
            self.manifest_store.save(manifest)
        except OSError as exc:
            self._replace_check(
                report.checks,
                "installation_manifest",
                PreflightCheck(
                    key="installation_manifest",
                    label="Installation Manifest",
                    status=CompatibilityStatus.CONFLICT,
                    summary=f"O estado persistente não pôde ser gravado: {exc}",
                    blocking=True,
                    details={"path": str(self.manifest_store.path)},
                    remediation="Libere escrita no diretório de estado ou configure WEBCASH_STATE_DIR.",
                ),
            )
            report.actions = actions
            self._log_report(report, persist=True)
            return report
        self._replace_check(
            report.checks,
            "installation_manifest",
            self._manifest_check(manifest, None),
        )
        self._replace_check(
            report.checks,
            "application_migration",
            migration_manager.as_check(manifest.application_version),
        )
        report.actions = actions
        self._log_report(report, persist=True)
        return report

    def record_successful_start(self) -> None:
        manifest, _error = self.manifest_store.load()
        database_state = DatabaseManager(
            self.project_root,
            self.database_url_override
            or self.configuration.database_url("sqlite:///./diarios.db"),
            self.state_directory,
        ).inspect()
        manifest = self._build_manifest(manifest, database_state)
        manifest.last_successful_start = utc_now()
        manifest.migration_state = "IDLE"
        self.manifest_store.save(manifest)

    def _build_manifest(
        self,
        current: InstallationManifest | None,
        database: DatabaseInspection,
    ) -> InstallationManifest:
        manifest = current or InstallationManifest(application_version=self.application_version)
        previous_root = manifest.project_root
        if previous_root and Path(previous_root).resolve() != self.project_root:
            roots = [*manifest.previous_project_roots, previous_root]
            manifest.previous_project_roots = list(dict.fromkeys(roots))
        manifest.application_version = self.application_version
        manifest.schema_version = database.schema_version
        manifest.config_version = CONFIG_VERSION
        manifest.python_version = sys.version.split()[0]
        manifest.project_root = str(self.project_root)
        manifest.database_path = str(database.path) if database.path else None
        return manifest

    def _manifest_check(
        self,
        manifest: InstallationManifest | None,
        error: str | None,
    ) -> PreflightCheck:
        if error:
            return PreflightCheck(
                key="installation_manifest",
                label="Installation Manifest",
                status=CompatibilityStatus.UNKNOWN,
                summary="Manifesto corrompido será preservado; a descoberta real continuará.",
                details={"error": error, "path": str(self.manifest_store.path)},
            )
        if manifest is None:
            return PreflightCheck(
                key="installation_manifest",
                label="Installation Manifest",
                status=CompatibilityStatus.MIGRATION_REQUIRED,
                summary="Manifesto ainda não existe e poderá ser criado após validação.",
                details={"path": str(self.manifest_store.path)},
            )
        if manifest.migration_state == "IN_PROGRESS":
            return PreflightCheck(
                key="installation_manifest",
                label="Installation Manifest",
                status=CompatibilityStatus.MIGRATION_REQUIRED,
                summary="Uma atualização anterior foi interrompida e precisa ser revalidada.",
                blocking=True,
                details={"installation_id": manifest.installation_id},
            )
        status = (
            CompatibilityStatus.COMPATIBLE
            if manifest.application_version == self.application_version
            else CompatibilityStatus.MIGRATION_REQUIRED
        )
        return PreflightCheck(
            key="installation_manifest",
            label="Installation Manifest",
            status=status,
            summary=(
                "Manifesto consistente com a versão atual."
                if status == CompatibilityStatus.COMPATIBLE
                else f"Manifesto da versão {manifest.application_version} será atualizado após validação."
            ),
            details={
                "installation_id": manifest.installation_id,
                "schema_version": manifest.schema_version,
                "config_version": manifest.config_version,
                "project_root": manifest.project_root,
                "last_successful_start": manifest.last_successful_start,
                "last_migration": manifest.last_migration,
            },
        )

    @staticmethod
    def _source_configuration_check() -> PreflightCheck:
        service = SourceConfigService()
        invalid: dict[str, list[str]] = {}
        for source_id in sorted(BUILTIN_CONFIGS):
            validation = service.validate(source_id)
            if not validation["valid"]:
                invalid[source_id] = list(validation["errors"])
        return PreflightCheck(
            key="source_configuration",
            label="Source Configuration",
            status=(
                CompatibilityStatus.CONFLICT
                if invalid
                else CompatibilityStatus.COMPATIBLE
            ),
            summary=(
                f"Configuração inválida em {len(invalid)} fonte(s)."
                if invalid
                else f"{len(BUILTIN_CONFIGS)} configurações de fonte validadas."
            ),
            blocking=bool(invalid),
            details={"source_ids": sorted(BUILTIN_CONFIGS), "errors": invalid},
            remediation=(
                "Corrija as configurações indicadas antes de liberar o Motor Central."
                if invalid
                else None
            ),
        )

    def _manifest_database_candidate(
        self,
        manifest: InstallationManifest | None,
        target: Path | None,
    ) -> Path | None:
        if target is None or target.exists() or manifest is None or not manifest.database_path:
            return None
        candidate = Path(manifest.database_path).expanduser().resolve()
        return candidate if candidate.is_file() and candidate != target else None

    def _configuration_candidate(
        self,
        manifest: InstallationManifest | None,
        adopted_root: Path | None,
    ) -> Path | None:
        if self.configuration.current_path.exists():
            return None
        roots: list[Path] = []
        if adopted_root is not None:
            roots.append(adopted_root.expanduser().resolve())
        if manifest and manifest.project_root:
            roots.append(Path(manifest.project_root).expanduser().resolve())
        for root in roots:
            candidate = root / ".env"
            if candidate.is_file() and candidate.resolve() != self.configuration.current_path:
                return candidate.resolve()
        return None

    def _copy_environment(self, source: Path | None) -> str | None:
        if source is None or self.configuration.current_path.exists():
            return None
        shutil.copy2(source, self.configuration.current_path)
        return (
            f"Configuração existente copiada de {source} para "
            f"{self.configuration.current_path}; a origem foi preservada."
        )

    def _adopt_legacy_database(self, legacy_root: Path, database: DatabaseManager) -> str:
        target = database.sqlite_path()
        if target is None:
            raise MigrationBlockedError("Adoção automática é suportada apenas para SQLite.")
        root = legacy_root.expanduser().resolve()
        candidates = [path for path in (root / "diarios.db", root / "data" / "diarios.db") if path.is_file()]
        if len(candidates) != 1:
            raise MigrationBlockedError("A origem escolhida deve conter exatamente um banco conhecido.")
        source_manager = DatabaseManager(
            self.project_root,
            self._sqlite_url(candidates[0]),
            self.state_directory,
        )
        if source_manager.inspect().classification == CompatibilityStatus.CONFLICT:
            raise MigrationBlockedError("O banco legado escolhido é incompatível e foi preservado.")
        return self._copy_database(candidates[0], target)

    def _copy_database(self, source: Path, target: Path | None) -> str:
        if target is None:
            raise MigrationBlockedError("Destino SQLite não disponível.")
        if target.exists():
            raise MigrationBlockedError("O banco atual já existe; adoção não pode sobrescrevê-lo.")
        target.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(source) as source_db, sqlite3.connect(target) as target_db:
            source_db.backup(target_db)
        if self._database_digest(source) == "":
            raise MigrationBlockedError("Não foi possível validar a origem legada.")
        with sqlite3.connect(target) as connection:
            result = str(connection.execute("PRAGMA quick_check").fetchone()[0])
        if result.lower() != "ok":
            target.unlink(missing_ok=True)
            raise MigrationBlockedError("A cópia do banco legado falhou na integridade.")
        return f"Banco legado copiado de {source} para {target}; a origem foi preservada."

    @staticmethod
    def _database_digest(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def _sqlite_url(path: Path) -> str:
        return f"sqlite:///{path.resolve().as_posix()}"

    @staticmethod
    def _replace_check(checks: list[PreflightCheck], key: str, replacement: PreflightCheck) -> None:
        for index, check in enumerate(checks):
            if check.key == key:
                checks[index] = replacement
                return
        checks.append(replacement)

    def _log_report(self, report: PreflightReport, *, persist: bool) -> None:
        for check in report.checks:
            logger.info("[PRECHECK] %s %s - %s", check.key, check.status.value, check.summary)
        if not persist:
            return
        log_directory = self.state_directory / "logs"
        payload = {
            "timestamp": utc_now(),
            "application_version": report.application_version,
            "status": report.status,
            "checks": [
                {
                    "key": check.key,
                    "status": check.status.value,
                    "blocking": check.blocking,
                    "summary": check.summary,
                }
                for check in report.checks
            ],
            "actions": report.actions,
        }
        try:
            log_directory.mkdir(parents=True, exist_ok=True)
            with (log_directory / "preflight.log").open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(payload, ensure_ascii=False) + "\n")
        except OSError as exc:
            logger.error("[PRECHECK] diagnóstico não pôde ser persistido: %s", exc)

    @staticmethod
    def _redact_database_url(database_url: str) -> str:
        try:
            from sqlalchemy.engine import make_url

            return make_url(database_url).render_as_string(hide_password=True)
        except Exception:
            return "<invalid>"
