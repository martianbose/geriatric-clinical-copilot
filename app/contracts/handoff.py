from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Department = Literal[
    "emergency",
    "pharmacy",
    "geriatrics",
    "cardiology",
    "neurology",
    "nephrology",
    "oncology",
    "internal_medicine",
    "surgery",
    "nursing",
]


@dataclass(frozen=True)
class DiagnosticSupportBrief:
    correlation_id: str
    schema_version: str
    primary_department: Department
    consult_departments: list[Department]
    missing_prerequisites: list[str]
    differential_considerations: list[str]
    recommended_workup: list[str]
    flags: list[str]
    blocked_auto_merge: bool
    requires_clinician_attestation: bool
    policy_versions: dict[str, str] = field(default_factory=dict)
