from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from app.bootstrap.manifest import default_state_directory
from app.bootstrap.preflight import PreflightService
from app.core.config import PROJECT_ROOT


EXIT_READY = 0
EXIT_BLOCKED = 2
EXIT_ALREADY_RUNNING = 10


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app",
        description="Diagnóstico e preparação segura do ambiente WebCash.",
    )
    subcommands = parser.add_subparsers(dest="command", required=True)
    for name, help_text in (
        ("doctor", "Inspeciona o ambiente sem alterar arquivos ou dados."),
        ("preflight", "Valida o ambiente e, se solicitado, aplica somente ações seguras."),
    ):
        command = subcommands.add_parser(name, help=help_text)
        command.add_argument("--json", action="store_true", help="Emite o relatório em JSON.")
        command.add_argument("--port", type=int, default=8000, help="Porta local a verificar.")
        command.add_argument(
            "--no-port-check",
            action="store_true",
            help="Não verifica a porta local (uso interno na inicialização do servidor).",
        )
        command.add_argument(
            "--project-root",
            type=Path,
            default=PROJECT_ROOT,
            help="Diretório raiz da instalação a diagnosticar.",
        )
        command.add_argument(
            "--state-dir",
            type=Path,
            default=default_state_directory(),
            help="Diretório persistente de manifesto, logs e backups.",
        )
        command.add_argument(
            "--database-url",
            default=None,
            help="URL do banco; senhas nunca são exibidas no relatório.",
        )
        command.add_argument(
            "--adopt-legacy",
            type=Path,
            help="Instalação anterior escolhida explicitamente para adoção segura do SQLite.",
        )
        if name == "preflight":
            command.add_argument(
                "--apply-safe",
                action="store_true",
                help="Copia padrões ausentes e migra somente após recovery point validado.",
            )
    return parser


def main(arguments: list[str] | None = None) -> int:
    options = build_parser().parse_args(arguments)
    service = PreflightService(
        project_root=options.project_root,
        database_url=options.database_url,
        state_directory=options.state_dir,
        port=options.port,
    )
    report = service.run(
        apply_safe=bool(getattr(options, "apply_safe", False)),
        check_port=not options.no_port_check,
        adopt_legacy=options.adopt_legacy,
    )
    if options.json:
        print(json.dumps(report.as_dict(), ensure_ascii=False, indent=2))
    else:
        print(report.render())

    if report.existing_compatible_instance:
        return EXIT_ALREADY_RUNNING
    return EXIT_READY if report.ready else EXIT_BLOCKED


if __name__ == "__main__":
    sys.exit(main())
