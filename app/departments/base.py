from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from app.contracts.handoff import Department
from app.guardrails.reconciler import GuardrailDecision, ReconciliationInput


@dataclass(frozen=True)
class DepartmentContext:
    egfr_ml_min: float | None = None
    has_baseline_ecg: bool | None = None
    anticoagulated: bool = False
    contrast_planned: bool = False
    notes: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class DepartmentFinding:
    department: Department
    flags: list[str] = field(default_factory=list)
    consult_departments: list[Department] = field(default_factory=list)
    missing_prerequisites: list[str] = field(default_factory=list)
    differential_considerations: list[str] = field(default_factory=list)
    recommended_workup: list[str] = field(default_factory=list)
    force_block_merge: bool = False
    require_attestation: bool = False


class SpecialtyRulePack(Protocol):
    department: Department
    version: str

    def evaluate(
        self,
        payload: ReconciliationInput,
        base_decision: GuardrailDecision,
        context: DepartmentContext,
    ) -> DepartmentFinding: ...
