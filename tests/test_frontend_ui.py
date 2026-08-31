from pathlib import Path

from fastapi.responses import FileResponse

from app.main import FRONTEND_INDEX, app, application_ui


def test_application_ui_serves_the_frontend_index() -> None:
    response = application_ui()

    assert isinstance(response, FileResponse)
    assert Path(response.path) == FRONTEND_INDEX


def test_frontend_exposes_the_complete_search_flow() -> None:
    content = FRONTEND_INDEX.read_text(encoding="utf-8")

    assert 'id="searchForm"' in content
    assert 'id="names"' in content
    assert 'id="startDate"' in content
    assert 'id="endDate"' in content
    assert 'id="sourceList"' in content
    assert 'value="MONTHLY_RETIREMENT"' in content
    assert 'id="retirementMonth"' in content
    assert 'id="retirementSource"' in content
    assert "/api/searches/retirements" in content
    assert "Selecione o convênio específico da pesquisa" in content
    assert 'id="resultsSection"' in content
    assert 'id="progressPanel"' in content
    assert 'id="searchProgress"' in content
    assert "/api/sources/coverage" in content
    assert "/api/searches" in content
    assert "pollSearch" in content
    assert "Já existe uma pesquisa em andamento" in content
    assert "WebCash 0.4.5 Beta" in content
    assert "0.4.4 Beta" not in content


def test_application_is_identified_as_version_045() -> None:
    assert app.version == "0.4.5-beta"


def test_windows_starter_prepares_dependencies_database_and_local_server() -> None:
    project_root = FRONTEND_INDEX.parent.parent
    batch_file = project_root / "iniciar_webcash.bat"
    powershell_file = project_root / "scripts" / "start_webcash.ps1"

    assert batch_file.is_file()
    assert powershell_file.is_file()

    batch_content = batch_file.read_text(encoding="utf-8")
    powershell_content = powershell_file.read_text(encoding="utf-8")

    assert "start_webcash.ps1" in batch_content
    assert "WindowsPowerShell\\v1.0\\powershell.exe" in batch_content
    assert "WEBCASH_LAUNCHER_SELF_TEST" in batch_content
    assert "WEBCASH_PYTHON_BOOTSTRAP_SELF_TEST" in batch_content
    assert "pushd" in batch_content
    assert "popd" in batch_content
    assert "LauncherSelfTest" in powershell_content
    assert "PythonBootstrapSelfTest" in powershell_content
    assert '"-m", "venv"' in powershell_content
    assert "pip install" in powershell_content
    assert "python.exe -m app doctor" in powershell_content
    assert "preflight --apply-safe" in powershell_content
    assert "uvicorn app.main:app" in powershell_content
    assert "127.0.0.1" in powershell_content
    assert "$OutputEncoding = $utf8Encoding" in powershell_content
    assert powershell_file.read_bytes().startswith(b"\xef\xbb\xbf")


def test_beta_environment_enables_every_implemented_scope() -> None:
    project_root = FRONTEND_INDEX.parent.parent
    environment_example = (project_root / ".env.example").read_text(encoding="utf-8")

    expected_codes = {
        "PALMAS_PREF",
        "PALMAS_PREV",
        "TOCANTINS_SECAD",
        "TOCANTINS_IGEPREV",
        "ARAGUAINA_PREF",
        "ARAGUAINA_PREV",
        "GURUPI_PREF",
        "GURUPI_PREV",
        "CARIRI_PREF",
        "CARIRI_PREV",
        "SAO_JOSE_DOS_CAMPOS_PREF",
        "SAO_JOSE_DOS_CAMPOS_PREV",
        "FORMOSO_DO_ARAGUAIA_PREF",
        "FORMOSO_DO_ARAGUAIA_PREV",
        "ARIQUEMES_PREF",
        "ARIQUEMES_PREV",
        "GUARAI_PREF",
        "GUARAI_PREV",
    }

    source_line = next(
        line for line in environment_example.splitlines() if line.startswith("DIARY_SOURCE_CODES=")
    )
    configured_codes = set(source_line.split("=", 1)[1].split(","))

    assert configured_codes == expected_codes
