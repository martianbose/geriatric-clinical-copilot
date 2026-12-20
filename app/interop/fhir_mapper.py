from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from app.departments.base import DepartmentContext
from app.guardrails.reconciler import ReconciliationInput, Vitals

SUPPORTED_LOINC_CODES: dict[str, str] = {
    "33914-3": "egfr",
    "2708-6": "spo2",
    "8480-6": "sbp",
    "8867-4": "hr",
    "8310-5": "temp_c",
}
AMBIGUOUS_LOINC_CODES: set[str] = {"55284-4", "85354-9"}  # blood pressure panels needing component extraction


@dataclass(frozen=True)
class InteropMetadata:
    missing_prerequisites: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    observed_at_utc: dict[str, str] = field(default_factory=dict)


def _parse_iso_timestamp(raw_ts: str | None) -> datetime | None:
    if not raw_ts:
        return None
    try:
        dt = datetime.fromisoformat(raw_ts.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _extract_observations(
    entries: list[dict[str, Any]],
    *,
    now_utc: datetime | None = None,
    max_lab_age_hours: float = 72.0,
) -> tuple[dict[str, float], InteropMetadata]:
    ref_now = now_utc or datetime.now(timezone.utc)
    values: dict[str, float] = {}
    prereqs: list[str] = []
    warnings: list[str] = []
    timestamps: dict[str, str] = {}

    for entry in entries:
        res = entry.get("resource", entry)
        if res.get("resourceType") != "Observation":
            continue
        coding = res.get("code", {}).get("coding", [])
        codes = [str(c.get("code", "")).strip() for c in coding if c.get("code")]

        for code in codes:
            if code in AMBIGUOUS_LOINC_CODES:
                prereqs.append(f"ambiguous_loinc_panel_{code}")
                warnings.append(f"AMBIGUOUS_LOINC:{code}")
            elif code not in SUPPORTED_LOINC_CODES:
                prereqs.append(f"unmapped_loinc_{code}")
                warnings.append(f"UNMAPPED_LOINC:{code}")

        matched_field = next((SUPPORTED_LOINC_CODES[c] for c in codes if c in SUPPORTED_LOINC_CODES), None)
        if not matched_field:
            continue

        obs_dt = _parse_iso_timestamp(res.get("effectiveDateTime"))
        if obs_dt is None:
            prereqs.append(f"missing_timestamp_{matched_field}")
            warnings.append(f"MISSING_LAB_TIMESTAMP:{matched_field}")
        else:
            timestamps[matched_field] = obs_dt.isoformat()
            age_hours = (ref_now - obs_dt).total_seconds() / 3600.0
            if matched_field == "egfr" and age_hours > max_lab_age_hours:
                prereqs.append("stale_egfr_lab_recheck")
                warnings.append("STALE_EGFR_LAB")

        qty = res.get("valueQuantity", {})
        if "value" in qty:
            values[matched_field] = float(qty["value"])

    return values, InteropMetadata(
        missing_prerequisites=list(dict.fromkeys(prereqs)),
        warnings=list(dict.fromkeys(warnings)),
        observed_at_utc=timestamps,
    )


def _extract_med_strings(res: dict[str, Any]) -> list[str]:
    med_cc = res.get("medicationCodeableConcept", {})
    codings = med_cc.get("coding", [])
    extracted: list[str] = []
    for c in codings:
        display = str(c.get("display", "")).strip()
        if display:
            extracted.append(display)
    if not extracted:
        text = str(med_cc.get("text", "")).strip()
        if text:
            extracted.extend([part.strip() for part in text.split(";") if part.strip()])
    return list(dict.fromkeys(extracted))


def bundle_to_reconciliation_input(
    bundle: dict[str, Any],
    *,
    chief_complaint_note: str = "",
    now_utc: datetime | None = None,
) -> tuple[ReconciliationInput, DepartmentContext, InteropMetadata]:
    """Map a FHIR Bundle with multi-ingredient meds, TZ-aware lab timestamps, and explicit LOINC flags."""
    entries = bundle.get("entry", [])
    age = 75
    current_meds: list[str] = []
    reported_meds: list[str] = []
    allergies: list[str] = []
    allergies_documented = False

    for entry in entries:
        res = entry.get("resource", entry)
        rtype = res.get("resourceType")
        if rtype == "Patient":
            age = int(res.get("age", age))
        elif rtype == "MedicationStatement":
            names = _extract_med_strings(res)
            status = res.get("status", "active")
            if names:
                reported_meds.extend(names)
                if status in {"active", "intended"}:
                    current_meds.extend(names)
        elif rtype == "AllergyIntolerance":
            allergies_documented = True
            code_text = str(res.get("code", {}).get("text", "")).strip()
            if code_text:
                allergies.append(code_text)

    obs_values, meta = _extract_observations(entries, now_utc=now_utc)
    vitals = None
    if {"spo2", "sbp", "hr", "temp_c"} <= set(obs_values):
        vitals = Vitals(
            spo2_pct=obs_values["spo2"],
            systolic_bp=int(round(obs_values["sbp"])),
            heart_rate=int(round(obs_values["hr"])),
            temp_c=obs_values["temp_c"],
        )

    payload = ReconciliationInput(
        patient_age=age,
        chief_complaint_note=chief_complaint_note,
        current_meds=list(dict.fromkeys(current_meds)),
        reported_meds=list(dict.fromkeys(reported_meds)),
        allergies_documented=allergies_documented,
        known_allergies=list(dict.fromkeys(allergies)),
        vitals=vitals,
    )
    return payload, DepartmentContext(egfr_ml_min=obs_values.get("egfr")), meta


def hl7_adt_obx_to_input(
    segments: list[str],
    *,
    patient_age: int = 78,
    chief_complaint_note: str = "",
) -> tuple[ReconciliationInput, DepartmentContext]:
    """Map pipe-delimited HL7 OBX/RXA/AL1 lines into ReconciliationInput + DepartmentContext."""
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
