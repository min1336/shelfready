"""Verification: compare a label draft with the recipe, the rule pack and the law.

Every finding carries what was checked, the values that produced it, the provision
it rests on and the smallest fix. Nothing here trusts the draft: nutrition is
recomputed, allergens are re-derived, and claims are re-evaluated against the
threshold that applies in that market.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from . import labels, rulepacks
from . import nutrition as nut
from .taxonomy import (
    allergens_present,
    ingredient,
    label_name,
    resolve_ingredient_id,
    UnknownIngredient,
)

SEVERITIES = ("critical", "major", "unverified", "minor", "advisory")
CATEGORIES = ("structure", "ingredients", "allergens", "nutrition", "claims", "data")


def _finding(
    fid: str,
    market: str,
    severity: str,
    category: str,
    title: str,
    *,
    detail: str = "",
    basis: str = "",
    fix: str = "",
    evidence: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "id": f"{market}.{fid}",
        "market": market,
        "severity": severity,
        "category": category,
        "title": title,
        "detail": detail,
        "basis": basis,
        "fix": fix,
        "evidence": evidence or {},
    }


# --------------------------------------------------------------------------- #
# Draft parsing helpers
# --------------------------------------------------------------------------- #


def _ingredients_text(draft: dict[str, Any]) -> str:
    raw = draft.get("ingredients") or draft.get("ingredient_list") or ""
    if isinstance(raw, list):
        raw = ", ".join(str(x) for x in raw)
    return str(raw)


def _split_top_level(text: str) -> list[str]:
    parts, depth, current = [], 0, ""
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        if ch == "," and depth == 0:
            parts.append(current)
            current = ""
        else:
            current += ch
    if current.strip():
        parts.append(current)
    return [p.strip() for p in parts if p.strip()]


def _strip_markup(text: str) -> tuple[str, list[str]]:
    bold = re.findall(r"\*\*(.+?)\*\*", text)
    plain = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    plain = re.sub(r"</?b>|</?strong>", "", plain, flags=re.IGNORECASE)
    return plain, [b.strip() for b in bold]


def _resolve_draft_name(text: str) -> str | None:
    base = re.sub(r"\(\d+(\.\d+)?\s*%\)", "", text).strip()
    base = re.sub(r"\((?:milk|nuts?|gluten|soya?|sesame|egg|fish|celery|mustard|lupin|sulphites?|crustaceans?)\)$", "", base, flags=re.I)
    base = base.strip(" .;")
    try:
        return resolve_ingredient_id(base)
    except UnknownIngredient:
        # try the first noun-ish token group ("oat and seed mix" -> "oats")
        first = re.split(r"[()]", base)[0].strip()
        try:
            return resolve_ingredient_id(first)
        except UnknownIngredient:
            return None


def _draft_ingredients(draft: dict[str, Any]) -> list[dict[str, Any]]:
    text, _ = _strip_markup(_ingredients_text(draft))
    rows: list[dict[str, Any]] = []
    for position, part in enumerate(_split_top_level(text)):
        plain, bold = _strip_markup(part)
        percent = None
        m = re.search(r"\((\d+(?:\.\d+)?)\s*%\)", plain)
        if m:
            percent = float(m.group(1))
        rows.append(
            {
                "position": position,
                "text": part.strip(),
                "plain": plain.strip(" .;"),
                "bold": bold,
                "percent": percent,
                "ingredient_id": _resolve_draft_name(plain),
            }
        )
    return rows


# --------------------------------------------------------------------------- #
# Checks
# --------------------------------------------------------------------------- #


def _check_required(formulation, market: str, draft: dict[str, Any]) -> list[dict[str, Any]]:
    pack = rulepacks.load(market)
    out: list[dict[str, Any]] = []
    for field in pack["required_fields"]:
        fid, severity, citation = field["id"], field["severity"], field["citation"]
        present = True
        detail = ""
        if fid == "product_name":
            present = bool(str(draft.get("product_name", "")).strip())
            detail = "The name of the food is the first thing a shopper and an inspector read."
        elif fid == "net_quantity":
            text = str(draft.get("net_quantity", ""))
            present = bool(re.search(r"\d", text))
            if market == "us":
                has_metric = bool(re.search(r"\d+\s*(g|kg|ml|l)\b", text, re.I))
                has_customary = bool(re.search(r"\d+(\.\d+)?\s*(oz|lb)\b", text, re.I))
                present = present and has_metric and has_customary
                detail = f"Draft net quantity: {text!r}. US labels declare metric followed by US customary, e.g. '45 g (1.6 oz)'."
            else:
                present = present and bool(re.search(r"\d+\s*(g|kg|ml|l)\b", text, re.I))
                detail = f"Draft net quantity: {text!r}."
            if present:
                match = re.search(r"(\d+(?:\.\d+)?)\s*(kg|g|ml|l)\b", text, re.I)
                if match:
                    value = float(match.group(1))
                    unit = match.group(2).lower()
                    grams = value * (1000 if unit == "kg" else 1)
                    finished = formulation.finished_g
                    drift = abs(grams - finished) / finished * 100.0
                    if drift > 2.0:
                        present = False
                        severity = "major" if drift > 5.0 else "minor"
                        detail = (
                            f"The recipe finishes at {finished:.1f} g but the pack declares {grams:g} g ({drift:.1f}% apart). "
                            "Net quantity is a measured legal statement, not a design choice."
                        )
                        out.append(
                            _finding(
                                "net_quantity_mismatch",
                                market,
                                severity,
                                "structure",
                                "Net quantity does not match the finished weight",
                                detail=detail,
                                basis="21 CFR 101.7 / FIC Art. 23 and Annex IX",
                                fix=f"Declare {finished:.0f} g, or adjust the recipe to finish at the declared weight.",
                            )
                        )
                        continue
        elif fid == "ingredient_list":
            present = bool(_ingredients_text(draft).strip())
        elif fid in ("allergen_statement", "allergen_emphasis"):
            continue  # reported per allergen by _check_allergens
        elif fid == "quid":
            targets = labels._quid_targets(formulation, market)
            if not targets:
                continue
            text = _ingredients_text(draft)
            present = any(re.search(r"\d+\s*%", part) for part in _split_top_level(text))
            detail = "Ingredients named in the product name need a percentage: " + ", ".join(
                f"{label_name(k, market)}" for k in targets
            )
        elif fid == "nutrition_declaration":
            present = bool((draft.get("nutrition") or {}).get("rows"))
        elif fid in ("business_name", "uk_address"):
            business = draft.get("business") or {}
            name = str(business.get("name") or "").strip()
            address = str(business.get("address") or "").strip()
            present = bool(name and address)
            detail = f"Draft operator: {name!r}, {address!r}."
            if present and market == "uk" and not re.search(r"uk|united kingdom|england|scotland|wales|northern ireland", address, re.I):
                present = False
                detail = "The address on a UK label must be a UK address (importer or operator)."
            if present and market == "eu" and re.search(r"united kingdom|\buk\b", address, re.I) and not re.search(
                r"netherlands|germany|france|belgium|ireland|spain|italy|poland|sweden|denmark|finland|portugal|austria|czech|hungary|romania|greece|croatia|slovak|slovenia|bulgaria|estonia|latvia|lithuania|luxembourg|malta|cyprus", address, re.I
            ):
                present = False
                detail = "An EU label needs an EU-established operator or importer address (FIC Art. 8)."
        elif fid == "best_before":
            if market == "us":
                continue
            present = bool(str(draft.get("best_before") or "").strip())
        elif fid == "storage":
            present = bool(str(draft.get("storage") or "").strip())
        elif fid == "country_of_origin":
            present = bool(str(draft.get("origin") or "").strip()) or not formulation.product.country_of_origin_supplied
            detail = "Failure to give the country of origin where it would mislead is prohibited."
        elif fid == "language":
            continue  # always advisory, handled below
        elif fid == "ppds_note":
            continue

        if not present:
            out.append(
                _finding(
                    f"missing_{fid}",
                    market,
                    severity,
                    "structure",
                    f"Missing or incomplete: {field['label']}",
                    detail=detail,
                    basis=citation,
                    fix=f"Add {field['label'].lower()} to the {market.upper()} label.",
                )
            )

    if market == "eu":
        out.append(
            _finding(
                "language_advisory",
                market,
                "advisory",
                "structure",
                "Member-state language version still needed",
                detail="The draft is in English. Art. 15 requires the mandatory particulars in a language easily understood in the member state of sale.",
                basis="FIC Art. 15",
                fix="Translate the mandatory particulars for each member state of sale; keep the numbers identical.",
            )
        )
    if market == "uk":
        out.append(
            _finding(
                "ppds_advisory",
                market,
                "advisory",
                "structure",
                "PPDS check for loose or deli sales",
                detail="If any of this product is sold prepacked for direct sale, the product name and a full ingredient list with allergens emphasised must be on the pack ('Natasha's Law').",
                basis="Food Information (Amendment) Regulations 2019",
                fix="If PPDS applies, add the full ingredient list to the pack face and check the label with labelproof again.",
            )
        )
    return out


def _check_ingredients(formulation, market: str, draft: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    rows = _draft_ingredients(draft)
    by_id = {i.ingredient_id: i for i in formulation.items}
    seen: list[tuple[str, float, int]] = []

    for row in rows:
        ident = row["ingredient_id"]
        if ident is None:
            out.append(
                _finding(
                    "unknown_ingredient",
                    market,
                    "major",
                    "ingredients",
                    f"Draft ingredient not recognised: '{row['plain']}'",
                    detail="The verifier could not match this name to the composition table, so its allergens and nutrients are unverified.",
                    basis=rulepacks.citation(market, "ingredient_order"),
                    fix="Use the declaration name from the composition table, or add the ingredient and its composition first.",
                    evidence={"text": row["plain"], "position": row["position"]},
                )
            )
            continue
        if ident not in by_id:
            out.append(
                _finding(
                    "extra_ingredient",
                    market,
                    "major",
                    "ingredients",
                    f"Ingredient on the label is not in the recipe: {label_name(ident, market)}",
                    detail="A declared ingredient that the recipe does not contain is a misdescription of the food.",
                    basis="FIC Art. 7 (fair information) / 21 CFR 101.4",
                    fix="Remove the ingredient from the draft or add it to the recipe with its weight.",
                    evidence={"ingredient_id": ident},
                )
            )
            continue
        if ident not in [s[0] for s in seen]:
            seen.append((ident, by_id[ident].grams, row["position"]))

    declared = {s[0] for s in seen}
    for ident, item in by_id.items():
        if ident not in declared:
            out.append(
                _finding(
                    "undisclosed_ingredient",
                    market,
                    "critical",
                    "ingredients",
                    f"Ingredient missing from the label: {label_name(ident, market)}",
                    detail=f"{label_name(ident, market)} is {item.grams:g} g of the recipe and must appear in the ingredient list.",
                    basis=rulepacks.citation(market, "ingredient_order"),
                    fix=f"Add '{label_name(ident, market)}' at its weight position.",
                    evidence={"ingredient_id": ident, "grams": item.grams},
                )
            )

    # order: descending by weight as used
    for earlier, later in zip(seen, seen[1:]):
        if later[1] > earlier[1] * 1.02:
            out.append(
                _finding(
                    "ingredient_order",
                    market,
                    "major",
                    "ingredients",
                    f"Ingredient order is wrong: {label_name(earlier[0], market)} before {label_name(later[0], market)}",
                    detail=(
                        f"'{label_name(earlier[0], market)}' ({earlier[1]:g} g) is listed before "
                        f"'{label_name(later[0], market)}' ({later[1]:g} g), but it weighs less."
                    ),
                    basis=rulepacks.citation(market, "ingredient_order"),
                    fix=f"Move '{label_name(later[0], market)}' before '{label_name(earlier[0], market)}'.",
                    evidence={"earlier_g": earlier[1], "later_g": later[1]},
                )
            )
            break

    # QUID values
    if market in ("eu", "uk"):
        expected = labels._quid_targets(formulation, market)
        for row in rows:
            ident = row["ingredient_id"]
            if ident in expected and row["percent"] is not None:
                if abs(row["percent"] - expected[ident]) > 1.0:
                    out.append(
                        _finding(
                            "quid_value",
                            market,
                            "minor",
                            "ingredients",
                            f"QUID looks wrong for {label_name(ident, market)}",
                            detail=f"Draft declares {row['percent']:g}%, the recipe gives {expected[ident]:.0f}% of the finished product.",
                            basis=rulepacks.citation(market, "quid"),
                            fix=f"Declare {expected[ident]:.0f}%.",
                            evidence={"declared": row["percent"], "expected": expected[ident]},
                        )
                    )
    if market == "us":
        for row in rows:
            if row["percent"] is not None:
                out.append(
                    _finding(
                        "us_percentage_in_list",
                        market,
                        "minor",
                        "ingredients",
                        "Percentage in the US ingredient list",
                        detail="US ingredient lists do not carry QUID percentages; they read as a recipe disclosure and are best removed.",
                        basis="21 CFR 101.4",
                        fix="Remove the percentage from the US ingredient list.",
                    )
                )
                break
    return out


def _check_allergens(formulation, market: str, draft: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    present = allergens_present(formulation, market)
    text = _ingredients_text(draft)
    plain, bold = _strip_markup(text)
    bold_text = " ".join(bold).lower()
    lower_plain = plain.lower()

    if market == "us":
        statement = str(draft.get("allergen_statement") or "").strip()
        if not present:
            if statement and not re.search(r"\bnone\b", statement, re.I):
                out.append(
                    _finding(
                        "allergen_statement_extra",
                        market,
                        "minor",
                        "allergens",
                        "'Contains' statement names an allergen the recipe does not contain",
                        detail=f"Draft: {statement!r}",
                        basis=rulepacks.citation(market, "allergen_emphasis"),
                        fix="Remove the allergen from the statement, or declare it in the recipe.",
                    )
                )
        else:
            if not statement:
                out.append(
                    _finding(
                        "allergen_statement_missing",
                        market,
                        "critical",
                        "allergens",
                        "No 'Contains' statement",
                        detail="This recipe contains: " + ", ".join(e["display"] for e in present.values()),
                        basis=rulepacks.citation(market, "allergen_emphasis"),
                        fix="Add 'Contains: " + ", ".join(e["display"] for e in present.values()) + ".'",
                    )
                )
            else:
                for aid, entry in present.items():
                    name = entry["display"]
                    keys = {name.lower()} | {d.lower() for d in entry["details"]}
                    if not any(k and k in statement.lower() for k in keys):
                        out.append(
                            _finding(
                                f"allergen_undeclared_{aid}",
                                market,
                                "critical",
                                "allergens",
                                f"Major food allergen not declared: {name}",
                                detail=f"The recipe contains {name}, but the statement reads {statement!r}.",
                                basis="21 CFR 101.4(a)(1); FALCPA section 203",
                                fix=f"Add '{name}' to the 'Contains' statement.",
                                evidence={"allergen": aid, "details": entry["details"]},
                            )
                        )
                # FALCPA allows the 'Contains' statement to carry the declaration, so
                # an allergen named only there is compliant in the US. No further check.
    else:
        if "contains:" in lower_plain:
            out.append(
                _finding(
                    "contains_box_in_eu",
                    market,
                    "major",
                    "allergens",
                    "A 'Contains:' box is not the EU/UK mechanism",
                    detail="EU/UK labels emphasise the allergen inside the ingredient list (bold, capitals or underline). A separate 'Contains' line does not satisfy Art. 21.",
                    basis=rulepacks.citation(market, "allergen_emphasis"),
                    fix="Bold the allergen term inside the ingredient list and remove the separate 'Contains' line.",
                )
            )
        if not present:
            return out
        for aid, entry in present.items():
            terms = set(entry["details"]) | {entry["display"]}
            if aid == "gluten_cereal":
                terms = set(entry["details"])
            emphasised = any(t.lower() in bold_text for t in terms if t)
            in_list = any(t.lower() in lower_plain for t in terms if t)
            if not in_list:
                out.append(
                    _finding(
                        f"allergen_undeclared_{aid}",
                        market,
                        "critical",
                        "allergens",
                        f"Allergen missing from the ingredient list: {entry['display']}",
                        detail=f"The recipe contains {entry['display']}, which Annex II requires to be named.",
                        basis=rulepacks.citation(market, "allergen_emphasis"),
                        fix=f"Name the allergen source in the ingredient list, e.g. 'whey protein isolate (milk)'.",
                        evidence={"allergen": aid, "details": entry["details"]},
                    )
                )
            elif not emphasised:
                out.append(
                    _finding(
                        f"allergen_not_emphasised_{aid}",
                        market,
                        "critical",
                        "allergens",
                        f"Allergen not emphasised: {entry['display']}",
                        detail="The allergen appears in the ingredient list but is not emphasised, so it does not meet Art. 21.",
                        basis=rulepacks.citation(market, "allergen_emphasis"),
                        fix="Bold the allergen term: " + ", ".join(entry["details"] or [entry["display"]]) + ".",
                        evidence={"allergen": aid, "bold_terms": sorted(bold)},
                    )
                )
        if "sulphites" in present and not any("sulph" in b.lower() or "sulfur" in b.lower() for b in bold):
            out.append(
                _finding(
                    "sulphites_not_emphasised",
                    market,
                    "major",
                    "allergens",
                    "Sulphites above 10 mg/kg are not emphasised",
                    detail=f"The finished product carries about {nut.compute(formulation).so2_mg_per_kg:g} mg/kg sulphur dioxide, above the Annex II threshold.",
                    basis="FIC Annex II(12); 10 mg/kg threshold",
                    fix="Bold 'sulphites' (or 'sulphur dioxide') in the ingredient list.",
                )
            )

    # 'may contain' logic
    may = [str(x).lower() for x in draft.get("may_contain") or []]
    keyword_map = {
        "milk": "milk", "dairy": "milk", "egg": "egg", "fish": "fish", "shellfish": "crustacean",
        "crustacean": "crustacean", "peanut": "peanut", "soy": "soy", "soya": "soy", "wheat": "gluten_cereal",
        "gluten": "gluten_cereal", "tree nut": "tree_nut", "nuts": "tree_nut", "almond": "tree_nut",
        "hazelnut": "tree_nut", "sesame": "sesame", "celery": "celery", "mustard": "mustard",
        "sulphite": "sulphites", "sulfite": "sulphites", "lupin": "lupin", "mollusc": "mollusc",
    }
    for term in may:
        mapped = next((aid for word, aid in keyword_map.items() if word in term), None)
        for aid, entry in present.items():
            generic_nut = mapped == "tree_nut" and term.strip() in ("tree nuts", "nuts", "tree nut")
            names_specific = any(d.lower() in term for d in entry["details"])
            matches = (mapped == aid and not generic_nut) or names_specific or term in entry["display"].lower()
            if matches:
                out.append(
                    _finding(
                        "may_contain_contradiction",
                        market,
                        "minor",
                        "allergens",
                        f"'May contain {term}' contradicts the recipe",
                        detail="The allergen is an ingredient, so it must be declared as present, not as a cross-contamination risk.",
                        basis="FIC Art. 7; 21 CFR 101.4",
                        fix="Remove the allergen from 'may contain' and keep its declaration as an ingredient.",
                    )
                )
    return out


def _check_nutrition(formulation, market: str, draft: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    pack = rulepacks.load(market)
    nutrition = nut.compute(formulation)
    expected = nut.panel(formulation, nutrition, market)
    block = draft.get("nutrition") or {}
    rows = block.get("rows") or []
    if not isinstance(rows, list) or not rows:
        return out  # already reported as missing nutrition declaration

    if block.get("basis") and block.get("basis") != pack["nutrition_basis"]:
        out.append(
            _finding(
                "nutrition_basis",
                market,
                "major",
                "nutrition",
                "Nutrition basis does not match the market",
                detail=f"Draft declares {block.get('basis')!r}; {market.upper()} requires {pack['nutrition_basis']!r}.",
                basis=rulepacks.citation(market, "nutrition_rounding"),
                fix=f"Re-express the panel {str(pack['nutrition_basis']).replace('_', ' ')}.",
            )
        )

    lookup: dict[str, dict[str, Any]] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        key = row.get("key") or str(row.get("label", "")).strip().lower()
        lookup[str(key)] = row

    for exp in expected:
        key = exp["key"]
        row = lookup.get(key) or lookup.get(exp["label"].lower())
        if row is None:
            severity = "critical" if market != "us" else "major"
            out.append(
                _finding(
                    f"nutrition_missing_{key}",
                    market,
                    severity,
                    "nutrition",
                    f"Nutrition row missing: {exp['label']}",
                    detail=f"Expected {exp['value']!r} {exp['basis'].replace('_', ' ')}.",
                    basis=rulepacks.citation(market, "nutrition_rounding"),
                    fix=f"Add the {exp['label']} row.",
                )
            )
            continue
        declared_text = str(row.get("value", ""))
        declared = nut.parse_quantities(declared_text)
        if key == "energy":
            if market == "us":
                checks = [("", exp.get("display"))]
            else:
                checks = [("kcal", exp.get("display")), ("kj", exp.get("display_alt"))]
        else:
            checks = [(exp["unit"], exp.get("display"))]
        matched_any = False
        worst = 0.0
        for unit, expected_value in checks:
            if expected_value is None:
                continue
            values = declared.get(unit) or []
            if not values:
                continue
            matched_any = True
            diff = min(abs(v - expected_value) for v in values)
            worst = max(worst, diff)
        if not matched_any:
            out.append(
                _finding(
                    f"nutrition_unit_{key}",
                    market,
                    "major",
                    "nutrition",
                    f"Nutrition unit wrong or unreadable: {exp['label']}",
                    detail=f"Draft: {declared_text!r}. Expected {exp['value']!r}.",
                    basis=rulepacks.citation(market, "nutrition_rounding"),
                    fix=f"Declare {exp['value']!r}.",
                )
            )
            continue
        step = float(exp["step"]) or 1.0
        if worst > step * 1.001:
            out.append(
                _finding(
                    f"nutrition_value_{key}",
                    market,
                    "major",
                    "nutrition",
                    f"Nutrition value incorrect: {exp['label']}",
                    detail=f"Draft: {declared_text!r}. Recomputed and rounded: {exp['value']!r}.",
                    basis=rulepacks.citation(market, "nutrition_rounding"),
                    fix=f"Declare {exp['value']!r}.",
                    evidence={"declared": declared_text, "expected": exp["value"]},
                )
            )
        elif worst > 1e-9:
            out.append(
                _finding(
                    f"nutrition_precision_{key}",
                    market,
                    "minor",
                    "nutrition",
                    f"Unnecessary precision: {exp['label']}",
                    detail=f"Draft: {declared_text!r}. The {market.upper()} ladder gives {exp['value']!r}.",
                    basis=rulepacks.citation(market, "nutrition_rounding"),
                    fix=f"Declare {exp['value']!r}.",
                )
            )
        if market == "us" and exp.get("dv") is not None:
            declared_dv = row.get("dv")
            if declared_dv is not None:
                m = re.search(r"-?\d+", str(declared_dv))
                if m and int(m.group(0)) != int(exp["dv"]):
                    out.append(
                        _finding(
                            f"nutrition_dv_{key}",
                            market,
                            "minor",
                            "nutrition",
                            f"%DV does not follow the declared amount: {exp['label']}",
                            detail=f"Draft declares {declared_dv}; {exp['dv']}% follows from {exp['value']} against the Daily Value.",
                            basis=rulepacks.load("us")["daily_values_citation"],
                            fix=f"Declare {exp['dv']}%.",
                        )
                    )

    if market == "us":
        per_100g = nutrition.per_100g
        serving = float(formulation.product.serving_grams)
        for exp in expected[:4]:
            row = lookup.get(exp["key"])
            if not row:
                continue
            declared = nut.parse_quantities(str(row.get("value", "")))
            unit = exp["unit"]
            if not declared.get(unit):
                continue
            value = declared[unit][0]
            per_100g_value = {
                "energy": per_100g["energy_kcal"],
                "total_fat": per_100g["fat_g"],
                "saturated_fat": per_100g["saturates_g"],
                "sodium": per_100g["sodium_mg"],
            }.get(exp["key"])
            if per_100g_value is None:
                continue
            if abs(value - per_100g_value) < abs(value - exp["display"]) and abs(value - per_100g_value) > float(exp["step"]):
                out.append(
                    _finding(
                        "nutrition_wrong_basis",
                        market,
                        "major",
                        "nutrition",
                        f"Panel looks like per 100 g, not per serving: {exp['label']}",
                        detail=f"Draft {value:g} {unit} matches the per-100 g value ({per_100g_value:.1f}) rather than the per-serving value ({exp['display']:g}).",
                        basis=rulepacks.citation(market, "serving_size"),
                        fix=f"Recompute the panel for one serving ({serving:g} g).",
                    )
                )
                break

    energy = nutrition.energy_check()
    if abs(energy["delta_pct"]) > 15:
        out.append(
            _finding(
                "energy_data_gap",
                market,
                "advisory",
                "data",
                "Calculated energy departs from the reference values",
                detail=(
                    f"Atwater calculation gives {energy['calculated_kcal']:.0f} kcal/100 g; the ingredient table implies "
                    f"{energy['reference_kcal']:.0f} kcal/100 g ({energy['delta_pct']:+.1f}%). Check the composition data "
                    "or a laboratory result before printing."
                ),
                basis="FIC Annex XIV / 21 CFR 101.9(c)(1)",
                fix="Replace the reference composition with supplier or laboratory values.",
            )
        )
    if market in ("eu", "uk") and nutrition.polyols_g >= 0.1 and "polyols" not in lookup:
        out.append(
            _finding(
                "polyols_missing",
                market,
                "minor",
                "nutrition",
                "Polyols present but not declared",
                detail=f"The recipe contains about {nutrition.polyols_g:.1f} g polyols per 100 g.",
                basis="FIC Annex V; Regulation (EU) No 1169/2011 Art. 30",
                fix="Declare 'of which polyols' under carbohydrate.",
            )
        )
    if market in ("eu", "uk") and any(str(r.get("label", "")).strip().lower() == "sodium" for r in rows):
        out.append(
            _finding(
                "salt_not_sodium",
                market,
                "major",
                "nutrition",
                "EU/UK declare salt, not sodium",
                detail="The declaration must use 'Salt', calculated as sodium × 2.5.",
                basis="FIC Annex I",
                fix="Replace the sodium row with a salt row.",
            )
        )
    return out


def _nutrient_value(formulation, nutrition, rule: dict[str, Any], racc_g: float) -> float:
    basis = rule.get("basis")
    nutrient = rule.get("nutrient")
    if basis == "per_100g":
        return float(nutrition.per_100g.get(nutrient, 0.0))
    if basis == "per_racc":
        return float(nutrition.per_100g.get(nutrient, 0.0)) * racc_g / 100.0
    if basis == "energy_pct":
        protein_kcal = nutrition.per_100g.get("protein_g", 0.0) * 4.0
        energy = nutrition.per_100g.get("energy_kcal", 0.0) or 1.0
        return protein_kcal / energy * 100.0
    if basis == "absolute":
        return float(nutrition.added_sugars_g)
    return 0.0


def _check_claims(formulation, market: str, draft: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    pack = rulepacks.load(market)
    nutrition = nut.compute(formulation)
    racc = float((pack.get("serving") or {}).get("racc_g") or formulation.product.serving_grams)
    racc = rulepacks.racc(market, formulation.product.category)
    claims = draft.get("claims") or []
    if isinstance(claims, str):
        claims = [claims]

    for claim in claims:
        text = str(claim)
        rule = rulepacks.match_claim(market, text)
        if rule is None:
            hit = next((t for t in rulepacks.unsupported_terms(market) if t in text.lower()), None)
            out.append(
                _finding(
                    "claim_unsupported",
                    market,
                    "major",
                    "claims",
                    f"No authorised basis for the claim '{text}'",
                    detail=(
                        f"'{hit}' is not an authorised nutrition claim and would need a substantiated claim under the general fairness requirement."
                        if hit
                        else "The claim does not match any rule in this rule pack, so it cannot be substantiated from the recipe."
                    ),
                    basis="Regulation (EC) No 1924/2006 Art. 5–6; FIC Art. 7" if market != "us" else "21 CFR 101.54–101.69",
                    fix="Remove the claim or replace it with a claim whose threshold you can evidence.",
                )
            )
            continue
        if rule.get("status") == "unverified":
            evidence = formulation.evidence.get(rule["id"].split(".")[-1]) or formulation.evidence.get("gluten_free")
            if rule["id"].endswith("gluten_free") and evidence:
                ppm = float((evidence or {}).get("ppm", 999))
                if ppm <= 20:
                    continue
            out.append(
                _finding(
                    "claim_unverified",
                    market,
                    "unverified",
                    "claims",
                    f"Claim needs evidence: '{rule['text']}'",
                    detail=rule.get("requires", ""),
                    basis=rule.get("citation", ""),
                    fix="Attach the supplier certificate and laboratory result, or drop the claim from the pack.",
                    evidence={"claim": rule["id"]},
                )
            )
            continue
        value = _nutrient_value(formulation, nutrition, rule, racc)
        threshold = float(rule["threshold"])
        op = rule["op"]
        ok = {"<=": value <= threshold, "<": value < threshold, ">=": value >= threshold, ">": value > threshold, "==": abs(value - threshold) < 1e-9}[op]
        basis_text = {
            "per_100g": "per 100 g",
            "per_racc": f"per RACC ({racc:g} g)",
            "energy_pct": "of energy from protein",
            "absolute": "total added sugars",
        }.get(rule["basis"], rule["basis"])
        if not ok:
            unit = {"per_100g": "g/100 g", "per_racc": "g/RACC", "energy_pct": "% of energy", "absolute": "g/100 g"}.get(rule["basis"], "")
            out.append(
                _finding(
                    "claim_fails",
                    market,
                    "major",
                    "claims",
                    f"Claim not substantiated: '{rule['text']}'",
                    detail=f"The recipe gives {value:.2f} {unit} ({basis_text}); the condition is {op} {threshold:g}.",
                    basis=rule["citation"],
                    fix="Remove the claim, change the recipe, or use a claim whose threshold the product meets.",
                    evidence={"value": round(value, 3), "threshold": threshold, "basis": rule["basis"]},
                )
            )
        if rule["id"].endswith("no_added_sugar") and nutrition.per_100g.get("sugars_g", 0) > 0.5:
            out.append(
                _finding(
                    "natural_sugars_statement",
                    market,
                    "advisory",
                    "claims",
                    "'No added sugar' must be paired with a natural-sugars statement",
                    detail="The product contains naturally occurring sugars, so the label must also state 'contains naturally occurring sugars'.",
                    basis="Regulation (EC) No 1924/2006, Annex",
                    fix="Add 'contains naturally occurring sugars' next to the claim.",
                )
            )
    return out


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #


def verify(formulation, market: str, draft: dict[str, Any] | None = None) -> dict[str, Any]:
    if market not in rulepacks.markets():
        raise ValueError(f"Unsupported market {market!r}")
    draft = draft or labels.render_draft(formulation, market)
    findings: list[dict[str, Any]] = []
    findings += _check_required(formulation, market, draft)
    findings += _check_ingredients(formulation, market, draft)
    findings += _check_allergens(formulation, market, draft)
    findings += _check_nutrition(formulation, market, draft)
    findings += _check_claims(formulation, market, draft)

    order = {s: i for i, s in enumerate(SEVERITIES)}
    findings.sort(key=lambda f: (order.get(f["severity"], 9), CATEGORIES.index(f["category"]) if f["category"] in CATEGORIES else 9))
    counts = Counter(f["severity"] for f in findings)
    if counts["critical"]:
        verdict = "fail"
    elif counts["major"]:
        verdict = "needs_fixes"
    elif counts["unverified"]:
        verdict = "needs_evidence"
    elif counts["minor"] or counts["advisory"]:
        verdict = "pass_with_notes"
    else:
        verdict = "pass"
    score = max(
        0,
        100
        - 25 * counts["critical"]
        - 10 * counts["major"]
        - 5 * counts["unverified"]
        - 3 * counts["minor"]
        - 1 * counts["advisory"],
    )
    nutrition = nut.compute(formulation)
    return {
        "market": market,
        "rulepack": rulepacks.describe(market),
        "draft": draft,
        "findings": findings,
        "counts": {s: counts[s] for s in SEVERITIES},
        "verdict": verdict,
        "score": score,
        "nutrition": {
            "finished_g": round(nutrition.finished_g, 2),
            "per_100g": {k: round(v, 2) for k, v in nutrition.per_100g.items()},
            "energy_check": nutrition.energy_check(),
        },
    }
