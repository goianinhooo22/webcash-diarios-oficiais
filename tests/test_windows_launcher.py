import os
from pathlib import Path
import re
import subprocess

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_batch_file_uses_crlf_for_github_source_archives() -> None:
    content = (PROJECT_ROOT / "iniciar_webcash.bat").read_bytes()
    assert b"\r\n" in content
    assert b"\n" not in content.replace(b"\r\n", b"")


def test_gitattributes_preserves_batch_blob_line_endings() -> None:
    attributes = (PROJECT_ROOT / ".gitattributes").read_text(encoding="utf-8")
    assert "*.bat binary" in attributes


def test_missing_python_path_has_two_secure_installation_options() -> None:
    content = (PROJECT_ROOT / "scripts" / "start_webcash.ps1").read_text(
        encoding="utf-8-sig"
    )

    assert "Get-OrInstallSystemPython" in content
    assert "Install-PythonWithWinget" in content
    assert "Python.Python.3.14" in content
    assert "--accept-package-agreements" in content
    assert "--accept-source-agreements" in content
    assert "--disable-interactivity" in content
    assert "Install-PythonFromOfficialInstaller" in content
    assert "https://www.python.org/ftp/python/3.14.7/" in content
    assert "Get-FileHash" in content
    assert "Get-AuthenticodeSignature" in content
    assert "Python Software Foundation" in content
    assert "InstallAllUsers=0" in content
    assert "PrependPath=0" in content
    assert "verify=False" not in content

    pinned_hashes = re.findall(r'Sha256 = "([0-9a-f]{64})"', content)
    assert len(pinned_hashes) == 3
    assert len(set(pinned_hashes)) == 3


@pytest.mark.skipif(os.name != "nt", reason="O iniciador é exclusivo do Windows")
def test_python_bootstrap_self_test_simulates_a_machine_without_python() -> None:
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    completed = subprocess.run(
        [
            str(powershell),
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(PROJECT_ROOT / "scripts" / "start_webcash.ps1"),
            "-PythonBootstrapSelfTest",
        ],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr
    assert "WEBCASH_PYTHON_BOOTSTRAP_SELF_TEST_OK" in completed.stdout
