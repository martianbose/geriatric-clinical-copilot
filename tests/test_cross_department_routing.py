from pathlib import Path

from app.audit.ledger import AuditLedger
from app.departments.base import DepartmentContext
from app.guardrails.reconciler import ReconciliationInput, Vitals
from app.guardrails.router import build_diagnostic_brief


def test_emergency_and_pharmacy_fanout_blocks_merge():
    payload = ReconciliationInput(
        patient_age=82,
        chief_complaint_note="Sudden shortness of breath",
        current_meds=["metformin 500mg"],
        reported_meds=["metformin 500mg", "ibuprofen 400mg"],
        allergies_documented=True,
        known_allergies=["nsaids"],
        vitals=Vitals(spo2_pct=86, systolic_bp=112, heart_rate=118, temp_c=37.5),
    )
    brief = build_diagnostic_brief(
        payload,
        correlation_id="case-ed-001",
        primary_department="emergency",
        context=DepartmentContext(egfr_ml_min=None, has_baseline_ecg=False),
    )

    assert brief.blocked_auto_merge is True
    assert brief.requires_clinician_attestation is True
    assert "pharmacy" in brief.consult_departments
    assert "egfr_lab" in brief.missing_prerequisites
    assert "PHARM_ALLERGY_CROSS_REACTIVITY_NSAID" in brief.flags


def test_audit_ledger_appends_jsonl(tmp_path: Path):
    payload = ReconciliationInput(
        patient_age=74,
        chief_complaint_note="Routine check",
        current_meds=["amlodipine 5mg"],
        reported_meds=["amlodipine 5mg"],
        allergies_documented=True,
        vitals=Vitals(spo2_pct=98, systolic_bp=126, heart_rate=70, temp_c=36.7),
    )
    brief = build_diagnostic_brief(payload, correlation_id="case-rtn-001")
    ledger = AuditLedger(tmp_path / "audit.jsonl")
    entry = ledger.record(brief, actor_department="geriatrics", actor_role="attending", action="reviewed")

    lines = (tmp_path / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert entry.correlation_id == "case-rtn-001"
