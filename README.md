# Geriatric Clinical Decision Support & Reconciliation

> **Disclaimer:** This repo contains synthetic test data and decision-support scaffolding only. It is not for autonomous diagnosis, prescribing, or real patient data (PHI).

## Overview

**Geriatric Clinical Decision Support & Reconciliation** is a Python toolkit for reviewing medications, catching safety risks, and supporting cross-department clinical checks. It runs a strict, rule-based safety check before any specialty rules run—if something looks unsafe or incomplete, it stops rather than guessing. That way, emergency, pharmacy, geriatrics, and specialist teams all work from the same case ID (`correlation_id`), prerequisite checklist, and sign-off log, and high-risk cases are never merged automatically.

### Key Capabilities
- **Safety Check (`app/guardrails/reconciler.py`):** Blocks prompt-injection attempts, missing allergy records, medication mismatches, impossible vital signs, red-flag warnings, and sudden blood-pressure drops or spikes.
- **Cross-Department Router (`app/guardrails/router.py`):** Sends each case through the right specialty rule packs and combines the output into one `DiagnosticSupportBrief`.
- **Department & Specialist Packs (`app/departments/`):** Adds role-specific checklists, possible diagnoses to consider, and suggested workups for emergency, pharmacy, geriatrics, cardiology, and nephrology.
- **Audit Log (`app/audit/ledger.py`):** Saves an append-only JSONL record of every sign-off and override, grouped by `correlation_id`.
- **Benchmarks & Tests (`evals/`, `tests/`):** Runs automated checks on synthetic test cases and stress-tests the rules with adversarial `pytest` suites.

### Repository Contents
| Path | Purpose |
|---|---|
| `app/contracts/handoff.py` | Shared department types and the `DiagnosticSupportBrief` format |
| `app/guardrails/reconciler.py` | Rule-based medication reconciliation and safety checks |
| `app/guardrails/router.py` | Runs the right department rule packs and builds the combined brief |
| `app/departments/` | Rule packs for emergency, pharmacy, geriatrics, cardiology, and nephrology |
| `app/audit/ledger.py` | Append-only JSONL log for sign-offs and overrides |
| `tests/` | Adversarial safety-check and cross-department routing tests |
| `evals/run_benchmark.py` | Command-line benchmark runner with SHA-256 dataset tracking |
| `evals/results/latest.json` | Most recent benchmark scores and pass/fail thresholds |
| `data/synthetic/vignettes_older_adults.json` | Synthetic test cases (no real patient data) |
| `pyproject.toml` & `requirements.txt` | Pytest setup and required Python packages |
| `.gitignore` & `LICENSE` | Git ignore rules and MIT License |

## Quickstart
1. Create a virtual environment (`.venv`) and install `requirements.txt` plus `pytest`.
2. Run `.venv/bin/pytest tests -q`.
3. Run `.venv/bin/python -m evals.run_benchmark --dataset data/synthetic/vignettes_older_adults.json --out evals/results/latest.json --enforce-gates`.

## License
MIT License — see [LICENSE](LICENSE).
