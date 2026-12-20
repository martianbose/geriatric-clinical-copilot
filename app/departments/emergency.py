from __future__ import annotations

from app.contracts.handoff import Department
from app.departments.base import DepartmentContext, DepartmentFinding
from app.guardrails.reconciler import GuardrailDecision, ReconciliationInput


class EmergencyRulePack:
    department: Department = "emergency"
    version: str = "0.1.0"

    def evaluate(
        self,
        payload: ReconciliationInput,
        base_decision: GuardrailDecision,
        context: DepartmentContext,
    ) -> DepartmentFinding:
        flags: list[str] = []
        consults: list[Department] = ["nursing"]
        prereqs: list[str] = []
        differentials: list[str] = []
        workup: list[str] = []
        force_block = False
        attestation = False

        if "RED_FLAG_VITALS_ESCALATION" in base_decision.flags:
            flags.append("ED_IMMEDIATE_RESUSCITATION_REVIEW")
            consults.extend(["internal_medicine", "pharmacy"])
            prereqs.append("repeat_vitals_and_airway_check")
            differentials.extend(["hypoxemia_or_respiratory_failure", "sepsis_or_shock", "acute_cardiopulmonary_event"])
            workup.extend(["arterial_or_venous_blood_gas", "lactate", "chest_imaging", "ecg"])
            force_block = True
            attestation = True

        if payload.vitals is not None and payload.vitals.heart_rate >= 110:
            flags.append("ED_TACHYCARDIA_SCREEN")
            if "ecg" not in workup:
                workup.append("ecg")
            if context.has_baseline_ecg is False:
                prereqs.append("baseline_ecg_comparison")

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
