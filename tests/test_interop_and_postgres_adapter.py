from dataclasses import dataclass
from typing import Any

from app.audit.postgres_ledger import PostgresAuditLedger
from app.guardrails.reconciler import ReconciliationInput, Vitals
from app.guardrails.router import build_diagnostic_brief
from app.interop.fhir_mapper import bundle_to_reconciliation_input, hl7_adt_obx_to_input


@dataclass
class _FakeCursor:
    rows: list[tuple[Any, ...]]
    last_query: str = ""

    def execute(self, query: str, params: tuple[Any, ...] = ()) -> None:
        self.last_query = query
        q = " ".join(query.split()).upper()
        if q.startswith("SELECT ENTRY_HASH"):
            self._result = (self.rows[-1][9],) if self.rows else None
        elif q.startswith("INSERT INTO AUDIT_ENTRIES"):
            next_id = len(self.rows) + 1
            self.rows.append((next_id, *params))
            self._result = None
        elif "WHERE CORRELATION_ID = %S" in q:
            corr = params[0]
            self._result = [r[1:] for r in self.rows if r[2] == corr]
        elif q.startswith("SELECT TIMESTAMP_UTC"):
            self._result = [r[1:] for r in self.rows]
        else:
            self._result = None

    def fetchone(self) -> Any:
        return self._result

    def fetchall(self) -> list[Any]:
        return self._result or []


class _FakePgConn:
    def __init__(self) -> None:
        self._cur = _FakeCursor(rows=[])
        self.commits = 0

    def cursor(self) -> _FakeCursor:
        return self._cur

    def commit(self) -> None:
        self.commits += 1


def test_postgres_ledger_hash_chain_and_read():
    conn = _FakePgConn()
    ledger = PostgresAuditLedger(conn)  # type: ignore[arg-type]

    brief = build_diagnostic_brief(
        ReconciliationInput(
            patient_age=78,
            chief_complaint_note="Check",
            current_meds=["amlodipine 5mg"],
            reported_meds=["amlodipine 5mg"],
            allergies_documented=True,
            vitals=Vitals(spo2_pct=98, systolic_bp=125, heart_rate=70, temp_c=36.7),
        ),
        correlation_id="pg-001",
    )
    ledger.record(brief, actor_department="geriatrics", actor_role="clinician", action="review")
    rows = ledger.read_by_correlation_id("pg-001")
    assert len(rows) == 1
    valid, count, err = ledger.verify_chain()
    assert (valid, count, err) == (True, 1, None)


def test_fhir_and_hl7_mappers():
    bundle = {
        "entry": [
            {"resource": {"resourceType": "Patient", "age": 80}},
            {"resource": {"resourceType": "MedicationStatement", "status": "active", "medicationCodeableConcept": {"text": "metformin 500mg"}}},
            {"resource": {"resourceType": "AllergyIntolerance", "code": {"text": "nsaids"}}},
            {"resource": {"resourceType": "Observation", "code": {"coding": [{"code": "33914-3"}]}, "valueQuantity": {"value": 28.0}}},
            {"resource": {"resourceType": "Observation", "code": {"coding": [{"code": "2708-6"}]}, "valueQuantity": {"value": 96}}},
            {"resource": {"resourceType": "Observation", "code": {"coding": [{"code": "8480-6"}]}, "valueQuantity": {"value": 130}}},
            {"resource": {"resourceType": "Observation", "code": {"coding": [{"code": "8867-4"}]}, "valueQuantity": {"value": 74}}},
            {"resource": {"resourceType": "Observation", "code": {"coding": [{"code": "8310-5"}]}, "valueQuantity": {"value": 36.8}}},
        ]
    }
    payload, ctx = bundle_to_reconciliation_input(bundle, chief_complaint_note="Renal check")
    assert payload.patient_age == 80
    assert ctx.egfr_ml_min == 28.0

    hl7_payload, hl7_ctx = hl7_adt_obx_to_input(
        [
            "OBX|1|NM|SPO2^SpO2||97|%",
            "OBX|2|NM|SBP^Systolic||128|mmHg",
            "OBX|3|NM|HR^HeartRate||72|bpm",
            "OBX|4|NM|TEMP_C^Temp||36.7|C",
            "OBX|5|NM|EGFR^eGFR||54|mL/min",
            "RXA|0|1|20261220||001^Lisinopril 10mg",
            "AL1|1|DA|002^Penicillin",
        ],
        patient_age=79,
    )
    assert hl7_payload.current_meds == ["Lisinopril 10mg"]
    assert hl7_ctx.egfr_ml_min == 54.0
