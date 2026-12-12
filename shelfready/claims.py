"""Claim evaluation and market translation.

A claim is a legal statement, not a marketing preference: 'high fibre' means 6 g
per 100 g in the EU and 5.6 g per RACC in the US. This module answers three
questions the agent needs:

* does this claim hold, and by how much;
* what is the strongest claim of the same family that *does* hold here;
* if the pack carries one claim across markets, what must it say in each.
"""

from __future__ import annotations

from typing import Any

from . import rulepacks

FAMILY_MARKERS = {
    "fibre": ("fibre", "fiber"),
    "protein": ("protein",),
    "sugar": ("sugar",),
    "fat": ("fat",),
    "salt": ("salt", "sodium"),
    "calorie": ("calorie", "energy"),
}


def family(rule_id: str) -> str:
    tail = rule_id.split(".")[-1]
    for name, markers in FAMILY_MARKERS.items():
        if any(m in tail for m in markers):
            return name
    return tail


def value_and_basis(formulation, market: str, rule: dict[str, Any]) -> tuple[float, str]:
    from . import nutrition as nut

    nutrition = nut.compute(formulation)
    racc = rulepacks.racc(market, formulation.product.category)
    basis = rule.get("basis")
    nutrient = rule.get("nutrient")
    if basis == "per_100g":
        return float(nutrition.per_100g.get(nutrient, 0.0)), f"g/100 g"
    if basis == "per_racc":
        return float(nutrition.per_100g.get(nutrient, 0.0)) * racc / 100.0, f"g per {racc:g} g RACC"
    if basis == "energy_pct":
        protein_kcal = nutrition.per_100g.get("protein_g", 0.0) * 4.0
        energy = nutrition.per_100g.get("energy_kcal", 0.0) or 1.0
        return protein_kcal / energy * 100.0, "% of energy"
    if basis == "absolute":
        return float(nutrition.added_sugars_g), "g/100 g added sugars"
    return 0.0, ""


def _passes(value: float, rule: dict[str, Any]) -> bool:
    threshold = float(rule["threshold"])
    op = rule["op"]
    return {
        "<=": value <= threshold,
        "<": value < threshold,
        ">=": value >= threshold,
        ">": value > threshold,
        "==": abs(value - threshold) < 1e-9,
    }[op]


def evaluate(formulation, market: str, claim_text: str) -> dict[str, Any]:
    rule = rulepacks.match_claim(market, claim_text)
    if rule is None:
        return {"market": market, "claim": claim_text, "status": "unsupported", "rule": None}
    if rule.get("status") == "unverified":
        return {
            "market": market,
            "claim": claim_text,
            "status": "needs_evidence",
            "rule": rule,
            "requires": rule.get("requires", ""),
            "citation": rule.get("citation", ""),
        }
    value, unit = value_and_basis(formulation, market, rule)
    ok = _passes(value, rule)
    return {
        "market": market,
        "claim": claim_text,
        "status": "pass" if ok else "fail",
        "rule_id": rule["id"],
        "value": round(value, 3),
        "unit": unit,
        "threshold": rule["threshold"],
        "op": rule["op"],
        "citation": rule.get("citation", ""),
    }


def supported_claims(formulation, market: str, claim_text: str) -> list[dict[str, Any]]:
    """All claims of the same family, strongest first, with whether they hold."""
    rule = rulepacks.match_claim(market, claim_text)
    if rule is None or rule.get("status"):
        return []
    fam = family(rule["id"])
    rows = [r for r in rulepacks.load(market)["claims"] if family(r["id"]) == fam and not r.get("status")]
    descending = rule["op"] in (">=", ">")
    rows.sort(key=lambda row: float(row["threshold"]), reverse=descending)
    out = []
    for r in rows:
        value, unit = value_and_basis(formulation, market, r)
        out.append(
            {
                "rule_id": r["id"],
                "text": r["text"],
                "value": round(value, 3),
                "unit": unit,
                "threshold": r["threshold"],
                "op": r["op"],
                "passes": _passes(value, r),
                "citation": r.get("citation", ""),
            }
        )
    return out


def best_variant(formulation, market: str, claim_text: str) -> dict[str, Any] | None:
    for row in supported_claims(formulation, market, claim_text):
        if row["passes"]:
            return row
    return None


def translate(formulation, claims: list[str], markets: list[str]) -> dict[str, Any]:
    """Per market: what each pack claim becomes, what it needs, or why it fails."""
    result: dict[str, Any] = {}
    for market in markets:
        rows = []
        for claim in claims:
            verdict = evaluate(formulation, market, claim)
            if verdict["status"] == "fail":
                best = best_variant(formulation, market, claim)
                verdict["replacement"] = best
            rows.append(verdict)
        result[market] = rows
    return result
