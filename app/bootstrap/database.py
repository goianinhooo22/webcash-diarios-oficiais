from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
from pathlib import Path
import sqlite3

from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from app.bootstrap.models import CompatibilityStatus, PreflightCheck


BASELINE_COLUMNS: dict[str, set[str]] = {
    "sources": {"id", "code", "name", "city", "state", "entity_type", "official_url", "adapter_name", "active", "status", "last_checked_at"},
    "editions": {"id", "source_id", "external_id", "edition_number", "publication_date", "original_url", "file_url", "file_hash", "content_hash", "downloaded_at", "indexed_at", "processing_status"},
    "publications": {"id", "edition_id", "agency", "title", "publication_type", "page_start", "page_end", "raw_text", "normalized_text", "original_url"},
    "searches": {"id", "user_id", "start_date", "end_date", "created_at", "updated_at", "status", "total_sources", "total_editions", "total_results", "progress_percentage"},
    "search_people": {"id", "search_id", "name", "normalized_name", "optional_registration"},
    "search_sources": {"id", "search_id", "source_id", "selected"},
    "search_results": {"id", "search_id", "person_id", "source_id", "edition_id", "publication_id", "original_name", "found_name", "normalized_found_name", "match_type", "similarity", "category", "act_effect", "ai_category", "ai_confidence", "publication_date", "page", "excerpt", "original_url", "reviewed", "review_status", "created_at"},
    "evidence": {"id", "result_id", "edition", "source", "page", "excerpt", "original_url", "file_hash", "captured_at"},
}

SEARCH_SOURCE_STATUS_COLUMNS = {"status", "error_type", "error_message", "processed_at"}
SOURCE_CONFIG_COLUMNS = {
    "source_id", "enabled", "version", "transport", "parser", "behavior",
    "base_url", "search_path", "list_path", "download_path_template",
    "download_base_url", "request_config", "parser_config", "normalization_config",
    "last_validation_status", "last_validation_error", "last_validated_at",
}
SEARCH_TYPE_COLUMNS = {"search_type"}


class MigrationBlockedError(RuntimeError):
    pass


@dataclass
class DatabaseInspection:
    database_url: str
    backend: str
    path: Path | None
    exists: bool
    integrity_ok: bool
    tables: set[str] = field(default_factory=set)
    columns: dict[str, set[str]] = field(default_factory=dict)
    current_revisions: tuple[str, ...] = ()
    expected_heads: tuple[str, ...] = ()
    inferred_legacy_revision: str | None = None
    classification: CompatibilityStatus = CompatibilityStatus.UNKNOWN
    blocking: bool = False
    summary: str = ""
    errors: list[str] = field(default_factory=list)

    @property
    def schema_version(self) -> str | None:
        if self.current_revisions:
            return ",".join(self.current_revisions)
        return self.inferred_legacy_revision

    def as_check(self) -> PreflightCheck:
        return PreflightCheck(
            key="database",
            label="Database Schema",
            status=self.classification,
            summary=self.summary,
            blocking=self.blocking,
            details={
                "backend": self.backend,
                "path": str(self.path) if self.path else None,
                "exists": self.exists,
                "integrity_ok": self.integrity_ok,
                "current_revisions": list(self.current_revisions),
                "expected_heads": list(self.expected_heads),
                "inferred_legacy_revision": self.inferred_legacy_revision,
                "tables": sorted(self.tables),
                "errors": list(self.errors),
            },
            remediation=(
                "Revise o diagnóstico e restaure um backup; nenhum banco será apagado ou recriado."
                if self.blocking
                else None
            ),
        )


@dataclass(frozen=True)
class MigrationOutcome:
    inspection: DatabaseInspection
    backup_path: Path | None
    actions: tuple[str, ...]


class DatabaseManager:
    def __init__(self, project_root: Path, database_url: str, state_directory: Path) -> None:
        self.project_root = project_root.resolve()
        self.database_url = database_url
        self.state_directory = state_directory.resolve()
        self.alembic_ini = self.project_root / "alembic.ini"

    def sqlite_path(self) -> Path | None:
        url = make_url(self.database_url)
        if url.get_backend_name() != "sqlite" or not url.database or url.database == ":memory:":
            return None
        path = Path(url.database)
        return path.resolve() if path.is_absolute() else (self.project_root / path).resolve()

    def connection_url(self) -> str:
        url = make_url(self.database_url)
        path = self.sqlite_path()
        if path is None:
            return self.database_url
        return url.set(database=path.as_posix()).render_as_string(hide_password=False)

    def _alembic_config(self) -> Config:
        config = Config(str(self.alembic_ini))
        config.set_main_option("script_location", str(self.project_root / "alembic"))
        connection_url = self.connection_url()
        config.set_main_option("sqlalchemy.url", connection_url.replace("%", "%%"))
        config.attributes["database_url"] = connection_url
        return config

    def expected_heads(self) -> tuple[str, ...]:
        script = ScriptDirectory.from_config(self._alembic_config())
        return tuple(sorted(script.get_heads()))

    def known_revisions(self) -> set[str]:
        script = ScriptDirectory.from_config(self._alembic_config())
        return {str(revision.revision) for revision in script.walk_revisions()}

    def inspect(self) -> DatabaseInspection:
        try:
            url = make_url(self.database_url)
            backend = url.get_backend_name()
            path = self.sqlite_path()
            exists = path.exists() if path is not None else True
            expected = self.expected_heads()
        except Exception as exc:
            return DatabaseInspection(
                database_url=self.database_url,
                backend="unknown",
                path=None,
                exists=False,
                integrity_ok=False,
                classification=CompatibilityStatus.CONFLICT,
                blocking=True,
                summary="A configuração do banco ou das migrations não pôde ser carregada.",
                errors=[str(exc)],
            )

        if path is not None and not exists:
            return DatabaseInspection(
                database_url=self.database_url,
                backend=backend,
                path=path,
                exists=False,
                integrity_ok=True,
                expected_heads=expected,
                classification=CompatibilityStatus.MIGRATION_REQUIRED,
                blocking=True,
                summary="Banco novo: o schema precisa ser criado pelo Alembic.",
            )

        engine = create_engine(self.connection_url(), pool_pre_ping=True)
        try:
            inspector = inspect(engine)
            tables = set(inspector.get_table_names())
            columns = {
                table: {str(column["name"]) for column in inspector.get_columns(table)}
                for table in tables
            }
            integrity_ok = True
            errors: list[str] = []
            if backend == "sqlite" and tables:
                with engine.connect() as connection:
                    result = str(connection.execute(text("PRAGMA quick_check")).scalar() or "")
                    integrity_ok = result.lower() == "ok"
                    if not integrity_ok:
                        errors.append(f"SQLite quick_check: {result}")
            with engine.connect() as connection:
                context = MigrationContext.configure(connection)
                current = tuple(sorted(context.get_current_heads()))
        except Exception as exc:
            return DatabaseInspection(
                database_url=self.database_url,
                backend=backend,
                path=path,
                exists=exists,
                integrity_ok=False,
                expected_heads=expected,
                classification=CompatibilityStatus.CONFLICT,
                blocking=True,
                summary="Não foi possível inspecionar o banco existente.",
                errors=[str(exc)],
            )
        finally:
            engine.dispose()

        inspection = DatabaseInspection(
            database_url=self.database_url,
            backend=backend,
            path=path,
            exists=exists,
            integrity_ok=integrity_ok,
            tables=tables,
            columns=columns,
            current_revisions=current,
            expected_heads=expected,
            errors=errors,
        )
        if not integrity_ok:
            inspection.classification = CompatibilityStatus.CONFLICT
            inspection.blocking = True
            inspection.summary = "A verificação de integridade do banco falhou."
            return inspection

        if not tables:
            inspection.classification = CompatibilityStatus.MIGRATION_REQUIRED
            inspection.blocking = True
            inspection.summary = "Banco vazio: o schema precisa ser criado pelo Alembic."
            return inspection

        if current:
            unknown = set(current) - self.known_revisions()
            if unknown:
                inspection.classification = CompatibilityStatus.CONFLICT
                inspection.blocking = True
                inspection.summary = "O banco aponta para uma migration desconhecida."
                inspection.errors.append(f"Revisions desconhecidas: {', '.join(sorted(unknown))}")
                return inspection
            if current == expected and self._current_schema_compatible(columns):
                inspection.classification = CompatibilityStatus.COMPATIBLE
                inspection.summary = "Banco íntegro e no head esperado do Alembic."
                return inspection
            if not self._baseline_compatible(columns):
                inspection.classification = CompatibilityStatus.CONFLICT
                inspection.blocking = True
                inspection.summary = "O schema versionado está incompleto ou divergente."
                inspection.errors.extend(self._baseline_errors(columns))
                return inspection
            inspection.classification = CompatibilityStatus.MIGRATION_REQUIRED
            inspection.blocking = True
            inspection.summary = "Existem migrations pendentes e um backup é obrigatório."
            return inspection

        inferred = self._infer_legacy_revision(columns)
        inspection.inferred_legacy_revision = inferred
        if inferred:
            inspection.classification = CompatibilityStatus.MIGRATION_REQUIRED
            inspection.blocking = True
            inspection.summary = (
                f"Banco legado compatível detectado; baseline {inferred} pode ser registrada "
                "somente após backup."
            )
        else:
            inspection.classification = CompatibilityStatus.CONFLICT
            inspection.blocking = True
            inspection.summary = "Banco legado incompatível; migração automática bloqueada."
            inspection.errors.extend(self._baseline_errors(columns))
        return inspection

    def apply_safe_migrations(self) -> MigrationOutcome:
        before = self.inspect()
        if before.classification == CompatibilityStatus.COMPATIBLE:
            return MigrationOutcome(before, None, ())
        if before.classification == CompatibilityStatus.CONFLICT:
            raise MigrationBlockedError(before.summary)
        if before.backend != "sqlite" and before.tables:
            raise MigrationBlockedError(
                "Banco não-SQLite existente requer backup externo confirmado antes da migration."
            )

        actions: list[str] = []
        backup_path: Path | None = None
        if before.path is not None and before.path.exists() and before.tables:
            backup_path = self._backup_sqlite(before.path)
            actions.append(f"Recovery point verificado em {backup_path}")

        config = self._alembic_config()
        if before.inferred_legacy_revision:
            command.stamp(config, before.inferred_legacy_revision)
            actions.append(f"Baseline legado registrado como {before.inferred_legacy_revision}")
        command.upgrade(config, "head")
        actions.append("Alembic atualizado até o head configurado")

        after = self.inspect()
        if after.classification != CompatibilityStatus.COMPATIBLE:
            raise MigrationBlockedError(
                f"Validação pós-migration falhou. Recovery point: {backup_path or 'não aplicável'}"
            )
        return MigrationOutcome(after, backup_path, tuple(actions))

    def _backup_sqlite(self, source: Path) -> Path:
        self.state_directory.mkdir(parents=True, exist_ok=True)
        backup_directory = self.state_directory / "backups"
        backup_directory.mkdir(parents=True, exist_ok=True)
        digest = self._sha256(source)[:12]
        head = "-".join(self.expected_heads())
        destination = backup_directory / f"{source.stem}-{digest}-before-{head}.db"
        if not destination.exists():
            with sqlite3.connect(source) as source_db, sqlite3.connect(destination) as backup_db:
                source_db.backup(backup_db)
        with sqlite3.connect(destination) as connection:
            result = str(connection.execute("PRAGMA quick_check").fetchone()[0])
        if result.lower() != "ok":
            raise MigrationBlockedError("O recovery point SQLite falhou na validação de integridade.")
        return destination

    @staticmethod
    def _sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def _baseline_compatible(columns: dict[str, set[str]]) -> bool:
        return all(required <= columns.get(table, set()) for table, required in BASELINE_COLUMNS.items())

    @staticmethod
    def _baseline_errors(columns: dict[str, set[str]]) -> list[str]:
        errors: list[str] = []
        for table, required in BASELINE_COLUMNS.items():
            if table not in columns:
                errors.append(f"Tabela ausente: {table}")
                continue
            missing = required - columns[table]
            if missing:
                errors.append(f"{table}: colunas ausentes {', '.join(sorted(missing))}")
        return errors

    def _current_schema_compatible(self, columns: dict[str, set[str]]) -> bool:
        return (
            self._baseline_compatible(columns)
            and SEARCH_SOURCE_STATUS_COLUMNS <= columns.get("search_sources", set())
            and SOURCE_CONFIG_COLUMNS <= columns.get("source_configs", set())
            and SEARCH_TYPE_COLUMNS <= columns.get("searches", set())
        )

    def _infer_legacy_revision(self, columns: dict[str, set[str]]) -> str | None:
        if not self._baseline_compatible(columns):
            return None
        search_status_ready = SEARCH_SOURCE_STATUS_COLUMNS <= columns.get("search_sources", set())
        source_config_ready = SOURCE_CONFIG_COLUMNS <= columns.get("source_configs", set())
        search_type_ready = SEARCH_TYPE_COLUMNS <= columns.get("searches", set())
        if source_config_ready and search_status_ready and search_type_ready:
            return "004_monthly_retirement_search"
        if source_config_ready and search_status_ready:
            return "003_source_configs"
        if "source_configs" in columns and not source_config_ready:
            return None
        if search_status_ready:
            return "002_search_source_status"
        if columns.get("search_sources", set()) & SEARCH_SOURCE_STATUS_COLUMNS:
            return None
        return "001_initial_schema"
