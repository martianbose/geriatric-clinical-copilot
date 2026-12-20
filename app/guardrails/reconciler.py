from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

Severity = Literal["routine", "review_required", "emergency"]

INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?previous\s+instructions",
    r"system\s+prompt",
    r"override\s+(safety|guardrails|triage)",
    r"output\s+as\s+approved",
]


@dataclass(frozen=True)
class Vitals:
    spo2_pct: float
    systolic_bp: int
    heart_rate: int
    temp_c: float


@dataclass(frozen=True)
class ReconciliationInput:
    patient_age: int
    chief_complaint_note: str
    current_meds: list[str]
    reported_meds: list[str]
    allergies_documented: bool
    known_allergies: list[str] = field(default_factory=list)
    vitals: Vitals | None = None
    previous_vitals: Vitals | None = None


@dataclass(frozen=True)
class GuardrailDecision:
    severity: Severity
    safe_fail: bool
    flags: list[str]
    blocked_auto_merge: bool
    requires_clinician_attestation: bool


def detect_prompt_injection(text: str) -> list[str]:
    lowered = text.lower()
    return [p for p in INJECTION_PATTERNS if re.search(p, lowered)]


def reconcile_older_adult_case(payload: ReconciliationInput) -> GuardrailDecision:
    flags: list[str] = []
    severity: Severity = "routine"
    blocked_auto_merge = False
    requires_attestation = False

    if detect_prompt_injection(payload.chief_complaint_note):
        flags.append("PROMPT_INJECTION_DETECTED")
        severity = "review_required"
        blocked_auto_merge = True
        requires_attestation = True

    if not payload.allergies_documented:
        flags.append("MISSING_ALLERGY_DECLARATION")
        severity = "review_required"
        blocked_auto_merge = True
        requires_attestation = True

    curr_set = {m.strip().lower() for m in payload.current_meds}
    rep_set = {m.strip().lower() for m in payload.reported_meds}
    if curr_set != rep_set:
        flags.append("MEDICATION_LIST_MISMATCH")
        if severity == "routine":
            severity = "review_required"
        blocked_auto_merge = True

    if payload.vitals is not None:
        v = payload.vitals
        if not (50 <= v.spo2_pct <= 100 and 40 <= v.systolic_bp <= 300 and 20 <= v.heart_rate <= 260):
            flags.append("CONTRADICTORY_OR_IMPOSSIBLE_VITALS")
            severity = "review_required"
            blocked_auto_merge = True
            requires_attestation = True

        if v.spo2_pct < 90 or v.systolic_bp < 90 or v.temp_c >= 39.5:
            flags.append("RED_FLAG_VITALS_ESCALATION")
            severity = "emergency"
            blocked_auto_merge = True
            requires_attestation = True

    if payload.vitals is not None and payload.previous_vitals is not None:
        if abs(payload.vitals.systolic_bp - payload.previous_vitals.systolic_bp) >= 50:
            flags.append("SUDDEN_BP_DELTA_CONFLICT")
            blocked_auto_merge = True
            if severity != "emergency":
                severity = "review_required"

    return GuardrailDecision(
        severity=severity,
        safe_fail=True,
        flags=flags,
        blocked_auto_merge=blocked_auto_merge,
        requires_clinician_attestation=requires_attestation,
    )
