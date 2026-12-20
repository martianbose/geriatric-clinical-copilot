from __future__ import annotations

from typing import Any

from app.departments.base import DepartmentContext
from app.guardrails.reconciler import ReconciliationInput, Vitals


def _extract_observation_value(entries: list[dict[str, Any]], code: str) -> float | None:
    for entry in entries:
        res = entry.get("resource", entry)
        if res.get("resourceType") != "Observation":
            continue
        coding = res.get("code", {}).get("coding", [])
        if any(c.get("code") == code for c in coding):
            qty = res.get("valueQuantity", {})
            if "value" in qty:
                return float(qty["value"])
    return None


def bundle_to_reconciliation_input(
    bundle: dict[str, Any],
    *,
    chief_complaint_note: str = "",
) -> tuple[ReconciliationInput, DepartmentContext]:
    """Map a minimal FHIR Bundle (Patient, Observation, MedicationStatement, AllergyIntolerance)."""
    entries = bundle.get("entry", [])
    age = 75
    current_meds: list[str] = []
    reported_meds: list[str] = []
    allergies: list[str] = []
    allergies_documented = False
    egfr: float | None = None

    for entry in entries:
        res = entry.get("resource", entry)
        rtype = res.get("resourceType")
        if rtype == "Patient":
            age = int(res.get("age", age))
        elif rtype == "MedicationStatement":
            text = res.get("medicationCodeableConcept", {}).get("text", "")
            status = res.get("status", "active")
            if text:
                reported_meds.append(text)
                if status in {"active", "intended"}:
                    current_meds.append(text)
        elif rtype == "AllergyIntolerance":
            allergies_documented = True
            code_text = res.get("code", {}).get("text", "")
            if code_text:
                allergies.append(code_text)

    egfr = _extract_observation_value(entries, "33914-3")  # LOINC eGFR
    spo2 = _extract_observation_value(entries, "2708-6")
    sbp = _extract_observation_value(entries, "8480-6")
    hr = _extract_observation_value(entries, "8867-4")
    temp = _extract_observation_value(entries, "8310-5")

    vitals = None
    if None not in (spo2, sbp, hr, temp):
        vitals = Vitals(
            spo2_pct=float(spo2),  # type: ignore[arg-type]
            systolic_bp=int(round(float(sbp))),  # type: ignore[arg-type]
            heart_rate=int(round(float(hr))),  # type: ignore[arg-type]
            temp_c=float(temp),  # type: ignore[arg-type]
        )

    payload = ReconciliationInput(
        patient_age=age,
        chief_complaint_note=chief_complaint_note,
        current_meds=current_meds,
        reported_meds=reported_meds,
        allergies_documented=allergies_documented,
        known_allergies=allergies,
        vitals=vitals,
    )
    return payload, DepartmentContext(egfr_ml_min=egfr)


def hl7_adt_obx_to_input(
    segments: list[str],
    *,
    patient_age: int = 78,
    chief_complaint_note: str = "",
) -> tuple[ReconciliationInput, DepartmentContext]:
    """Map pipe-delimited HL7 OBX/RXA lines into ReconciliationInput + DepartmentContext."""
    obs: dict[str, float] = {}
    meds: list[str] = []
    allergies: list[str] = []
    allergies_documented = False

    for line in segments:
        parts = line.strip().split("|")
        if not parts:
            continue
        seg = parts[0]
        if seg == "OBX" and len(parts) >= 6:
            code = parts[3].split("^")[0]
            try:
                obs[code] = float(parts[5])
            except ValueError:
                pass
        elif seg == "RXA" and len(parts) >= 6:
            med_name = parts[5].split("^")[-1] or parts[5].split("^")[0]
            if med_name:
                meds.append(med_name)
        elif seg == "AL1" and len(parts) >= 4:
            allergies_documented = True
            allergen = parts[3].split("^")[-1] or parts[3].split("^")[0]
            if allergen:
                allergies.append(allergen)

    vitals = None
    if {"SPO2", "SBP", "HR", "TEMP_C"} <= set(obs):
        vitals = Vitals(
            spo2_pct=obs["SPO2"],
            systolic_bp=int(round(obs["SBP"])),
            heart_rate=int(round(obs["HR"])),
            temp_c=obs["TEMP_C"],
        )

    payload = ReconciliationInput(
        patient_age=patient_age,
        chief_complaint_note=chief_complaint_note,
        current_meds=meds,
        reported_meds=meds,
        allergies_documented=allergies_documented,
        known_allergies=allergies,
        vitals=vitals,
    )
    return payload, DepartmentContext(egfr_ml_min=obs.get("EGFR"))
