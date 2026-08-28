from __future__ import annotations

from dataclasses import dataclass
import re

from app.bootstrap.models import CompatibilityStatus, PreflightCheck


@dataclass(frozen=True)
class VersionMigrationPlan:
    source_version: str | None
    target_version: str
    classification: CompatibilityStatus
    steps: tuple[str, ...] = ()
    blocking: bool = False


class MigrationManager:
    """Plans application-version transitions; schema changes remain in Alembic."""

    MINIMUM_AUTOMATIC_VERSION = (0, 2, 0)

    def __init__(self, target_version: str) -> None:
        self.target_version = target_version

    def plan(self, source_version: str | None) -> VersionMigrationPlan:
        target = self._version_tuple(self.target_version)
        source = self._version_tuple(source_version or "")
        if not source_version:
            return VersionMigrationPlan(
                None,
                self.target_version,
                CompatibilityStatus.MIGRATION_REQUIRED,
                ("descobrir configuração e schema reais",),
            )
        if not source or not target:
            return VersionMigrationPlan(
                source_version,
                self.target_version,
                CompatibilityStatus.UNKNOWN,
                blocking=True,
            )
        if source == target:
            return VersionMigrationPlan(
                source_version, self.target_version, CompatibilityStatus.COMPATIBLE
            )
        if source > target:
            return VersionMigrationPlan(
                source_version,
                self.target_version,
                CompatibilityStatus.CONFLICT,
                blocking=True,
            )
        if source < self.MINIMUM_AUTOMATIC_VERSION:
            return VersionMigrationPlan(
                source_version,
                self.target_version,
                CompatibilityStatus.OUTDATED,
                blocking=True,
            )

        steps: list[str] = []
        if source < (0, 3, 0):
            steps.append("0.2.x → 0.3.x: validar configuração e registrar baseline do banco")
        if source < (0, 4, 0):
            steps.append("0.3.x → 0.4.x: validar motor central e configurações de fontes")
        if source < target:
            steps.append(f"atualizar manifesto para {self.target_version} após validação")
        return VersionMigrationPlan(
            source_version,
            self.target_version,
            CompatibilityStatus.MIGRATION_REQUIRED,
            tuple(steps),
        )

    def as_check(self, source_version: str | None) -> PreflightCheck:
        plan = self.plan(source_version)
        if plan.classification == CompatibilityStatus.COMPATIBLE:
            summary = "Versão da aplicação compatível com o manifesto."
        elif plan.classification == CompatibilityStatus.MIGRATION_REQUIRED:
            summary = (
                f"Transição controlada de {source_version} para {self.target_version}."
                if source_version
                else "Instalação sem versão confiável; o estado real será descoberto antes da preparação."
            )
        elif plan.classification == CompatibilityStatus.OUTDATED:
            summary = f"A versão {source_version} é antiga demais para migração automática comprovada."
        elif plan.classification == CompatibilityStatus.CONFLICT:
            summary = f"Downgrade de {source_version} para {self.target_version} não é automático."
        else:
            summary = "A versão anterior não pôde ser determinada com segurança."
        return PreflightCheck(
            key="application_migration",
            label="Application Migration",
            status=plan.classification,
            summary=summary,
            blocking=plan.blocking,
            details={
                "source_version": plan.source_version,
                "target_version": plan.target_version,
                "steps": list(plan.steps),
            },
            remediation=(
                "Preserve os dados e faça uma migração intermediária ou revisão manual."
                if plan.blocking
                else None
            ),
        )

    @staticmethod
    def _version_tuple(value: str) -> tuple[int, int, int] | tuple[()]:
        match = re.search(r"(\d+)\.(\d+)\.(\d+)", value)
        return tuple(int(part) for part in match.groups()) if match else ()
