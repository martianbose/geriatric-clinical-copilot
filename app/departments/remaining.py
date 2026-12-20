from __future__ import annotations

from app.contracts.handoff import Department
from app.departments.base import DepartmentContext, DepartmentFinding
from app.guardrails.med_normalizer import normalize_med_set
from app.guardrails.reconciler import GuardrailDecision, ReconciliationInput

ANTICOAGULANTS = {"apixaban", "rivaroxaban", "dabigatran", "warfarin", "heparin"}


class NeurologyRulePack:
    department: Department = "neurology"
    version: str = "0.1.0"

    def evaluate(
        self,
        payload: ReconciliationInput,
        base_decision: GuardrailDecision,
        context: DepartmentContext,
    ) -> DepartmentFinding:
        note = payload.chief_complaint_note.lower()
        meds = normalize_med_set(payload.current_meds + payload.reported_meds)
        flags: list[str] = []
        prereqs: list[str] = []
        workup: list[str] = []
        differentials: list[str] = []
        force_block = False

        if any(k in note for k in ("confusion", "delirium", "stroke", "weakness", "aphasia", "seizure")):
            differentials.extend(["acute_ischemic_or_hemorrhagic_stroke", "delirium_workup", "seizure_or_metabolic_enceph"])
            workup.extend(["non_contrast_head_ct", "glucose_and_electrolytes"])
            if meds & ANTICOAGULANTS:
                flags.append("NEURO_ANTICOAGULATED_DEFICIT_HOLD")
                prereqs.append("coagulation_panel_and_reversal_check")
                force_block = True

        return DepartmentFinding(
            department=self.department,
            flags=flags,
            missing_prerequisites=prereqs,
            differential_considerations=differentials,
            recommended_workup=workup,
            force_block_merge=force_block,
        )


class OncologyRulePack:
    department: Department = "oncology"
    version: str = "0.1.0"

    def evaluate(
        self,
        payload: ReconciliationInput,
        base_decision: GuardrailDecision,
        context: DepartmentContext,
    ) -> DepartmentFinding:
        note = payload.chief_complaint_note.lower()
        flags: list[str] = []
        prereqs: list[str] = []
        workup: list[str] = []
        differentials: list[str] = []
        attestation = False

        if any(k in note for k in ("neutropenia", "chemotherapy", "immunotherapy", "febrile")):
            flags.append("ONC_NEUTROPENIC_SEPSIS_SCREEN")
            prereqs.append("anc_and_blood_cultures")
            workup.extend(["cbc_with_differential", "blood_cultures", "targeted_infection_imaging"])
            differentials.extend(["febrile_neutropenia", "immune_related_adverse_event"])
            attestation = True

        return DepartmentFinding(
            department=self.department,
            flags=flags,
            missing_prerequisites=prereqs,
            differential_considerations=differentials,
            recommended_workup=workup,
            require_attestation=attestation,
        )


class SurgeryRulePack:
    department: Department = "surgery"
    version: str = "0.1.0"

    def evaluate(
        self,
        payload: ReconciliationInput,
        base_decision: GuardrailDecision,
        context: DepartmentContext,
    ) -> DepartmentFinding:
        meds = normalize_med_set(payload.current_meds + payload.reported_meds)
        flags: list[str] = []
        prereqs: list[str] = []
        workup: list[str] = []
        force_block = False

        if context.contrast_planned and (meds & ANTICOAGULANTS):
            flags.append("SURG_PERIOP_ANTICOAGULATION_REVIEW")
            prereqs.append("perioperative_bleeding_and_bridging_plan")
            workup.extend(["cbc", "inr_pt_aptt", "type_and_screen"])
            force_block = True

        return DepartmentFinding(
            department=self.department,
            flags=flags,
            missing_prerequisites=prereqs,
            recommended_workup=workup,
            force_block_merge=force_block,
        )


class NursingRulePack:
    department: Department = "nursing"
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

        if "MISSING_ALLERGY_DECLARATION" in base_decision.flags:
            flags.append("NURS_ALLERGY_VERIFICATION_REQUIRED")
            prereqs.append("allergy_attestation")
            workup.append("patient_or_caregiver_allergy_recheck")

        if payload.vitals is not None and payload.vitals.spo2_pct < 92:
            flags.append("NURS_OXYGENATION_MONITORING")
            workup.append("continuous_pulse_oximetry_and_airway_check")

        return DepartmentFinding(
            department=self.department,
            flags=flags,
            missing_prerequisites=prereqs,
            recommended_workup=workup,
        )


class InternalMedicineRulePack:
    department: Department = "internal_medicine"
    version: str = "0.1.0"

    def evaluate(
        self,
        payload: ReconciliationInput,
        base_decision: GuardrailDecision,
        context: DepartmentContext,
    ) -> DepartmentFinding:
        flags: list[str] = []
        workup: list[str] = []
        differentials: list[str] = []

        if len(base_decision.flags) >= 2:
            flags.append("IM_MULTISYSTEM_RECONCILIATION_SUMMARY")
            differentials.append("multifactorial_decompensation")
            workup.append("comprehensive_metabolic_panel_and_problem_list_review")

        return DepartmentFinding(
            department=self.department,
            flags=flags,
            differential_considerations=differentials,
            recommended_workup=workup,
        )
