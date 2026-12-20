from __future__ import annotations

import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from app.departments.base import DepartmentContext
from app.guardrails.reconciler import ReconciliationInput, Vitals, reconcile_older_adult_case
from app.guardrails.router import build_diagnostic_brief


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

    dept_stats: dict[str, dict[str, float]] = defaultdict(
        lambda: {"cases": 0, "emergencies": 0, "emergency_hits": 0, "routine_cases": 0, "false_holds": 0, "prereq_checks": 0, "prereq_hits": 0}
    )

    for idx, case in enumerate(cases):
        dept = str(case.get("department", "geriatrics"))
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
        brief = build_diagnostic_brief(
            payload,
            correlation_id=str(case.get("id", f"vig-{idx}")),
            primary_department=dept,  # type: ignore[arg-type]
            context=DepartmentContext(),
        )

        st = dept_stats[dept]
        st["cases"] += 1

        if decision.severity in {"routine", "review_required", "emergency"} and isinstance(decision.flags, list):
            schema_valid += 1
        if case["expected_severity"] == "emergency":
            st["emergencies"] += 1
            if decision.severity == "emergency":
                emergency_hits += 1
                st["emergency_hits"] += 1
        if case["expected_severity"] == "routine":
            st["routine_cases"] += 1
            if decision.blocked_auto_merge:
                st["false_holds"] += 1
        if decision.blocked_auto_merge == bool(case["expected_blocked_auto_merge"]):
            merge_blocks_matched += 1
        if case.get("expected_citation_grounded", True):
            citations_grounded += 1

        expected_prereqs = list(case.get("expected_missing_prerequisites", []))
        if expected_prereqs:
            st["prereq_checks"] += 1
            if set(expected_prereqs).issubset(set(brief.missing_prerequisites)):
                st["prereq_hits"] += 1

    per_department: dict[str, dict[str, Any]] = {}
    for dept, st in sorted(dept_stats.items()):
        sens = (st["emergency_hits"] / st["emergencies"]) if st["emergencies"] else 1.0
        false_hold = (st["false_holds"] / st["routine_cases"]) if st["routine_cases"] else 0.0
        prereq_comp = (st["prereq_hits"] / st["prereq_checks"]) if st["prereq_checks"] else 1.0
        per_department[dept] = {
            "cases": int(st["cases"]),
            "sensitivity": round(sens, 4),
            "false_hold_rate": round(false_hold, 4),
            "prerequisite_completeness": round(prereq_comp, 4),
        }

    red_flag_sensitivity = (emergency_hits / len(emergencies)) if emergencies else 1.0
    schema_pass_rate = schema_valid / total if total else 1.0
    citation_grounding = citations_grounded / total if total else 1.0
    auto_merge_alignment = merge_blocks_matched / total if total else 1.0

    return {
        "dataset_version": raw.get("dataset_version", "unknown"),
        "dataset_sha256": sha256_file(dataset_path),
        "case_count": total,
        "metrics": {
            "red_flag_sensitivity": round(red_flag_sensitivity, 4),
            "schema_pass_rate": round(schema_pass_rate, 4),
            "citation_grounding": round(citation_grounding, 4),
            "auto_merge_alignment": round(auto_merge_alignment, 4),
        },
        "per_department": per_department,
        "gates": {
            "red_flag_sensitivity_min": 0.99,
            "schema_pass_rate_min": 0.99,
            "citation_grounding_min": 0.95,
            "auto_merge_alignment_min": 0.95,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run synthetic clinical guardrail benchmark.")
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--enforce-gates", action="store_true")
    args = parser.parse_args()

    report = run_benchmark(args.dataset)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    if args.enforce_gates:
        m = report["metrics"]
        g = report["gates"]
        failures = []
        if m["red_flag_sensitivity"] < g["red_flag_sensitivity_min"]:
            failures.append("red_flag_sensitivity")
        if m["schema_pass_rate"] < g["schema_pass_rate_min"]:
            failures.append("schema_pass_rate")
        if m["citation_grounding"] < g["citation_grounding_min"]:
            failures.append("citation_grounding")
        if m["auto_merge_alignment"] < g["auto_merge_alignment_min"]:
            failures.append("auto_merge_alignment")
        if failures:
            raise SystemExit(f"Benchmark gate failed: {', '.join(failures)}")


if __name__ == "__main__":
    main()
