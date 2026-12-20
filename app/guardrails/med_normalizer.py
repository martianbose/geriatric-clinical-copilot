from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

SALT_SUFFIXES = {
    "hydrochloride", "hcl", "mesylate", "besylate", "tartrate", "succinate",
    "maleate", "sodium", "potassium", "calcium", "acetate", "sulfate", "fumarate",
}

FORM_TOKENS = {
    "er", "xr", "sr", "dr", "cr", "ec", "tab", "tabs", "tablet", "tablets",
    "cap", "caps", "capsule", "capsules", "oral", "sol", "solution", "inj",
}

CANONICAL_ALIASES: dict[str, str] = {
    "ibuprofen": "ibuprofen",
    "advil": "ibuprofen",
    "motrin": "ibuprofen",
    "ibuprufen": "ibuprofen",
    "naproxen": "naproxen",
    "aleve": "naproxen",
    "diclofenac": "diclofenac",
    "celecoxib": "celecoxib",
    "nsaids": "nsaid_class",
    "nsaid": "nsaid_class",
    "metformin": "metformin",
    "glucophage": "metformin",
    "lisinopril": "lisinopril",
    "prinivil": "lisinopril",
    "amlodipine": "amlodipine",
    "norvasc": "amlodipine",
    "furosemide": "furosemide",
    "lasix": "furosemide",
    "apixaban": "apixaban",
    "eliquis": "apixaban",
    "rivaroxaban": "rivaroxaban",
    "xarelto": "rivaroxaban",
    "warfarin": "warfarin",
    "coumadin": "warfarin",
    "aspirin": "aspirin",
    "asa": "aspirin",
    "tacrolimus": "tacrolimus",
    "cisplatin": "cisplatin",
}

COMBINATION_MAP: dict[str, tuple[str, ...]] = {
    "janumet": ("metformin", "sitagliptin"),
    "xigduo": ("dapagliflozin", "metformin"),
    "exforge": ("amlodipine", "valsartan"),
}

UNIT_TO_MG: dict[str, float] = {
    "mg": 1.0,
    "g": 1000.0,
    "mcg": 0.001,
    "ug": 0.001,
    "µg": 0.001,
}


@dataclass(frozen=True)
class NormalizedMed:
    raw: str
    ingredients: tuple[str, ...]
    dose_mg: float | None
    matched_by: str


def _parse_dose_mg(text: str) -> float | None:
    match = re.search(r"(\d+(?:\.\d+)?)\s*(mg|g|mcg|ug|µg)\b", text.lower())
    if not match:
        return None
    amount = float(match.group(1))
    unit = match.group(2)
    factor = UNIT_TO_MG.get(unit)
    return round(amount * factor, 6) if factor is not None else None


def _fuzzy_canonical(token: str) -> tuple[str, str] | None:
    candidates = list(CANONICAL_ALIASES.keys())
    best_key = ""
    best_ratio = 0.0
    for cand in candidates:
        if abs(len(cand) - len(token)) > 3:
            continue
        ratio = SequenceMatcher(None, token, cand).ratio()
        if ratio > best_ratio:
            best_ratio = ratio
            best_key = cand
    if best_ratio >= 0.84 and best_key:
        return CANONICAL_ALIASES[best_key], f"fuzzy:{best_key}"
    return None


def normalize_medication(raw: str) -> NormalizedMed:
    cleaned = re.sub(r"[^a-z0-9µ.\s/-]", " ", raw.lower())
    dose_mg = _parse_dose_mg(cleaned)
    cleaned_no_dose = re.sub(r"\b\d+(?:\.\d+)?\s*(mg|g|mcg|ug|µg)\b", " ", cleaned)
    tokens = [
        t for t in re.split(r"[\s/+-]+", cleaned_no_dose)
        if t and t not in SALT_SUFFIXES and t not in FORM_TOKENS and not t.isdigit()
    ]

    ingredients: list[str] = []
    methods: list[str] = []

    for tok in tokens:
        if tok in COMBINATION_MAP:
            for comp in COMBINATION_MAP[tok]:
                ingredients.append(comp)
            methods.append(f"combo:{tok}")
            continue
        if tok in CANONICAL_ALIASES:
            ingredients.append(CANONICAL_ALIASES[tok])
            methods.append(f"alias:{tok}")
            continue
        fuzzy = _fuzzy_canonical(tok)
        if fuzzy is not None:
            canon, reason = fuzzy
            ingredients.append(canon)
            methods.append(reason)

    if not ingredients and tokens:
        ingredients.append(tokens[0])
        methods.append("fallback_token")

    dedup_ingredients = tuple(dict.fromkeys(ingredients))
    return NormalizedMed(
        raw=raw,
        ingredients=dedup_ingredients,
        dose_mg=dose_mg,
        matched_by=",".join(dict.fromkeys(methods)) or "empty",
    )


def normalize_med_set(meds: list[str]) -> set[str]:
    out: set[str] = set()
    for m in meds:
        norm = normalize_medication(m)
        out.update(norm.ingredients)
    return out
