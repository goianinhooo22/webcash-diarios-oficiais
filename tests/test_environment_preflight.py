from __future__ import annotations

from pathlib import Path
import shutil
import sqlite3

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.bootstrap.database import DatabaseManager
from app.bootstrap.legacy import LegacyInstallationDiscovery
from app.bootstrap.manifest import InstallationManifest, ManifestStore
from app.bootstrap.models import CompatibilityStatus, PreflightCheck
from app.bootstrap.preflight import PreflightService
from app.bootstrap.system import PortObservation, SystemInspector
from app.database.models import Base, Source


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class StableSystemInspector(SystemInspector):
    def __init__(self, port: PortObservation | None = None) -> None:
        self.port_observation = port or PortObservation(available=True)

    def environment_checks(self, project_root: Path, state_directory: Path) -> list[PreflightCheck]:
        return [
            PreflightCheck(
                key="test_environment",
                label="Test Environment",
                status=CompatibilityStatus.COMPATIBLE,
                summary="Ambiente controlado de teste.",
            )
        ]

    def related_system_checks(self) -> list[PreflightCheck]:
        return []

    def observe_port(self, port: int) -> PortObservation:
        return self.port_observation


@pytest.fixture
def install_root(tmp_path: Path) -> Path:
    root = tmp_path / "install"
    root.mkdir()
    shutil.copy2(PROJECT_ROOT / "alembic.ini", root / "alembic.ini")
    shutil.copytree(PROJECT_ROOT / "alembic", root / "alembic")
    shutil.copy2(PROJECT_ROOT / ".env.example", root / ".env.example")
    shutil.copy2(PROJECT_ROOT / "requirements.txt", root / "requirements.txt")
    return root


def sqlite_url(path: Path) -> str:
    return f"sqlite:///{path.resolve().as_posix()}"


def make_service(
    install_root: Path,
    *,
    state_directory: Path | None = None,
    system_inspector: SystemInspector | None = None,
) -> PreflightService:
    return PreflightService(
        project_root=install_root,
        database_url=sqlite_url(install_root / "diarios.db"),
        state_directory=state_directory or install_root / ".state",
        system_inspector=system_inspector or StableSystemInspector(),
    )


def create_unversioned_current_database(path: Path) -> None:
    engine = create_engine(sqlite_url(path))
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(
            Source(
                id="preserved-source",
                code="PRESERVED",
                name="Fonte preservada",
                city="Palmas",
                state="TO",
                entity_type="PREFEITURA",
                official_url="https://example.test",
                adapter_name="configured",
            )
        )
        session.commit()
    engine.dispose()


def test_scenario_a_clean_machine_is_prepared_and_revalidated(install_root: Path) -> None:
    service = make_service(install_root)

    report = service.run(apply_safe=True)

    assert report.ready, report.render()
    assert (install_root / ".env").is_file()
    assert (install_root / "diarios.db").is_file()
    assert service.manifest_store.path.is_file()
    assert report.get("database").status == CompatibilityStatus.COMPATIBLE


def test_scenario_b_immediately_previous_installation_requires_migration(
    install_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    previous = install_root.parent / "legacy-webcash-040"
    (previous / "app").mkdir(parents=True)
    (previous / "app" / "version.py").write_text(
        'APPLICATION_VERSION = "0.4.1-beta"\n', encoding="utf-8"
    )
    (previous / "diarios.db").touch()
    monkeypatch.setenv("WEBCASH_LEGACY_PATHS", str(previous))

    installations = LegacyInstallationDiscovery(install_root, "0.4.4-beta").discover(None)

    assert len(installations) == 1
    assert installations[0].classification == CompatibilityStatus.MIGRATION_REQUIRED


def test_scenario_c_very_old_installation_is_classified_as_outdated(
    install_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    previous = install_root.parent / "legacy-webcash-010"
    (previous / "app").mkdir(parents=True)
    (previous / "app" / "version.py").write_text(
        'APPLICATION_VERSION = "0.1.0-beta"\n', encoding="utf-8"
    )
    (previous / ".env").write_text("DATABASE_URL=sqlite:///./diarios.db\n", encoding="utf-8")
    monkeypatch.setenv("WEBCASH_LEGACY_PATHS", str(previous))

    installations = LegacyInstallationDiscovery(install_root, "0.4.4-beta").discover(None)

    assert len(installations) == 1
    assert installations[0].classification == CompatibilityStatus.OUTDATED


def test_scenario_d_valid_legacy_database_is_backed_up_migrated_and_preserved(
    install_root: Path,
) -> None:
    database_path = install_root / "diarios.db"
    create_unversioned_current_database(database_path)
    service = make_service(install_root)

    report = service.run(apply_safe=True)

    assert report.ready, report.render()
    assert any("Recovery point" in action for action in report.actions)
    assert list((install_root / ".state" / "backups").glob("*.db"))
    engine = create_engine(sqlite_url(database_path))
    with engine.connect() as connection:
        assert connection.execute(
            text("SELECT name FROM sources WHERE id = 'preserved-source'")
        ).scalar_one() == "Fonte preservada"
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "004_monthly_retirement_search"
    engine.dispose()


def test_scenario_e_partially_compatible_configuration_is_preserved(install_root: Path) -> None:
    environment = install_root / ".env"
    original = "DATABASE_URL=sqlite:///./custom.db\nCUSTOM_TOKEN=preserve-me\n"
    environment.write_text(original, encoding="utf-8")

    report = make_service(install_root).run(apply_safe=False)

    assert report.get("configuration").status == CompatibilityStatus.REUSABLE
    assert environment.read_text(encoding="utf-8") == original


def test_scenario_f_occupied_api_port_is_a_critical_conflict(install_root: Path) -> None:
    inspector = StableSystemInspector(
        PortObservation(available=False, pid=1234, process_name="other.exe")
    )

    report = make_service(install_root, system_inspector=inspector).run(apply_safe=False)

    check = report.get("port")
    assert check.status == CompatibilityStatus.CONFLICT
    assert check.blocking
    assert check.details["pid"] == 1234


def test_scenario_g_old_running_instance_is_identified(install_root: Path) -> None:
    inspector = StableSystemInspector(
        PortObservation(
            available=False,
            pid=4321,
            process_name="python.exe",
            application="diarios-oficiais-search",
            version="0.4.1-beta",
        )
    )

    report = make_service(install_root, system_inspector=inspector).run(apply_safe=False)

    check = report.get("port")
    assert check.status == CompatibilityStatus.CONFLICT
    assert "instância anterior" in check.summary
    assert not report.existing_compatible_instance


def test_scenario_h_incompatible_virtual_environment_is_blocked(install_root: Path) -> None:
    virtual_environment = install_root / ".venv"
    virtual_environment.mkdir()
    (virtual_environment / ".webcash-requirements.sha256").write_text("obsolete", encoding="ascii")

    checks = SystemInspector().environment_checks(install_root, install_root / ".state")
    check = next(item for item in checks if item.key == "virtual_environment")

    assert check.status == CompatibilityStatus.OUTDATED
    assert check.blocking


def test_scenario_i_incomplete_or_unknown_migration_is_blocked(install_root: Path) -> None:
    database_path = install_root / "diarios.db"
    with sqlite3.connect(database_path) as connection:
        connection.execute("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)")
        connection.execute("INSERT INTO alembic_version VALUES ('999_interrupted')")

    inspection = DatabaseManager(
        install_root, sqlite_url(database_path), install_root / ".state"
    ).inspect()

    assert inspection.classification == CompatibilityStatus.CONFLICT
    assert inspection.blocking
    assert database_path.is_file()


def test_scenario_j_interrupted_update_is_revalidated_and_completed(install_root: Path) -> None:
    service = make_service(install_root)
    DatabaseManager(
        install_root, sqlite_url(install_root / "diarios.db"), install_root / ".state"
    ).apply_safe_migrations()
    manifest = InstallationManifest(
        application_version="0.4.1-beta",
        project_root=str(install_root),
        migration_state="IN_PROGRESS",
    )
    service.manifest_store.save(manifest)

    report = service.run(apply_safe=True)
    updated, error = service.manifest_store.load()

    assert report.ready
    assert error is None
    assert updated.installation_id == manifest.installation_id
    assert updated.migration_state == "IDLE"
    assert updated.application_version == "0.4.4-beta"


def test_scenario_k_repeated_installer_execution_is_idempotent(install_root: Path) -> None:
    service = make_service(install_root)
    first = service.run(apply_safe=True)
    first_manifest, _ = service.manifest_store.load()
    second = service.run(apply_safe=True)
    second_manifest, _ = service.manifest_store.load()

    assert first.ready and second.ready, second.render()
    assert first_manifest.installation_id == second_manifest.installation_id
    assert second.actions == []
    assert list((install_root / ".state" / "backups").glob("*.db")) == []


def test_scenario_l_unknown_old_files_are_reported_and_never_removed(install_root: Path) -> None:
    unknown = install_root / "configuration.legacy"
    unknown.write_text("unknown but important", encoding="utf-8")

    report = make_service(install_root).run(apply_safe=True)

    check = report.get("unknown_legacy_files")
    assert report.ready, report.render()
    assert check.status == CompatibilityStatus.UNKNOWN
    assert unknown.is_file()
    assert unknown.read_text(encoding="utf-8") == "unknown but important"


def test_manifest_known_configuration_and_database_are_adopted_without_overwrite(
    install_root: Path,
) -> None:
    previous = install_root.parent / "known-webcash-installation"
    previous.mkdir()
    previous_environment = "DATABASE_URL=sqlite:///./data/diarios.db\nCUSTOM_SETTING=keep\n"
    (previous / ".env").write_text(previous_environment, encoding="utf-8")
    previous_database = previous / "data" / "diarios.db"
    previous_database.parent.mkdir()
    create_unversioned_current_database(previous_database)
    state_directory = install_root / ".state"
    store = ManifestStore(state_directory)
    store.save(
        InstallationManifest(
            application_version="0.4.1-beta",
            project_root=str(previous),
            database_path=str(previous_database),
        )
    )

    report = PreflightService(
        project_root=install_root,
        database_url=None,
        state_directory=state_directory,
        system_inspector=StableSystemInspector(),
    ).run(apply_safe=True)

    assert report.ready, report.render()
    assert (install_root / ".env").read_text(encoding="utf-8") == previous_environment
    assert (install_root / "data" / "diarios.db").is_file()
    assert previous_database.is_file()
    assert any("Configuração existente copiada" in action for action in report.actions)
    assert any("Banco legado copiado" in action for action in report.actions)
