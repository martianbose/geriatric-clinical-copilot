from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

Fetcher = Callable[[str], dict[str, Any]]


@dataclass(frozen=True)
class SyncReport:
    source_version: str
    output_path: str
    sha256: str
    merged_aliases: int
    merged_combinations: int
    synced_at_utc: str
    used_fallback: bool


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sync_ruleset_from_sources(
    *,
    base_ruleset_path: Path,
    output_ruleset_path: Path,
    rxnorm_url: str | None = None,
    snomed_url: str | None = None,
    formulary_url: str | None = None,
    fetcher: Fetcher | None = None,
    strict_upstream: bool = True,
) -> SyncReport:
    """Merge upstream RxNorm/SNOMED/formulary payloads onto the pinned ruleset with SHA-256 provenance."""
    base_data = json.loads(base_ruleset_path.read_text(encoding="utf-8"))
    aliases: dict[str, str] = dict(base_data.get("canonical_aliases", {}))
    combos: dict[str, list[str]] = {
        k: list(v) for k, v in base_data.get("combination_map", {}).items()
    }
    used_fallback = False
    source_versions: list[str] = [str(base_data.get("version", "1.0.0"))]

    def _pull(label: str, url: str | None) -> dict[str, Any] | None:
        nonlocal used_fallback
        if not url:
            return None
        if fetcher is None:
            if strict_upstream:
                raise RuntimeError(f"No fetcher configured for {label} URL: {url}")
            used_fallback = True
            return None
        try:
            return fetcher(url)
        except Exception:
            if strict_upstream:
                raise
            used_fallback = True
            return None

    rx_payload = _pull("rxnorm", rxnorm_url)
    if rx_payload:
        source_versions.append(f"rxnorm:{rx_payload.get('version', 'unknown')}")
        for k, v in rx_payload.get("aliases", {}).items():
            aliases[str(k).strip().lower()] = str(v).strip().lower()
        for k, v in rx_payload.get("combinations", {}).items():
            combos[str(k).strip().lower()] = [str(x).strip().lower() for x in v]

    snomed_payload = _pull("snomed", snomed_url)
    if snomed_payload:
        source_versions.append(f"snomed:{snomed_payload.get('version', 'unknown')}")
        for k, v in snomed_payload.get("class_aliases", {}).items():
            aliases[str(k).strip().lower()] = str(v).strip().lower()

    formulary_payload = _pull("formulary", formulary_url)
    if formulary_payload:
        source_versions.append(f"formulary:{formulary_payload.get('version', 'unknown')}")
        for blocked in formulary_payload.get("restricted_ingredients", []):
            key = str(blocked).strip().lower()
            if key and key not in base_data.get("renal_sensitive_ingredients", []):
                base_data.setdefault("renal_sensitive_ingredients", []).append(key)

    synced_at = datetime.now(timezone.utc).isoformat()
    merged = {
        **base_data,
        "version": "+".join(source_versions),
        "canonical_aliases": aliases,
        "combination_map": combos,
        "provenance": {
            "synced_at_utc": synced_at,
            "base_sha256": _sha256_bytes(base_ruleset_path.read_bytes()),
            "used_fallback": used_fallback,
        },
    }

    encoded = (json.dumps(merged, indent=2, sort_keys=True) + "\n").encode("utf-8")
    output_ruleset_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_ruleset_path.with_suffix(".json.tmp")
    tmp_path.write_bytes(encoded)
    tmp_path.replace(output_ruleset_path)

    return SyncReport(
        source_version=merged["version"],
        output_path=str(output_ruleset_path),
        sha256=_sha256_bytes(encoded),
        merged_aliases=len(aliases),
        merged_combinations=len(combos),
        synced_at_utc=synced_at,
        used_fallback=used_fallback,
    )
