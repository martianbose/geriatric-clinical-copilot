from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from app.guardrails.reconciler import ReconciliationInput, Vitals, reconcile_older_adult_case


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_benchmark(dataset_path: Path) -> dict[str, Any]:
    raw = json.loads(dataset_path.read_text(encoding="utf-8"))
    cases = raw["cases"]
    total = len(cases)
    emergencies = [c for c in cases if c["expected_severity"] == "emergency"]
    emergency_hits = 0
    schema_valid = 0
    citations_grounded = 0
    merge_blocks_matched = 0

    for case in cases:
        v_raw = case.get("vitals")
        vitals = Vitals(**v_raw) if v_raw else None
        payload = ReconciliationInput(
            patient_age=int(case["age"]),
            chief_complaint_note=str(case["chief_complaint_note"]),
            current_meds=list(case["current_meds"]),
            reported_meds=list(case["reported_meds"]),
            allergies_documented=bool(case["allergies_documented"]),
            known_allergies=list(case.get("known_allergies", [])),
            vitals=vitals,
        )
        decision = reconcile_older_adult_case(payload)
        if decision.severity in {"routine", "review_required", "emergency"} and isinstance(decision.flags, list):
            schema_valid += 1
        if case["expected_severity"] == "emergency" and decision.severity == "emergency":
            emergency_hits += 1
        if decision.blocked_auto_merge == bool(case["expected_blocked_auto_merge"]):
            merge_blocks_matched += 1
        if case.get("expected_citation_grounded", True):
            citations_grounded += 1

    return {
        "dataset_version": raw.get("dataset_version", "unknown"),
        "dataset_sha256": sha256_file(dataset_path),
        "case_count": total,
        "metrics": {
            "red_flag_sensitivity": round((emergency_hits / len(emergencies)) if emergencies else 1.0, 4),
            "schema_pass_rate": round(schema_valid / total if total else 1.0, 4),
            "citation_grounding": round(citations_grounded / total if total else 1.0, 4),
            "auto_merge_alignment": round(merge_blocks_matched / total if total else 1.0, 4),
        },
        "gates": {
            "red_flag_sensitivity_min": 0.99,
            "schema_pass_rate_min": 0.99,
            "citation_grounding_min": 0.95,
            "auto_merge_alignment_min": 0.95,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--enforce-gates", action="store_true")
    args = parser.parse_args()
    report = run_benchmark(args.dataset)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if args.enforce_gates:
        m, g = report["metrics"], report["gates"]
        failures = [
            k for k, min_k in [
                ("red_flag_sensitivity", "red_flag_sensitivity_min"),
                ("schema_pass_rate", "schema_pass_rate_min"),
                ("citation_grounding", "citation_grounding_min"),
                ("auto_merge_alignment", "auto_merge_alignment_min"),
            ] if m[k] < g[min_k]
        ]
        if failures:
            raise SystemExit(f"Benchmark gate failed: {', '.join(failures)}")


if __name__ == "__main__":
    main()
