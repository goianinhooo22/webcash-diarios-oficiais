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
    assert 'id="resumeSearch"' in content
    assert 'id="stopSearch"' in content
    assert 'id="deleteSearch"' in content
    assert 'id="selectAllHistory"' in content
    assert 'id="deleteSelectedHistory"' in content
    assert 'id="deleteAllHistory"' in content
    assert 'id="progressBar"' in content
    assert 'id="formMessage"' not in content
    assert "setProgressNotice" in content
    assert 'progressPanel.classList.toggle("is-warning"' in content
    assert "etapa 1 de 2" in content
    assert "etapa 2 de 2" in content
    assert "conferência concluída" in content
    assert 'BENEFICIARY_DEATH: "Óbito registrado"' in content
    assert 'DEATH_RECORDED: "Falecimento identificado"' in content
    assert "Nome pesquisado" in content
    assert "Nome encontrado no Diário" in content
    assert '"NOME DO SERVIDOR"' in content
    assert "/api/sources/coverage" in content
    assert "/api/searches" in content
    assert "/cancel" in content
    assert "/resume" in content
    assert 'method: "DELETE"' in content
    assert "/api/searches/delete-batch" in content
    assert "Essa quantidade não é um limite" in content
    assert "monitorSearch" in content
    assert "search.progress_detail" in content
    assert "notifyError = true" in content
    assert "pesquisa continua protegida em segundo plano" in content
    assert "resumeCurrentSearch" in content
    assert "0.3.2 Beta Test" in content
    assert "https://w.app/hlwnqp" in content
    assert "Envie um print ou vídeo pelo WhatsApp" in content


def test_application_is_identified_as_beta_032() -> None:
    assert app.version == "0.3.2-beta"


def test_windows_starter_prepares_dependencies_database_and_local_server() -> None:
    project_root = FRONTEND_INDEX.parent.parent
    batch_file = project_root / "INICIAR WEBCASH.bat"
    powershell_file = project_root / "scripts" / "start_webcash.ps1"

    assert batch_file.is_file()
    assert powershell_file.is_file()

    batch_content = batch_file.read_text(encoding="utf-8-sig")
    powershell_content = powershell_file.read_text(encoding="utf-8-sig")

    assert "start_webcash.ps1" in batch_content
    assert '"-m", "venv"' in powershell_content
    assert "pip install" in powershell_content
    assert "python.org/ftp/python" in powershell_content
    assert "Get-AuthenticodeSignature" in powershell_content
    assert "InstallAllUsers=0" in powershell_content
    assert "Include_pip=1" in powershell_content
    assert "CreateShortcut" in powershell_content
    assert "WebCash.lnk" in powershell_content
    assert "Copy-Item" in powershell_content
    assert ".env.example" in powershell_content
    assert "scripts\\init_db.py" in powershell_content
    assert "uvicorn app.main:app" in powershell_content
    assert "127.0.0.1" in powershell_content


def test_windows_starter_uses_windows_safe_line_endings_and_encoding() -> None:
    project_root = FRONTEND_INDEX.parent.parent
    batch_bytes = (project_root / "INICIAR WEBCASH.bat").read_bytes()
    powershell_bytes = (project_root / "scripts" / "start_webcash.ps1").read_bytes()

    assert batch_bytes.startswith(b"@echo off\r\n")
    assert all(
        index > 0 and batch_bytes[index - 1] == 0x0D
        for index, byte in enumerate(batch_bytes)
        if byte == 0x0A
    )
    assert powershell_bytes.startswith(b"\xef\xbb\xbf")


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
    }

    source_line = next(
        line for line in environment_example.splitlines() if line.startswith("DIARY_SOURCE_CODES=")
    )
    configured_codes = set(source_line.split("=", 1)[1].split(","))

    assert configured_codes == expected_codes
