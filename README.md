# Geriatric Clinical Decision Support & Reconciliation

> **Disclaimer:** Synthetic fixtures and decision-support scaffolding only. Not for autonomous diagnosis, prescribing, or real PHI.

## Overview

**Geriatric Clinical Decision Support & Reconciliation** is a Python repository for structured medication reconciliation and safety screening in older adults. It uses deterministic, fail-closed guardrails ahead of any model layer, blocking automatic merges on high-risk anomalies and requiring clinician attestation.

### Key Capabilities
- **Deterministic guardrails (`app/guardrails/reconciler.py`):** Flags prompt-injection attempts, missing allergy declarations, medication-list mismatches, out-of-range or contradictory vitals, red-flag escalations, and sharp blood-pressure deltas.
- **Adversarial tests (`tests/test_adversarial_guardrails.py`):** Verifies fail-closed behavior with `pytest`.
- **Benchmark runner (`evals/run_benchmark.py`):** Evaluates synthetic vignettes, records a SHA-256 dataset digest, enforces release gates, and writes `evals/results/latest.json`.
- **Synthetic fixtures (`data/synthetic/vignettes_older_adults.json`):** Non-PHI test cases for local checks and CI.

### Repository Contents
| Path | Purpose |
|---|---|
| `app/guardrails/reconciler.py` | Input schemas, injection checks, and reconciliation decisions |
| `tests/test_adversarial_guardrails.py` | `pytest` regression and adversarial guardrail tests |
| `evals/run_benchmark.py` | CLI benchmark runner with dataset hashing and gate checks |
| `evals/results/latest.json` | Latest benchmark metrics and provenance metadata |
| `data/synthetic/vignettes_older_adults.json` | Synthetic older-adult vignettes |
| `pyproject.toml` & `requirements.txt` | Pytest configuration and Python dependencies |
| `.gitignore` & `LICENSE` | Ignore rules and MIT License |

## Quickstart
1. Create `.venv` and install `requirements.txt` plus `pytest`.
2. Run `.venv/bin/pytest tests -q`.
3. Run `.venv/bin/python -m evals.run_benchmark --dataset data/synthetic/vignettes_older_adults.json --out evals/results/latest.json --enforce-gates`.

## License
MIT License — see [LICENSE](LICENSE).
