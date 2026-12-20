# Geriatric Clinical Decision Support & Reconciliation

> **Note:** Synthetic test fixtures and decision-support scaffolding only. It surfaces diagnostic differentials and workups for clinician review—not autonomous diagnosis, prescribing, or real patient data (PHI).

## Overview

**Geriatric Clinical Decision Support & Reconciliation** is a Python project for medication reconciliation, safety checks, and **diagnostic decision support** across departments. It does not make diagnoses on its own—instead, it surfaces possible diagnoses (differentials) and suggested workups for clinicians to review. Before any specialty rules run, a strict rule-based gate checks the case and blocks risky or incomplete inputs. Emergency, pharmacy, geriatrics, cardiology, and nephrology teams share one `correlation_id`, a common prerequisite checklist, and an audit log, while high-risk cases still require explicit human review before merging.

### Key Capabilities
- **Safety Gate (`app/guardrails/reconciler.py`):** Catches prompt injections, missing allergy declarations, medication mismatches, impossible vitals, red-flag symptoms, and sharp blood-pressure swings.
- **Router (`app/guardrails/router.py`):** Sends each case to the relevant specialty rule packs and combines the results into a `DiagnosticSupportBrief`.
- **Department Rule Packs (`app/departments/`):** Adds role-specific checklists, differential considerations (possible diagnoses to check), and suggested workups for emergency, pharmacy, geriatrics, cardiology, and nephrology.
- **Audit Log (`app/audit/ledger.py`):** Appends JSONL records of attestations and overrides, indexed by `correlation_id`.
- **Benchmarks & Tests (`evals/`, `tests/`):** Runs synthetic benchmark gates and adversarial `pytest` suites.

### Repository Contents
| Path | Purpose |
|---|---|
| `app/contracts/handoff.py` | Shared department types and the `DiagnosticSupportBrief` schema |
| `app/guardrails/reconciler.py` | Rule-based reconciliation and safety gate |
| `app/guardrails/router.py` | Multi-department rule dispatcher and brief builder |
| `app/departments/` | Rule packs for emergency, pharmacy, geriatrics, cardiology, and nephrology |
| `app/audit/ledger.py` | Append-only JSONL audit and override log |
| `tests/` | Adversarial guardrail and routing tests |
| `evals/run_benchmark.py` | CLI benchmark runner with SHA-256 dataset provenance |
| `evals/results/latest.json` | Latest benchmark metrics and gate thresholds |
| `data/synthetic/vignettes_older_adults.json` | Synthetic older-adult evaluation fixtures (no PHI) |
| `pyproject.toml` & `requirements.txt` | Pytest config and Python dependencies |
| `.gitignore` & `LICENSE` | Git ignore rules and MIT License |

## Quickstart
1. Create `.venv` and install `requirements.txt` plus `pytest`.
2. Run `.venv/bin/pytest tests -q`.
3. Run `.venv/bin/python -m evals.run_benchmark --dataset data/synthetic/vignettes_older_adults.json --out evals/results/latest.json --enforce-gates`.

## License
MIT License — see [LICENSE](LICENSE).
