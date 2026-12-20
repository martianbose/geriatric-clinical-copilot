from __future__ import annotations

from app.contracts.handoff import Department
from app.departments.base import DepartmentContext, DepartmentFinding
from app.guardrails.reconciler import GuardrailDecision, ReconciliationInput


class GeriatricsRulePack:
    department: Department = "geriatrics"
    version: str = "0.1.0"

    def evaluate(
        self,
        payload: ReconciliationInput,
        base_decision: GuardrailDecision,
        context: DepartmentContext,
    ) -> DepartmentFinding:
        flags: list[str] = []
        consults: list[Department] = []
        prereqs: list[str] = []
        differentials: list[str] = []
        workup: list[str] = []
        force_block = False
        attestation = False

        if payload.patient_age >= 75 and len(set(payload.reported_meds)) >= 5:
            flags.append("GERI_POLYPHARMACY_REVIEW")
            consults.append("pharmacy")
            workup.append("deprescribing_and_beers_criteria_review")

        if "SUDDEN_BP_DELTA_CONFLICT" in base_decision.flags:
            flags.append("GERI_ORTHOSTASIS_AND_FALL_RISK")
            consults.append("nursing")
            differentials.extend(["orthostatic_hypotension", "volume_depletion", "medication_adverse_effect"])
            workup.append("orthostatic_vitals_and_fall_precautions")
            force_block = True

        return DepartmentFinding(
            department=self.department,
            flags=flags,
            consult_departments=consults,
            missing_prerequisites=prereqs,
            differential_considerations=differentials,
            recommended_workup=workup,
            force_block_merge=force_block,
            require_attestation=attestation,
        )
