from __future__ import annotations

from app.contracts.handoff import Department
from app.departments.base import DepartmentContext, DepartmentFinding
from app.guardrails.reconciler import GuardrailDecision, ReconciliationInput


class CardiologyRulePack:
    department: Department = "cardiology"
    version: str = "0.1.0"

    def evaluate(
        self,
        payload: ReconciliationInput,
        base_decision: GuardrailDecision,
        context: DepartmentContext,
    ) -> DepartmentFinding:
        flags: list[str] = []
        prereqs: list[str] = []
        workup: list[str] = []
        differentials: list[str] = []

        note = payload.chief_complaint_note.lower()
        if any(k in note for k in ("chest", "palpitation", "shortness of breath", "syncope", "edema")):
            differentials.extend(["acute_coronary_syndrome", "heart_failure_exacerbation", "arrhythmia"])
            workup.extend(["12_lead_ecg", "troponin_serial", "nt_probnp"])
            if context.has_baseline_ecg is not True:
                flags.append("CARD_MISSING_BASELINE_ECG")
                prereqs.append("baseline_ecg")

        return DepartmentFinding(
            department=self.department,
            flags=flags,
            missing_prerequisites=prereqs,
            differential_considerations=differentials,
            recommended_workup=workup,
        )


class NephrologyRulePack:
    department: Department = "nephrology"
    version: str = "0.1.0"

    def evaluate(
        self,
        payload: ReconciliationInput,
        base_decision: GuardrailDecision,
        context: DepartmentContext,
    ) -> DepartmentFinding:
        flags: list[str] = []
        prereqs: list[str] = []
        workup: list[str] = []
        differentials: list[str] = []
        force_block = False

        if context.contrast_planned and (context.egfr_ml_min is None or context.egfr_ml_min < 45):
            flags.append("NEPH_CONTRAST_NEPHROTOXICITY_HOLD")
            prereqs.append("nephrology_contrast_clearance")
            workup.extend(["serum_creatinine", "electrolytes", "hydration_protocol_review"])
            differentials.append("contrast_associated_acute_kidney_injury")
            force_block = True

        return DepartmentFinding(
            department=self.department,
            flags=flags,
            missing_prerequisites=prereqs,
            differential_considerations=differentials,
            recommended_workup=workup,
            force_block_merge=force_block,
        )
