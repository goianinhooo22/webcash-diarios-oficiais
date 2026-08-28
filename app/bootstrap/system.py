from __future__ import annotations

from dataclasses import dataclass
import getpass
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import shutil
import socket
import subprocess
import sys
from typing import Sequence
from urllib.error import URLError
from urllib.request import urlopen

from app.bootstrap.models import CompatibilityStatus, PreflightCheck


CRITICAL_DEPENDENCIES = ("fastapi", "uvicorn", "sqlalchemy", "alembic", "requests")
RELATED_ENV_PREFIXES = ("WEBCASH_", "DATABASE_", "DIARY_", "ADAPTER_", "AI_", "STORE_")


@dataclass(frozen=True)
class PortObservation:
    available: bool
    pid: int | None = None
    process_name: str | None = None
    application: str | None = None
    version: str | None = None


class SystemInspector:
    """Portable inspection contract; platform subclasses only add read-only probes."""

    def environment_checks(self, project_root: Path, state_directory: Path) -> list[PreflightCheck]:
        system = platform.system() or "Unknown"
        architecture = platform.machine() or "Unknown"
        os_check = PreflightCheck(
            key="operating_system",
            label="Operating System",
            status=CompatibilityStatus.COMPATIBLE,
            summary=f"{system} {platform.release()} ({architecture}) detectado.",
            details={
                "system": system,
                "release": platform.release(),
                "version": platform.version(),
                "architecture": architecture,
                "user": getpass.getuser(),
                "project_root": str(project_root),
                "state_directory": str(state_directory),
                "project_writable": os.access(project_root, os.W_OK),
                "related_environment_variables": sorted(
                    key for key in os.environ if key.startswith(RELATED_ENV_PREFIXES)
                ),
                "cache_directories": [str(path) for path in (project_root / ".pytest_cache", project_root / "__pycache__") if path.exists()],
                "log_directories": [str(path) for path in (state_directory / "logs", project_root / "logs") if path.exists()],
                "temporary_directory": str(Path(os.getenv("TEMP") or os.getenv("TMP") or "/tmp")),
            },
        )

        python_version = platform.python_version()
        version_info = sys.version_info
        python_ok = version_info >= (3, 10)
        python_check = PreflightCheck(
            key="python_runtime",
            label="Python Runtime",
            status=CompatibilityStatus.COMPATIBLE if python_ok else CompatibilityStatus.CONFLICT,
            summary=f"Python {python_version} em {sys.executable}.",
            blocking=not python_ok,
            details={"version": python_version, "executable": sys.executable},
            remediation="Instale Python 3.10 ou superior." if not python_ok else None,
        )

        active_venv = sys.prefix != getattr(sys, "base_prefix", sys.prefix)
        expected_venv = (project_root / ".venv").resolve()
        current_venv = Path(sys.prefix).resolve()
        marker = expected_venv / ".webcash-requirements.sha256"
        requirements = project_root / "requirements.txt"
        expected_hash = self._sha256(requirements) if requirements.exists() else None
        installed_hash = marker.read_text(encoding="ascii").strip() if marker.exists() else None
        marker_mismatch = bool(installed_hash and expected_hash and installed_hash.lower() != expected_hash.lower())
        if marker_mismatch:
            venv_status = CompatibilityStatus.OUTDATED
            venv_blocking = True
            venv_summary = "O ambiente virtual pertence a um conjunto antigo de dependências."
        elif active_venv and current_venv == expected_venv:
            venv_status = CompatibilityStatus.COMPATIBLE if installed_hash else CompatibilityStatus.REUSABLE
            venv_blocking = False
            venv_summary = "Ambiente virtual do projeto ativo e executável."
        elif active_venv:
            venv_status = CompatibilityStatus.UNKNOWN
            venv_blocking = False
            venv_summary = "Um ambiente virtual externo está ativo; ele não será modificado."
        else:
            venv_status = CompatibilityStatus.MIGRATION_REQUIRED
            venv_blocking = False
            venv_summary = "Nenhum ambiente virtual está ativo; o launcher deve preparar .venv."
        venv_check = PreflightCheck(
            key="virtual_environment",
            label="Virtual Environment",
            status=venv_status,
            summary=venv_summary,
            blocking=venv_blocking,
            details={
                "active": active_venv,
                "current": str(current_venv),
                "expected": str(expected_venv),
                "requirements_hash_matches": installed_hash == expected_hash if installed_hash else None,
            },
            remediation="Recrie ou atualize .venv antes de iniciar." if venv_blocking else None,
        )

        dependency_versions: dict[str, str] = {}
        missing: list[str] = []
        for dependency in CRITICAL_DEPENDENCIES:
            try:
                dependency_versions[dependency] = importlib.metadata.version(dependency)
            except importlib.metadata.PackageNotFoundError:
                missing.append(dependency)
        dependency_check = PreflightCheck(
            key="dependencies",
            label="Dependencies",
            status=CompatibilityStatus.COMPATIBLE if not missing else CompatibilityStatus.CONFLICT,
            summary=(
                "Dependências críticas importáveis."
                if not missing
                else f"Dependências ausentes: {', '.join(missing)}."
            ),
            blocking=bool(missing),
            details={"versions": dependency_versions, "missing": missing},
            remediation="Execute a instalação de requirements.txt no ambiente isolado." if missing else None,
        )
        return [os_check, python_check, venv_check, dependency_check]

    def inspect_port(self, port: int, application_version: str) -> tuple[PreflightCheck, bool]:
        observation = self.observe_port(port)
        details = {
            "port": port,
            "pid": observation.pid,
            "process": observation.process_name,
            "application": observation.application,
            "version": observation.version,
        }
        if observation.available:
            return (
                PreflightCheck(
                    key="port",
                    label="Port Availability",
                    status=CompatibilityStatus.COMPATIBLE,
                    summary=f"Porta {port} disponível.",
                    details=details,
                ),
                False,
            )
        if observation.application == "diarios-oficiais-search" and observation.version == application_version:
            return (
                PreflightCheck(
                    key="port",
                    label="Port Availability",
                    status=CompatibilityStatus.REUSABLE,
                    summary=f"A mesma versão do WebCash já está ativa na porta {port}.",
                    details=details,
                ),
                True,
            )
        previous = observation.application == "diarios-oficiais-search"
        return (
            PreflightCheck(
                key="port",
                label="Port Availability",
                status=CompatibilityStatus.CONFLICT,
                summary=(
                    f"Possível instância anterior usa a porta {port}."
                    if previous
                    else f"A porta {port} está ocupada por outro processo."
                ),
                blocking=True,
                details=details,
                remediation="Encerre conscientemente o processo identificado ou configure outra porta.",
            ),
            False,
        )

    def observe_port(self, port: int) -> PortObservation:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                probe.bind(("127.0.0.1", port))
                return PortObservation(available=True)
            except OSError:
                pass
        application = None
        version = None
        try:
            with urlopen(f"http://127.0.0.1:{port}/api/health", timeout=1.5) as response:
                payload = json.loads(response.read().decode("utf-8"))
                if isinstance(payload, dict):
                    application = str(payload.get("app") or "") or None
                    version = str(payload.get("version") or "") or None
        except (OSError, URLError, ValueError, json.JSONDecodeError):
            pass
        pid = self._find_port_pid(port)
        return PortObservation(
            available=False,
            pid=pid,
            process_name=self._process_name(pid) if pid else None,
            application=application,
            version=version,
        )

    def related_system_checks(self) -> list[PreflightCheck]:
        service = self._probe_named_component("service")
        task = self._probe_named_component("task")
        container = self._probe_named_component("container")
        return [
            self._component_check("services", "Services", service),
            self._component_check("scheduled_tasks", "Scheduled Tasks", task),
            self._component_check("containers", "Containers / Volumes", container),
        ]

    def _component_check(self, key: str, label: str, values: list[str] | None) -> PreflightCheck:
        if values is None:
            return PreflightCheck(
                key=key,
                label=label,
                status=CompatibilityStatus.UNKNOWN,
                summary="Verificação não disponível neste sistema; nenhuma alteração foi feita.",
            )
        if values:
            return PreflightCheck(
                key=key,
                label=label,
                status=CompatibilityStatus.REUSABLE,
                summary=f"Componentes relacionados encontrados: {', '.join(values)}.",
                details={"items": values},
            )
        return PreflightCheck(
            key=key,
            label=label,
            status=CompatibilityStatus.COMPATIBLE,
            summary="Nenhum componente WebCash registrado foi encontrado.",
        )

    def _find_port_pid(self, port: int) -> int | None:
        return None

    def _process_name(self, pid: int) -> str | None:
        return None

    def _probe_named_component(self, kind: str) -> list[str] | None:
        if kind == "container" and shutil.which("docker"):
            output = self._run(["docker", "ps", "-a", "--filter", "name=webcash", "--format", "{{.Names}}"], timeout=3)
            return [line for line in output.splitlines() if line.strip()] if output is not None else None
        return [] if kind == "container" else None

    @staticmethod
    def _run(command: Sequence[str], *, timeout: int = 3) -> str | None:
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return None
        return result.stdout if result.returncode == 0 else ""

    @staticmethod
    def _sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()


class WindowsSystemInspector(SystemInspector):
    def _find_port_pid(self, port: int) -> int | None:
        output = self._run(["netstat.exe", "-ano", "-p", "tcp"])
        if output is None:
            return None
        suffix = f":{port}"
        for line in output.splitlines():
            fields = line.split()
            if len(fields) >= 5 and fields[1].endswith(suffix) and fields[3].upper() == "LISTENING":
                return int(fields[4]) if fields[4].isdigit() else None
        return None

    def _process_name(self, pid: int) -> str | None:
        output = self._run(["tasklist.exe", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"])
        if not output or output.startswith("INFO:"):
            return None
        return output.split(",", 1)[0].strip().strip('"') or None

    def _probe_named_component(self, kind: str) -> list[str] | None:
        if kind == "service":
            output = self._run(["sc.exe", "query", "WebCash"])
            return ["WebCash"] if output and "SERVICE_NAME" in output else []
        if kind == "task":
            output = self._run(["schtasks.exe", "/Query", "/TN", "WebCash", "/FO", "CSV", "/NH"])
            return ["WebCash"] if output and "WebCash" in output else []
        return super()._probe_named_component(kind)


class LinuxSystemInspector(SystemInspector):
    def _find_port_pid(self, port: int) -> int | None:
        output = self._run(["ss", "-ltnp", f"sport = :{port}"])
        if not output:
            return None
        import re

        match = re.search(r"pid=(\d+)", output)
        return int(match.group(1)) if match else None

    def _process_name(self, pid: int) -> str | None:
        output = self._run(["ps", "-p", str(pid), "-o", "comm="])
        return output.strip() if output else None

    def _probe_named_component(self, kind: str) -> list[str] | None:
        if kind == "service" and shutil.which("systemctl"):
            output = self._run(["systemctl", "list-units", "--all", "webcash*", "--no-legend"])
            return [line.split()[0] for line in output.splitlines() if line.strip()] if output is not None else None
        if kind == "task":
            return []
        return super()._probe_named_component(kind)


class MacOSSystemInspector(SystemInspector):
    def _find_port_pid(self, port: int) -> int | None:
        output = self._run(["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-t"])
        first = output.strip().splitlines()[0] if output and output.strip() else ""
        return int(first) if first.isdigit() else None

    def _process_name(self, pid: int) -> str | None:
        output = self._run(["ps", "-p", str(pid), "-o", "comm="])
        return output.strip() if output else None


def build_system_inspector() -> SystemInspector:
    system = platform.system().lower()
    if system == "windows":
        return WindowsSystemInspector()
    if system == "linux":
        return LinuxSystemInspector()
    if system == "darwin":
        return MacOSSystemInspector()
    return SystemInspector()
