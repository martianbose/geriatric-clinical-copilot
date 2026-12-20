from __future__ import annotations

from app.contracts.handoff import Department
from app.departments.base import DepartmentContext, DepartmentFinding
from app.guardrails.med_normalizer import normalize_med_set
from app.guardrails.reconciler import GuardrailDecision, ReconciliationInput

RENAL_SENSITIVE_INGREDIENTS = {
    "metformin", "lisinopril", "apixaban", "rivaroxaban", "dabigatran",
    "ibuprofen", "naproxen", "diclofenac", "celecoxib", "nsaid_class",
}
NSAID_INGREDIENTS = {"ibuprofen", "naproxen", "diclofenac", "celecoxib", "nsaid_class"}


class PharmacyRulePack:
    department: Department = "pharmacy"
    version: str = "0.2.0"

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

        curr_ing = normalize_med_set(payload.current_meds)
        rep_ing = normalize_med_set(payload.reported_meds)
        combined_ing = curr_ing | rep_ing
        allergy_ing = normalize_med_set(payload.known_allergies)

        if (allergy_ing & NSAID_INGREDIENTS) and (combined_ing & NSAID_INGREDIENTS):
            flags.append("PHARM_ALLERGY_CROSS_REACTIVITY_NSAID")
            force_block = True
            attestation = True

        if combined_ing & RENAL_SENSITIVE_INGREDIENTS:
            if context.egfr_ml_min is None:
                flags.append("PHARM_MISSING_EGFR_FOR_RENAL_MED")
                prereqs.append("egfr_lab")
                consults.append("nephrology")
                workup.append("basic_metabolic_panel_and_egfr")
                force_block = True
            elif context.egfr_ml_min < 30:
                flags.append("PHARM_SEVERE_RENAL_DOSE_HOLD")
                consults.append("nephrology")
                differentials.append("drug_accumulation_or_renal_toxicity")
                workup.append("renal_panel_and_drug_level_review")
                force_block = True
                attestation = True

        if "MEDICATION_LIST_MISMATCH" in base_decision.flags or curr_ing != rep_ing:
            flags.append("PHARM_RECONCILIATION_DISCREPANCY")
            workup.append("brown_bag_medication_verification")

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
