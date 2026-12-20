from __future__ import annotations

from collections.abc import Sequence

from app.contracts.handoff import Department, DiagnosticSupportBrief
from app.departments.base import DepartmentContext, SpecialtyRulePack
from app.departments.emergency import EmergencyRulePack
from app.departments.geriatrics import GeriatricsRulePack
from app.departments.pharmacy import PharmacyRulePack
from app.departments.remaining import (
    InternalMedicineRulePack,
    NeurologyRulePack,
    NursingRulePack,
    OncologyRulePack,
    SurgeryRulePack,
)
from app.departments.specialists import CardiologyRulePack, NephrologyRulePack
from app.guardrails.reconciler import ReconciliationInput, reconcile_older_adult_case

DEFAULT_RULE_PACKS: tuple[SpecialtyRulePack, ...] = (
    EmergencyRulePack(),
    PharmacyRulePack(),
    GeriatricsRulePack(),
    CardiologyRulePack(),
    NephrologyRulePack(),
    NeurologyRulePack(),
    OncologyRulePack(),
    SurgeryRulePack(),
    NursingRulePack(),
    InternalMedicineRulePack(),
)


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def build_diagnostic_brief(
    payload: ReconciliationInput,
    *,
    correlation_id: str,
    primary_department: Department = "geriatrics",
    context: DepartmentContext | None = None,
    rule_packs: Sequence[SpecialtyRulePack] = DEFAULT_RULE_PACKS,
    schema_version: str = "0.3.0-full-parity",
) -> DiagnosticSupportBrief:
    ctx = context or DepartmentContext()
    base = reconcile_older_adult_case(payload)

    flags: list[str] = list(base.flags)
    consults: list[Department] = []
    prereqs: list[str] = []
    differentials: list[str] = []
    workup: list[str] = []
    blocked = base.blocked_auto_merge
    attestation = base.requires_clinician_attestation
    versions: dict[str, str] = {"guardrails_kernel": "0.1.0"}

    for pack in rule_packs:
        versions[pack.department] = pack.version
        finding = pack.evaluate(payload, base, ctx)
        flags.extend(finding.flags)
        if finding.department != primary_department and (finding.flags or finding.force_block_merge):
            consults.append(finding.department)
        consults.extend(finding.consult_departments)
        prereqs.extend(finding.missing_prerequisites)
        differentials.extend(finding.differential_considerations)
        workup.extend(finding.recommended_workup)
        if finding.force_block_merge:
            blocked = True
        if finding.require_attestation:
            attestation = True

    deduped_consults: list[Department] = []
    seen_dept: set[Department] = set()
    for dept in consults:
        if dept != primary_department and dept not in seen_dept:
            seen_dept.add(dept)
            deduped_consults.append(dept)

    return DiagnosticSupportBrief(
        correlation_id=correlation_id,
        schema_version=schema_version,
        primary_department=primary_department,
        consult_departments=deduped_consults,
        missing_prerequisites=_dedupe(prereqs),
        differential_considerations=_dedupe(differentials),
        recommended_workup=_dedupe(workup),
        flags=_dedupe(flags),
        blocked_auto_merge=blocked,
        requires_clinician_attestation=attestation,
        policy_versions=versions,
    )
