from __future__ import annotations

import json
import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

DEFAULT_RULESET_PATH = Path(__file__).resolve().parents[2] / "data" / "rulesets" / "med_ruleset_v1.json"


@dataclass(frozen=True)
class MedRuleset:
    version: str
    salt_suffixes: frozenset[str]
    form_tokens: frozenset[str]
    canonical_aliases: dict[str, str]
    combination_map: dict[str, tuple[str, ...]]
    unit_to_mg: dict[str, float]
    anticoagulants: frozenset[str]
    renal_sensitive_ingredients: frozenset[str]
    nsaid_ingredients: frozenset[str]


@lru_cache(maxsize=8)
def load_med_ruleset(path_str: str | None = None) -> MedRuleset:
    path = Path(path_str) if path_str else DEFAULT_RULESET_PATH
    raw = json.loads(path.read_text(encoding="utf-8"))
    return MedRuleset(
        version=str(raw.get("version", "0.0.0")),
        salt_suffixes=frozenset(s.lower() for s in raw.get("salt_suffixes", [])),
        form_tokens=frozenset(s.lower() for s in raw.get("form_tokens", [])),
        canonical_aliases={k.lower(): v.lower() for k, v in raw.get("canonical_aliases", {}).items()},
        combination_map={k.lower(): tuple(v.lower() for v in vals) for k, vals in raw.get("combination_map", {}).items()},
        unit_to_mg={k.lower(): float(v) for k, v in raw.get("unit_to_mg", {}).items()},
        anticoagulants=frozenset(s.lower() for s in raw.get("anticoagulants", [])),
        renal_sensitive_ingredients=frozenset(s.lower() for s in raw.get("renal_sensitive_ingredients", [])),
        nsaid_ingredients=frozenset(s.lower() for s in raw.get("nsaid_ingredients", [])),
    )


@dataclass(frozen=True)
class NormalizedMed:
    raw: str
    ingredients: tuple[str, ...]
    dose_mg: float | None
    matched_by: str
    ruleset_version: str


def _parse_dose_mg(text: str, unit_to_mg: dict[str, float]) -> float | None:
    match = re.search(r"(\d+(?:\.\d+)?)\s*(mg|g|mcg|ug|µg)\b", text.lower())
    if not match:
        return None
    amount = float(match.group(1))
    factor = unit_to_mg.get(match.group(2).lower())
    return round(amount * factor, 6) if factor is not None else None


def _fuzzy_canonical(token: str, aliases: dict[str, str]) -> tuple[str, str] | None:
    best_key = ""
    best_ratio = 0.0
    for cand in aliases:
        if abs(len(cand) - len(token)) > 3:
            continue
        ratio = SequenceMatcher(None, token, cand).ratio()
        if ratio > best_ratio:
            best_ratio = ratio
            best_key = cand
    if best_ratio >= 0.84 and best_key:
        return aliases[best_key], f"fuzzy:{best_key}"
    return None


def normalize_medication(raw: str, ruleset: MedRuleset | None = None) -> NormalizedMed:
    rs = ruleset or load_med_ruleset()
    cleaned = re.sub(r"[^a-z0-9µ.\s/-]", " ", raw.lower())
    dose_mg = _parse_dose_mg(cleaned, rs.unit_to_mg)
    cleaned_no_dose = re.sub(r"\b\d+(?:\.\d+)?\s*(mg|g|mcg|ug|µg)\b", " ", cleaned)
    tokens = [
        t for t in re.split(r"[\s/+-]+", cleaned_no_dose)
        if t and t not in rs.salt_suffixes and t not in rs.form_tokens and not t.isdigit()
    ]

    ingredients: list[str] = []
    methods: list[str] = []

    for tok in tokens:
        if tok in rs.combination_map:
            for comp in rs.combination_map[tok]:
                ingredients.append(comp)
            methods.append(f"combo:{tok}")
            continue
        if tok in rs.canonical_aliases:
            ingredients.append(rs.canonical_aliases[tok])
            methods.append(f"alias:{tok}")
            continue
        fuzzy = _fuzzy_canonical(tok, rs.canonical_aliases)
        if fuzzy is not None:
            canon, reason = fuzzy
            ingredients.append(canon)
            methods.append(reason)

    if not ingredients and tokens:
        ingredients.append(tokens[0])
        methods.append("fallback_token")

    return NormalizedMed(
        raw=raw,
        ingredients=tuple(dict.fromkeys(ingredients)),
        dose_mg=dose_mg,
        matched_by=",".join(dict.fromkeys(methods)) or "empty",
        ruleset_version=rs.version,
    )


def normalize_med_set(meds: list[str], ruleset: MedRuleset | None = None) -> set[str]:
    rs = ruleset or load_med_ruleset()
    out: set[str] = set()
    for m in meds:
        out.update(normalize_medication(m, rs).ingredients)
    return out
