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
    assert 'id="resultsSection"' in content
    assert "/api/sources/coverage" in content
    assert "/api/searches" in content
    assert "0.1 Beta Test" in content


def test_application_is_identified_as_beta_01() -> None:
    assert app.version == "0.1.0-beta"


def test_windows_starter_prepares_dependencies_database_and_local_server() -> None:
    project_root = FRONTEND_INDEX.parent.parent
    batch_file = project_root / "iniciar_webcash.bat"
    powershell_file = project_root / "scripts" / "start_webcash.ps1"

    assert batch_file.is_file()
    assert powershell_file.is_file()

    batch_content = batch_file.read_text(encoding="utf-8")
    powershell_content = powershell_file.read_text(encoding="utf-8")

    assert "start_webcash.ps1" in batch_content
    assert '"-m", "venv"' in powershell_content
    assert "pip install" in powershell_content
    assert "scripts\\init_db.py" in powershell_content
    assert "uvicorn app.main:app" in powershell_content
    assert "127.0.0.1" in powershell_content
