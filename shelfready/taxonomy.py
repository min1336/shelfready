"""Ingredient lexicon and allergen derivation.

Two rules drive most of the market differences and both are implemented here:

* the US declares nine major food allergens (and only *wheat* among the gluten
  cereals), while the EU and UK declare fourteen, including oats, rye, barley,
  celery, mustard, lupin and molluscs;
* sulphites only need declaring above 10 mg/kg of sulphur dioxide in the finished
  product, so that allergen is derived from the recipe rather than assumed.
"""

from __future__ import annotations

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parent / "data"

US_MAJOR = {"milk", "egg", "fish", "crustacean", "tree_nut", "peanut", "wheat", "soy", "sesame"}


class UnknownIngredient(ValueError):
    pass


@lru_cache(maxsize=1)
def _ingredient_table() -> dict[str, dict[str, Any]]:
    raw = json.loads((DATA_DIR / "ingredients.json").read_text(encoding="utf-8"))
    return {row["id"]: row for row in raw["ingredients"]}


@lru_cache(maxsize=1)
def _synonym_index() -> dict[str, str]:
    index: dict[str, str] = {}
    for ident, row in _ingredient_table().items():
        index[_norm(row["label"]["eu"])] = ident
        index[_norm(ident.replace("_", " "))] = ident
        for syn in row.get("synonyms", []):
            index[_norm(syn)] = ident
    return index


@lru_cache(maxsize=1)
def _allergen_table() -> dict[str, dict[str, Any]]:
    raw = json.loads((DATA_DIR / "allergens.json").read_text(encoding="utf-8"))
    return {row["id"]: row for row in raw["allergens"]}


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text)).lower().strip()
    text = re.sub(r"[^a-z0-9 %]+", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text


def ingredients() -> dict[str, dict[str, Any]]:
    return _ingredient_table()


def ingredient(ident: str) -> dict[str, Any]:
    table = _ingredient_table()
    if ident in table:
        return table[ident]
    raise UnknownIngredient(
        f"Unknown ingredient {ident!r}. ShelfReady ships {len(table)} ingredients; "
        "add the ingredient and its reference composition to data/ingredients.json first."
    )


def allergy_table() -> dict[str, dict[str, Any]]:
    return _allergen_table()


def resolve_ingredient_id(name: str) -> str:
    """Resolve a supplier or recipe name to a known ingredient id.

    Exact hit first, then a conservative containment match so that "wholegrain
    oats" or "unsalted butter" resolve, and never a fuzzy guess between two
    different allergens.
    """
    key = _norm(name)
    if not key:
        raise UnknownIngredient("Empty ingredient name.")
    index = _synonym_index()
    if key in index:
        return index[key]
    # singular / plural
    for candidate in (key.rstrip("s"), key + "s"):
        if candidate in index:
            return index[candidate]
    hits = [ident for phrase, ident in index.items() if phrase and (phrase in key or key in phrase)]
    if len({h for h in hits}) == 1:
        return hits[0]
    if hits:
        raise UnknownIngredient(
            f"Ambiguous ingredient name {name!r}: matches {sorted(set(hits))}. Use the ingredient id."
        )
    raise UnknownIngredient(
        f"Unknown ingredient {name!r}. Add it to data/ingredients.json with a reference composition "
        "or import values from a supplier specification sheet."
    )


def label_name(ident: str, market: str) -> str:
    row = ingredient(ident)
    return row["label"].get(market) or row["label"].get("eu") or ident


def allergen_display(allergen_id: str, detail: str | None, market: str) -> str | None:
    """The name a label must use for an allergen, or None when the market does not
    consider it declarable (e.g. oats for the US)."""
    table = _allergen_table()
    if allergen_id not in table:
        return allergen_id
    if market == "us":
        if allergen_id == "gluten_cereal":
            return "Wheat" if (detail or "").lower() == "wheat" else None
        if allergen_id == "tree_nut":
            return (detail or "tree nuts").capitalize()
        if allergen_id == "fish":
            return f"Fish ({detail})" if detail else "Fish"
        if allergen_id == "crustacean":
            return f"Crustacean shellfish ({detail})" if detail else "Crustacean shellfish"
        return table[allergen_id]["display"]["us"]
    # EU / UK
    if allergen_id == "gluten_cereal":
        return f"cereals containing gluten ({detail})" if detail else "cereals containing gluten"
    if allergen_id == "tree_nut":
        return f"nuts ({detail})" if detail else "nuts"
    if allergen_id == "fish":
        return f"fish ({detail})" if detail else "fish"
    if allergen_id == "crustacean":
        return f"crustaceans ({detail})" if detail else "crustaceans"
    return table[allergen_id]["display"]["eu"]


def _so2_mg_per_kg(formulation) -> float:
    total = 0.0
    for item in formulation.items:
        so2 = float(ingredient(item.ingredient_id).get("nutrients", {}).get("so2_mg_per_kg", 0) or 0)
        total += item.grams * so2 / 1000.0  # mg of SO2
    finished = formulation.finished_g or 1.0
    return total * 1000.0 / finished  # mg/kg


def sulphite_level(formulation) -> float:
    return round(_so2_mg_per_kg(formulation), 1)


def allergens_present(formulation, market: str) -> dict[str, dict[str, Any]]:
    """Allergens that must be declared in ``market``.

    Returns ``{allergen_id: {"details": {...}, "from": {ingredient_id, ...}}}``.
    """
    if market not in ("us", "eu", "uk"):
        raise ValueError(f"Unsupported market {market!r}")
    so2 = _so2_mg_per_kg(formulation)
    found: dict[str, dict[str, Any]] = {}
    for item in formulation.items:
        row = ingredient(item.ingredient_id)
        for allergen in row.get("allergens", []):
            aid = allergen["id"]
            detail = allergen.get("detail")
            if aid == "sulphites" and so2 <= 10.0:
                continue
            if market == "us":
                if aid == "gluten_cereal" and (detail or "").lower() != "wheat":
                    continue
                if aid not in US_MAJOR and aid != "gluten_cereal":
                    continue
            display = allergen_display(aid, detail, market)
            if display is None:
                continue
            entry = found.setdefault(aid, {"details": set(), "from": set(), "display": display})
            if detail:
                entry["details"].add(detail)
            entry["from"].add(item.ingredient_id)
    for entry in found.values():
        entry["details"] = sorted(entry["details"])
    return found


def emphasis_targets(formulation, market: str) -> list[tuple[str, str]]:
    """(ingredient_id, term to emphasise) pairs for EU/UK label rendering.

    The term is the specific allergen word where it appears in the ingredient name
    ("rolled **oats**") and is appended in brackets otherwise
    ("whey protein isolate (**milk**)").
    """
    if market == "us":
        return []
    pairs: list[tuple[str, str]] = []
    present = allergens_present(formulation, market)
    for item in formulation.items:
        row = ingredient(item.ingredient_id)
        for allergen in row.get("allergens", []):
            aid = allergen["id"]
            if aid not in present:
                continue
            detail = allergen.get("detail")
            if not detail:
                continue
            name = label_name(item.ingredient_id, market)
            if detail.lower() in name.lower():
                pairs.append((item.ingredient_id, detail))
            else:
                pairs.append((item.ingredient_id, f"({detail})"))
    return pairs


def market_allergen_names(formulation, market: str) -> list[str]:
    present = allergens_present(formulation, market)
    names = [entry["display"] for entry in present.values()]
    return sorted(dict.fromkeys(names), key=str.lower)
