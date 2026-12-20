from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

ALLOWED_BUNDLE_TYPES = {"document", "message", "transaction", "transaction-response", "batch", "batch-response", "history", "searchset", "collection"}
ALLOWED_MED_STATUSES = {"active", "completed", "entered-in-error", "intended", "stopped", "on-hold", "unknown", "not-taken"}


@dataclass(frozen=True)
class FhirValidationResult:
    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    engine: str = "r4-profile-strict"


def validate_fhir_r4_bundle(bundle: dict[str, Any]) -> FhirValidationResult:
    """Validate FHIR R4 Bundle structure; uses fhir.resources if installed with strict fallback."""
    errors: list[str] = []
    warnings: list[str] = []
    engine = "r4-profile-strict"

    try:
        from fhir.resources.bundle import Bundle  # type: ignore[import-not-found]

        Bundle.model_validate(bundle)
        engine = "fhir.resources"
    except ImportError:
        pass
    except Exception as exc:
        errors.append(f"fhir.resources validation failed: {exc}")

    if not isinstance(bundle, dict):
        return FhirValidationResult(valid=False, errors=["Bundle must be a JSON object"], engine=engine)

    if bundle.get("resourceType") != "Bundle":
        errors.append("Bundle.resourceType must be 'Bundle'")

    bundle_type = bundle.get("type")
    if bundle_type not in ALLOWED_BUNDLE_TYPES:
        errors.append(f"Bundle.type '{bundle_type}' is not a valid FHIR R4 BundleType")

    entries = bundle.get("entry")
    if not isinstance(entries, list) or len(entries) == 0:
        errors.append("Bundle.entry must be a non-empty list")
        return FhirValidationResult(valid=False, errors=errors, warnings=warnings, engine=engine)

    for idx, entry in enumerate(entries):
        if not isinstance(entry, dict):
            errors.append(f"entry[{idx}] must be an object")
            continue
        res = entry.get("resource")
        if not isinstance(res, dict):
            errors.append(f"entry[{idx}].resource must be an object")
            continue
        rtype = res.get("resourceType")
        if rtype == "Observation":
            coding = res.get("code", {}).get("coding", [])
            if not coding:
                errors.append(f"entry[{idx}] Observation missing code.coding")
            qty = res.get("valueQuantity")
            if isinstance(qty, dict) and "value" in qty and not qty.get("unit") and not qty.get("code"):
                warnings.append(f"entry[{idx}] Observation.valueQuantity missing UCUM unit/code")
        elif rtype == "MedicationStatement":
            status = res.get("status")
            if status not in ALLOWED_MED_STATUSES:
                errors.append(f"entry[{idx}] MedicationStatement invalid status '{status}'")
            med_cc = res.get("medicationCodeableConcept")
            if not isinstance(med_cc, dict) or (not med_cc.get("text") and not med_cc.get("coding")):
                errors.append(f"entry[{idx}] MedicationStatement missing medicationCodeableConcept text/coding")
        elif rtype == "AllergyIntolerance":
            code = res.get("code")
            if not isinstance(code, dict) or (not code.get("text") and not code.get("coding")):
                errors.append(f"entry[{idx}] AllergyIntolerance missing code")

    return FhirValidationResult(valid=len(errors) == 0, errors=errors, warnings=warnings, engine=engine)
