"""Drafting a label for a market.

The draft is deliberately a plain JSON object that a human, an LLM or another tool
could have produced. Verification compares it with the recipe, never with this
module's own output, which is what makes it worth running against a label written
somewhere else.
"""

from __future__ import annotations

import re
from typing import Any

from . import nutrition as nut
from . import rulepacks
from .taxonomy import emphasis_targets, ingredient, label_name, market_allergen_names

GENERIC_NAME_WORDS = {"bar", "bite", "cup", "pack", "the", "and", "with", "style", "mix", "soup", "yogurt", "yoghurt"}


def _quid_targets(formulation, market: str) -> dict[str, float]:
    """Ingredients whose name appears in the product name, with their percentage
    of the finished product (FIC Art. 22 QUID)."""
    if market == "us":
        return {}
    name_tokens = {t.rstrip("s") for t in re.findall(r"[a-z]+", formulation.product.name.lower())}
    targets: dict[str, float] = {}
    for item in formulation.sorted_items():
        row = ingredient(item.ingredient_id)
        candidates = {row["label"][market].lower()} | {s.lower() for s in row.get("synonyms", [])}
        words: set[str] = set()
        for phrase in candidates:
            words |= {w.rstrip("s") for w in re.findall(r"[a-z]+", phrase)}
        words -= GENERIC_NAME_WORDS
        if words & name_tokens:
            pct = item.grams / formulation.finished_g * 100.0
            if pct >= 1.0:
                targets[item.ingredient_id] = round(pct, 0)
    return targets


def _emphasise(label: str, term: str, market: str) -> str:
    if term.startswith("(") and term.endswith(")"):
        return f"{label} **{term}**"
    pattern = re.compile(re.escape(term), re.IGNORECASE)
    match = pattern.search(label)
    if not match:
        return f"{label} **({term})**"
    return f"{label[:match.start()]}**{match.group(0)}**{label[match.end():]}"


def ingredient_text(formulation, market: str) -> str:
    emphasis: dict[str, list[str]] = {}
    for ident, term in emphasis_targets(formulation, market):
        emphasis.setdefault(ident, []).append(term)
    quid = _quid_targets(formulation, market)
    parts: list[str] = []
    for item in formulation.sorted_items():
        text = label_name(item.ingredient_id, market)
        if item.ingredient_id in quid:
            text = f"{text} ({quid[item.ingredient_id]:.0f}%)"
        for term in emphasis.get(item.ingredient_id, []):
            text = _emphasise(text, term, market)
        parts.append(text[0].upper() + text[1:] if text else text)
    return ", ".join(parts) + "."


def net_quantity(formulation, market: str) -> str:
    grams = formulation.product.package_grams or formulation.finished_g
    if market == "us":
        ounces = grams / 28.349523125
        return f"{grams:g} g ({ounces:.1f} oz)"
    return f"{grams:g} g"


def render_draft(formulation, market: str, *, claims: list[str] | None = None) -> dict[str, Any]:
    nutrition = nut.compute(formulation)
    pack = rulepacks.load(market)
    product = formulation.product
    rows = nut.panel(formulation, nutrition, market)
    allergens = market_allergen_names(formulation, market)
    draft: dict[str, Any] = {
        "market": market,
        "rulepack_version": pack["version"],
        "product_name": product.name,
        "brand": product.brand,
        "net_quantity": net_quantity(formulation, market),
        "ingredients": ingredient_text(formulation, market),
        "claims": list(product.claims if claims is None else claims),
        "business": {"name": product.business_name, "address": product.address_for(market)},
        "best_before": product.best_before,
        "storage": product.storage,
        "origin": product.origin,
        "may_contain": list(product.may_contain),
        "nutrition": {
            "basis": pack["nutrition_basis"],
            "rows": rows,
            "per_100g": {k: round(v, 2) for k, v in nutrition.per_100g.items()},
        },
        "allergens": allergens,
        "allergen_statement": None,
        "quid": {label_name(k, market): v for k, v in _quid_targets(formulation, market).items()},
        "generated_by": "shelfready.render_draft",
    }
    if market == "us":
        draft["allergen_statement"] = ("Contains: " + ", ".join(allergens) + ".") if allergens else None
        draft["nutrition"]["serving"] = {
            "serving_size": f"{product.serving_description} ({product.serving_grams:g} g)",
            "servings_per_container": product.servings_per_package,
            "racc_g": pack["serving"]["racc_g"],
        }
    if market in ("eu", "uk"):
        draft["nutrition"]["per_serving_optional"] = None
        draft["operator_note"] = (
            "Name and address of the food business operator in the EU."
            if market == "eu"
            else "UK name and address of the food business operator or importer."
        )
    return draft


def as_text(draft: dict[str, Any]) -> str:
    """A plain-text rendering of a draft, for the terminal and for diffs."""
    lines = [draft.get("product_name", "").upper(), ""]
    lines.append(f"Net quantity: {draft.get('net_quantity', '')}")
    lines.append("")
    lines.append("Ingredients:")
    lines.append(draft.get("ingredients", ""))
    if draft.get("allergen_statement"):
        lines.append("")
        lines.append(draft["allergen_statement"])
    lines.append("")
    basis = draft.get("nutrition", {}).get("basis", "")
    lines.append(f"Nutrition ({basis.replace('_', ' ')}):")
    for row in draft.get("nutrition", {}).get("rows", []):
        label = ("    " if row.get("indent") else "") + str(row.get("label", row.get("key", "")))
        dv = f"  {row['dv']}% DV" if row.get("dv") is not None else ""
        lines.append(f"  {label}: {row.get('value', '')}{dv}")
    lines.append("")
    if draft.get("claims"):
        lines.append("Claims: " + ", ".join(draft["claims"]))
    if draft.get("may_contain"):
        lines.append("May contain: " + ", ".join(draft["may_contain"]))
    business = draft.get("business") or {}
    if business:
        lines.append(f"{business.get('name', '')}, {business.get('address', '')}")
    return "\n".join(lines)
