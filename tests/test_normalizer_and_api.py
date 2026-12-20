from pathlib import Path

from fastapi.testclient import TestClient

from app.api import create_app
from app.guardrails.med_normalizer import normalize_med_set, normalize_medication


def test_normalizer_handles_salts_combos_typos_and_units():
    med = normalize_medication("amlodipine besylate 0.005 g")
    assert med.ingredients == ("amlodipine",)
    assert med.dose_mg == 5.0

    combo = normalize_med_set(["janumet"])
    assert {"metformin", "sitagliptin"} <= combo

    typo = normalize_med_set(["ibuprufen 400mg"])
    assert "ibuprofen" in typo


def test_api_auth_and_reconcile_writes_audit(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("CLINICAL_API_TOKEN", "test-secret")
    client = TestClient(create_app(ledger_path=tmp_path / "audit.jsonl"))

    unauthorized = client.post("/reconcile", json={"correlation_id": "c-1", "patient_age": 75, "chief_complaint_note": "ok", "allergies_documented": True})
    assert unauthorized.status_code == 401

    resp = client.post(
        "/reconcile",
        headers={"Authorization": "Bearer test-secret", "X-Actor-Role": "clinician"},
        json={
            "correlation_id": "c-2",
            "primary_department": "pharmacy",
            "patient_age": 78,
            "chief_complaint_note": "Knee pain",
            "current_meds": ["lisinopril 10mg"],
            "reported_meds": ["lisinopril 10mg", "advil 400mg"],
            "allergies_documented": True,
            "known_allergies": ["nsaids"],
            "vitals": {"spo2_pct": 97, "systolic_bp": 130, "heart_rate": 72, "temp_c": 36.8},
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["blocked_auto_merge"] is True
    assert "PHARM_ALLERGY_CROSS_REACTIVITY_NSAID" in body["flags"]
    assert (tmp_path / "audit.jsonl").exists()
