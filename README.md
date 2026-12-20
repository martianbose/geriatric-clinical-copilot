# Geriatric Clinical Decision Support & Reconciliation

> **Disclaimer:** Synthetic fixtures and decision-support scaffolding only. Not for autonomous diagnosis, prescribing, or real PHI.

## Overview

**Geriatric Clinical Decision Support & Reconciliation** is a Python repository for structured medication reconciliation, safety gating, and cross-department diagnostic support. It places a deterministic, fail-closed safety kernel ahead of specialty rule packs so emergency, pharmacy, geriatrics, and specialist teams share one correlation ID, prerequisite checklist, and attestation ledger without allowing autonomous merges on high-risk cases.

### Key Capabilities
- **Universal Safety Kernel (`app/guardrails/reconciler.py`):** Blocks prompt injections, missing allergy declarations, medication mismatches, impossible vitals, red-flag escalations, and sudden BP deltas.
- **Cross-Department Router (`app/guardrails/router.py`):** Fans out cases across specialty rule packs and returns a unified `DiagnosticSupportBrief`.
- **Department & Specialist Packs (`app/departments/`):** Adds targeted prerequisites, differential considerations, and workup suggestions for emergency, pharmacy, geriatrics, cardiology, and nephrology.
- **Audit Ledger (`app/audit/ledger.py`):** Appends JSONL attestation and override records keyed by `correlation_id`.
- **Benchmarking & Tests (`evals/`, `tests/`):** Enforces synthetic evaluation gates and adversarial `pytest` suites.

### Repository Contents
| Path | Purpose |
|---|---|
| `app/contracts/handoff.py` | Shared department types and `DiagnosticSupportBrief` schema |
| `app/guardrails/reconciler.py` | Deterministic-first reconciliation and safety kernel |
| `app/guardrails/router.py` | Multi-department rule-pack dispatcher and brief builder |
| `app/departments/` | Emergency, pharmacy, geriatrics, cardiology, and nephrology rule packs |
| `app/audit/ledger.py` | Append-only JSONL audit and attestation logger |
| `tests/` | Adversarial guardrail and cross-department routing tests |
| `evals/run_benchmark.py` | CLI benchmark runner with SHA-256 dataset provenance |
| `evals/results/latest.json` | Latest generated benchmark metrics and gate thresholds |
| `data/synthetic/vignettes_older_adults.json` | Synthetic non-PHI evaluation fixtures |
| `pyproject.toml` & `requirements.txt` | Pytest configuration and dependencies |
| `.gitignore` & `LICENSE` | Repository hygiene rules and MIT License |

## Quickstart
1. Create `.venv` and install `requirements.txt` plus `pytest`.
2. Run `.venv/bin/pytest tests -q`.
3. Run `.venv/bin/python -m evals.run_benchmark --dataset data/synthetic/vignettes_older_adults.json --out evals/results/latest.json --enforce-gates`.

## License
MIT License — see [LICENSE](LICENSE).
