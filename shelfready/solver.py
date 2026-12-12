"""Reformulation search: the smallest recipe change that satisfies a market set.

The search is deliberately small and explainable (beam search over a curated
substitution table, at most two changes), and every candidate is scored by
re-running the *verifier* on the modified recipe. The solver never claims a
result; it proposes, and the same engine that judged the original judges the fix.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import claims as claimlib
from . import labels, rulepacks
from . import nutrition as nut
from .models import Formulation, LineItem
from .taxonomy import allergens_present, ingredient

DATA_DIR = Path(__file__).resolve().parent / "data"
BEAM_WIDTH = 4


def _load(name: str) -> list[dict[str, Any]]:
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))[name.split(".")[0].rstrip("s")]


def _substitutions() -> list[dict[str, Any]]:
    return json.loads((DATA_DIR / "substitutions.json").read_text(encoding="utf-8"))


def _additions() -> list[dict[str, Any]]:
    return json.loads((DATA_DIR / "additions.json").read_text(encoding="utf-8"))["additions"]


def _grams_of(formulation: Formulation, ident: str) -> float:
    return sum(i.grams for i in formulation.items if i.ingredient_id == ident)


def _replace(formulation: Formulation, from_id: str, to_id: str, grams: float) -> Formulation:
    items: list[LineItem] = []
    replaced = False
    for item in formulation.items:
        if item.ingredient_id == from_id and not replaced:
            if to_id in [i.ingredient_id for i in items]:
                existing = next(i for i in items if i.ingredient_id == to_id)
                existing.grams = round(existing.grams + grams, 4)
            else:
                items.append(LineItem(to_id, round(grams, 4)))
            replaced = True
        else:
            items.append(LineItem(item.ingredient_id, item.grams))
    return formulation.with_items(items)


def _ratio_for(formulation: Formulation, from_id: str, to_id: str, preserve: str | None, grams: float) -> float:
    if not preserve:
        return grams
    try:
        from_value = float(ingredient(from_id)["nutrients"].get(preserve, 0) or 0)
        to_value = float(ingredient(to_id)["nutrients"].get(preserve, 0) or 0)
    except Exception:
        return grams
    if from_value <= 0 or to_value <= 0:
        return grams
    ratio = grams * from_value / to_value
    return max(grams * 0.5, min(grams * 2.0, ratio))


def _apply(formulation: Formulation, change: dict[str, Any]) -> Formulation:
    if change["kind"] == "substitute":
        candidate = _replace(formulation, change["from"], change["to"], change["grams"])
    else:
        items = [LineItem(i.ingredient_id, i.grams) for i in formulation.items]
        if change["id"] in [i.ingredient_id for i in items]:
            next(i for i in items if i.ingredient_id == change["id"]).grams = round(
                _grams_of(formulation, change["id"]) + change["grams"], 4
            )
        else:
            items.append(LineItem(change["id"], change["grams"]))
        candidate = formulation.with_items(items)
    # A single-serve product is its own net quantity: keep the declared weight honest
    # when an addition changes the finished mass.
    if float(candidate.product.servings_per_package or 1) == 1:
        finished = round(candidate.finished_g, 1)
        candidate.product.serving_grams = finished
        candidate.product.package_grams = finished
    return candidate


def _options(formulation: Formulation) -> list[dict[str, Any]]:
    present = {i.ingredient_id for i in formulation.items}
    options: list[dict[str, Any]] = []
    for sub in _substitutions():
        if sub["from"] not in present:
            continue
        grams = _grams_of(formulation, sub["from"])
        target_present = sub["to"] in present
        if target_present and sub.get("preserve") is None:
            continue
        for preserve in (sub.get("preserve"), None):
            amount = _ratio_for(formulation, sub["from"], sub["to"], preserve, grams)
            if abs(amount - grams) < 0.05 and preserve is not None:
                continue
            options.append(
                {
                    "kind": "substitute",
                    "from": sub["from"],
                    "to": sub["to"],
                    "grams": round(amount, 2),
                    "note": sub.get("note", ""),
                    "label": f"{round(grams, 2):g} g {ingredient(sub['from'])['label']['eu']} → {round(amount, 2):g} g {ingredient(sub['to'])['label']['eu']}",
                }
            )
    for add in _additions():
        for grams in add["grams"]:
            options.append(
                {
                    "kind": "add",
                    "id": add["id"],
                    "grams": float(grams),
                    "note": add.get("note", ""),
                    "label": f"add {grams:g} g {ingredient(add['id'])['label']['eu']}",
                }
            )
    return options


def _evaluate(formulation: Formulation, goals: dict[str, Any]) -> dict[str, Any]:
    from .verify import verify

    markets = goals.get("markets") or list(rulepacks.markets())
    keep = list(goals.get("keep_claims", formulation.product.claims))
    remove = set(goals.get("remove_allergens", []))
    drafts = {m: labels.render_draft(formulation, m, claims=keep) for m in markets}
    results = {m: verify(formulation, m, drafts[m]) for m in markets}
    clean = [m for m in markets if results[m]["counts"]["critical"] == 0 and results[m]["counts"]["major"] == 0 and results[m]["counts"]["unverified"] == 0]
    claim_rows = {
        m: [claimlib.evaluate(formulation, m, c) for c in keep] for m in markets
    }
    claims_ok = all(row["status"] == "pass" for rows in claim_rows.values() for row in rows)
    allergens_ok = True
    for m in markets:
        present = allergens_present(formulation, m)
        if remove & set(present):
            allergens_ok = False
    nutrition = nut.compute(formulation)
    changed = 0.0
    base = goals.get("_baseline")
    if base is not None:
        for item in formulation.items:
            changed += abs(item.grams - _grams_of(base, item.ingredient_id))
        for item in base.items:
            changed += abs(item.grams - _grams_of(formulation, item.ingredient_id))
        changed /= 2
    score = 40.0 * len(clean) + (12.0 if claims_ok else 0.0) + (12.0 if allergens_ok else 0.0)
    score -= 3.0 * sum(r["counts"]["critical"] for r in results.values())
    score -= 1.5 * sum(r["counts"]["major"] for r in results.values())
    score -= 0.4 * changed
    return {
        "score": round(score, 2),
        "markets_clean": clean,
        "claims_ok": claims_ok,
        "allergens_ok": allergens_ok,
        "verdicts": {m: {"verdict": results[m]["verdict"], "score": results[m]["score"], "counts": results[m]["counts"]} for m in markets},
        "claims": claim_rows,
        "per_100g": {
            "energy_kcal": round(nutrition.per_100g["energy_kcal"], 1),
            "protein_g": round(nutrition.per_100g["protein_g"], 2),
            "fibre_g": round(nutrition.per_100g["fibre_g"], 2),
            "sugars_g": round(nutrition.per_100g["sugars_g"], 2),
            "salt_g": round(nutrition.per_100g["salt_g"], 3),
        },
        "allergens": {m: sorted(allergens_present(formulation, m)) for m in markets},
    }


def reformulate(formulation: Formulation, goals: dict[str, Any] | None = None) -> dict[str, Any]:
    goals = dict(goals or {})
    goals.setdefault("markets", list(rulepacks.markets()))
    goals.setdefault("keep_claims", list(formulation.product.claims))
    goals["_baseline"] = formulation
    max_swaps = int(goals.get("max_steps", 2))
    baseline = _evaluate(formulation, goals)

    seen: set[tuple] = set()
    beam: list[tuple[Formulation, list[dict[str, Any]]]] = [(formulation, [])]
    results: list[dict[str, Any]] = []
    for _ in range(max_swaps):
        nxt: list[tuple[Formulation, list[dict[str, Any]]]] = []
        for current, changes in beam:
            for option in _options(current):
                if any(c["kind"] == "substitute" and c["to"] == option.get("to") for c in changes):
                    continue
                candidate = _apply(current, option)
                key = tuple(sorted((i.ingredient_id, round(i.grams, 2)) for i in candidate.items))
                if key in seen:
                    continue
                seen.add(key)
                metrics = _evaluate(candidate, goals)
                new_changes = changes + [option]
                results.append(
                    {
                        "changes": new_changes,
                        "summary": "; ".join(c["label"] for c in new_changes),
                        "formulation": candidate.as_dict(),
                        "metrics": metrics,
                        "steps": len(new_changes),
                    }
                )
                nxt.append((candidate, new_changes))
        beam = sorted(nxt, key=lambda pair: -_evaluate(pair[0], goals)["score"])[:BEAM_WIDTH]

    results.sort(key=lambda r: (-r["metrics"]["score"], r["steps"]))
    improved = [row for row in results if row["metrics"]["score"] > baseline["score"] + 0.01]
    best = improved[:3]
    for row in best:
        row["delta_vs_baseline"] = {
            key: round(row["metrics"]["per_100g"][key] - baseline["per_100g"][key], 2)
            for key in baseline["per_100g"]
        }
    note = ""
    if not best:
        note = (
            "No recipe change improves on the current formulation for these goals; "
            "the pack is already lawful in every target market."
        )
    return {
        "goals": {k: v for k, v in goals.items() if not k.startswith("_")},
        "baseline": {"metrics": baseline, "formulation": formulation.as_dict()},
        "candidates": best,
        "note": note,
    }
