from pathlib import Path

from fastapi.testclient import TestClient

from app.api import create_app
from app.audit.ledger import AuditLedger, SQLiteAuditLedger
from app.guardrails.reconciler import ReconciliationInput, Vitals
from app.guardrails.router import build_diagnostic_brief


def _sample_brief(corr_id: str):
    payload = ReconciliationInput(
        patient_age=76,
        chief_complaint_note="Routine check",
        current_meds=["amlodipine 5mg"],
        reported_meds=["amlodipine 5mg"],
        allergies_documented=True,
        vitals=Vitals(spo2_pct=98, systolic_bp=126, heart_rate=70, temp_c=36.7),
    )
    return build_diagnostic_brief(payload, correlation_id=corr_id)


def test_jsonl_and_sqlite_hash_chains_detect_tampering(tmp_path: Path):
    jsonl_ledger = AuditLedger(tmp_path / "audit.jsonl")
    jsonl_ledger.record(_sample_brief("c-1"), actor_department="geriatrics", actor_role="clinician", action="review")
    jsonl_ledger.record(_sample_brief("c-2"), actor_department="pharmacy", actor_role="pharmacist", action="verify")
    valid, count, err = jsonl_ledger.verify_chain()
    assert (valid, count, err) == (True, 2, None)

    raw = (tmp_path / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    tampered = raw[0].replace('"review"', '"override"')
    (tmp_path / "audit.jsonl").write_text("\n".join([tampered, raw[1]]) + "\n", encoding="utf-8")
    valid_after, _, _ = jsonl_ledger.verify_chain()
    assert valid_after is False

    db_ledger = SQLiteAuditLedger(tmp_path / "audit.db")
    db_ledger.record(_sample_brief("c-1"), actor_department="geriatrics", actor_role="clinician", action="review")
    assert len(db_ledger.read_by_correlation_id("c-1")) == 1
    assert db_ledger.verify_chain()[0] is True


def test_fail_closed_missing_token_and_read_endpoints(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("CLINICAL_API_TOKEN", raising=False)
    monkeypatch.delenv("ALLOW_INSECURE_DEV_TOKEN", raising=False)
    client = TestClient(create_app(ledger_path=tmp_path / "audit.db"))

    missing_cfg = client.get("/briefs/c-1")
    assert missing_cfg.status_code == 503

    monkeypatch.setenv("CLINICAL_API_TOKEN", "strict-secret")
    headers = {"Authorization": "Bearer strict-secret", "X-Actor-Role": "clinician"}

    post_resp = client.post(
        "/reconcile",
        headers=headers,
        json={
            "correlation_id": "c-100",
            "primary_department": "geriatrics",
            "patient_age": 75,
            "chief_complaint_note": "Routine follow-up",
            "allergies_documented": True,
        },
    )
    assert post_resp.status_code == 200

    get_resp = client.get("/briefs/c-100", headers=headers)
    assert get_resp.status_code == 200
    assert len(get_resp.json()["entries"]) == 1

    verify_resp = client.get("/audit/verify", headers=headers)
    assert verify_resp.status_code == 200
    assert verify_resp.json()["valid"] is True
