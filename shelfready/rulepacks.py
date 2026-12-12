"""Loading and indexing rule packs.

Rule packs are data, not code: thresholds, reference values, citations and required
fields live in JSON so a compliance team can review and version them without
touching the engine. The arithmetic that cannot sensibly be data (FDA rounding
ladders, energy factors) lives in :mod:`shelfready.nutrition` and carries the
rule-pack citation in every finding it produces.
"""

from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

RULEPACK_DIR = Path(__file__).resolve().parent / "rulepacks"
MARKETS = ("us", "eu", "uk")


@lru_cache(maxsize=8)
def load(market: str) -> dict[str, Any]:
    path = RULEPACK_DIR / f"{market}.json"
    if not path.exists():
        raise ValueError(f"No rule pack for market {market!r}. Available: {', '.join(MARKETS)}")
    return json.loads(path.read_text(encoding="utf-8"))


def markets() -> list[str]:
    return [m for m in MARKETS if (RULEPACK_DIR / f"{m}.json").exists()]


def version(market: str) -> str:
    return str(load(market).get("version", "unversioned"))


def digest(market: str) -> str:
    raw = (RULEPACK_DIR / f"{market}.json").read_bytes()
    return hashlib.sha256(raw).hexdigest()


def describe(market: str) -> dict[str, Any]:
    pack = load(market)
    return {
        "market": market,
        "title": pack["title"],
        "authority": pack["authority"],
        "version": pack["version"],
        "sha256": digest(market),
        "nutrition_basis": pack["nutrition_basis"],
        "claims": [c["id"] for c in pack["claims"]],
        "required_fields": [f["id"] for f in pack["required_fields"]],
    }


def _normalise(text: str) -> str:
    return " ".join(str(text).lower().replace("-", " ").split())


def claim_index(market: str) -> dict[str, dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}
    pack = load(market)
    for rule in pack["claims"]:
        index[_normalise(rule["text"])] = rule
        for syn in rule.get("synonyms", []):
            index[_normalise(syn)] = rule
    return index


def match_claim(market: str, text: str) -> dict[str, Any] | None:
    return claim_index(market).get(_normalise(text))


def unsupported_terms(market: str) -> list[str]:
    return [t.lower() for t in load(market).get("unsupported_claim_terms", [])]


def required_fields(market: str) -> list[dict[str, Any]]:
    return list(load(market)["required_fields"])


def citation(market: str, key: str) -> str:
    return str(load(market).get("citations", {}).get(key, ""))


def racc(market: str, category: str | None) -> float:
    """Reference amount customarily consumed for a product category (US only)."""
    serving = load(market).get("serving") or {}
    by_cat = serving.get("racc_by_category") or {}
    if category and category in by_cat:
        return float(by_cat[category])
    return float(serving.get("racc_g") or 40.0)
