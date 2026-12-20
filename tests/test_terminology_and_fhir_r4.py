from pathlib import Path
import json
import pytest

from app.interop.fhir_r4_validator import validate_fhir_r4_bundle
from app.terminology.sync import sync_ruleset_from_sources


def test_terminology_sync_and_fallback(tmp_path: Path):
    base = tmp_path / "base.json"
    base.write_text(
        json.dumps(
            {
                "version": "1.0.0",
                "canonical_aliases": {"advil": "ibuprofen"},
                "combination_map": {"janumet": ["metformin", "sitagliptin"]},
                "renal_sensitive_ingredients": ["metformin"],
            }
        ),
        encoding="utf-8",
    )
    out = tmp_path / "synced.json"

    def fake_fetch(url: str):
        if "rxnorm" in url:
            return {"version": "2026-12", "aliases": {"tylenol": "acetaminophen"}}
        if "snomed" in url:
            return {"version": "2026-09", "class_aliases": {"nsaids": "nsaid_class"}}
        return {"version": "f1", "restricted_ingredients": ["cisplatin"]}

    report = sync_ruleset_from_sources(
        base_ruleset_path=base,
        output_ruleset_path=out,
        rxnorm_url="https://example.test/rxnorm",
        snomed_url="https://example.test/snomed",
        formulary_url="https://example.test/formulary",
        fetcher=fake_fetch,
    )
    assert out.exists()
    assert report.merged_aliases >= 3
    assert report.used_fallback is False

    with pytest.raises(RuntimeError):
        sync_ruleset_from_sources(
            base_ruleset_path=base,
            output_ruleset_path=out,
            rxnorm_url="https://example.test/rxnorm",
            strict_upstream=True,
        )


def test_fhir_r4_validation_catches_invalid_bundle():
    bad = {"resourceType": "Bundle", "type": "collection", "entry": []}
    res = validate_fhir_r4_bundle(bad)
    assert res.valid is False

    good = {
        "resourceType": "Bundle",
        "type": "collection",
        "entry": [
            {
                "resource": {
                    "resourceType": "MedicationStatement",
                    "status": "active",
                    "medicationCodeableConcept": {"text": "lisinopril 10mg"},
                }
            }
        ],
    }
    res_ok = validate_fhir_r4_bundle(good)
    assert res_ok.valid is True
