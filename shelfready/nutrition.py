"""Nutrition arithmetic: mass balance, energy, market rounding and label strings.

Three things are easy to get wrong and are handled explicitly:

* **Finished weight.** A baked bar weighs less than its ingredients. Nutrient
  values per 100 g are always divided by the *finished* weight, never the raw
  weight.
* **Carbohydrate conventions.** US "Total Carbohydrate" includes fibre; EU/UK
  "Carbohydrate" is available carbohydrate. The same recipe therefore produces two
  different, both correct, numbers.
* **Rounding ladders.** FDA uses step ladders (calories to the nearest 10 above
  50, sodium to the nearest 5 up to 140 mg) while the EU declares to 0.1 g and
  salt to 0.01 g. The ladders below are applied before any string is compared, so
  a label that is arithmetically close but rounds the wrong way is still caught.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from . import rulepacks
from .taxonomy import ingredient

KCAL_PER_G = {"protein_g": 4.0, "fat_g": 9.0, "available_carb_g": 4.0, "fibre_g": 2.0}
POLYOL_KCAL = {"erythritol": 0.0}
DEFAULT_POLYOL_KCAL = 2.4


def _round_half_up(value: float, step: float) -> float:
    if step <= 0:
        return value
    d = Decimal(str(value / step)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return float(d * Decimal(str(step)))


@dataclass
class Nutrition:
    per_100g: dict[str, float]
    finished_g: float
    raw_g: float
    added_sugars_g: float
    so2_mg_per_kg: float
    energy_kcal_calculated: float
    energy_kcal_from_table: float
    available_carb_g: float
    polyols_g: float

    def per_serving(self, grams: float, key: str) -> float:
        return self.per_100g.get(key, 0.0) * grams / 100.0

    def energy_check(self) -> dict[str, float]:
        delta = self.energy_kcal_calculated - self.energy_kcal_from_table
        pct = (delta / self.energy_kcal_from_table * 100.0) if self.energy_kcal_from_table else 0.0
        return {
            "calculated_kcal": round(self.energy_kcal_calculated, 1),
            "reference_kcal": round(self.energy_kcal_from_table, 1),
            "delta_kcal": round(delta, 1),
            "delta_pct": round(pct, 1),
        }


def compute(formulation) -> Nutrition:
    totals = {
        "fat_g": 0.0,
        "saturates_g": 0.0,
        "carbohydrate_total_g": 0.0,
        "sugars_g": 0.0,
        "polyols_g": 0.0,
        "fibre_g": 0.0,
        "protein_g": 0.0,
        "sodium_mg": 0.0,
        "calcium_mg": 0.0,
        "iron_mg": 0.0,
        "potassium_mg": 0.0,
        "vitamin_d_ug": 0.0,
        "energy_table_kcal": 0.0,
        "added_sugars_g": 0.0,
        "polyol_energy_kcal": 0.0,
        "so2_mg": 0.0,
    }
    for item in formulation.items:
        row = ingredient(item.ingredient_id)
        nut = row.get("nutrients", {})
        factor = item.grams / 100.0
        for key in (
            "fat_g",
            "saturates_g",
            "carbohydrate_g",
            "sugars_g",
            "polyols_g",
            "fibre_g",
            "protein_g",
            "sodium_mg",
            "calcium_mg",
            "iron_mg",
            "potassium_mg",
            "vitamin_d_ug",
            "energy_kcal",
        ):
            value = float(nut.get(key, 0) or 0) * factor
            if key == "energy_kcal":
                totals["energy_table_kcal"] += value
            elif key == "carbohydrate_g":
                totals["carbohydrate_total_g"] += value
            else:
                totals[key] += value
        if row.get("added_sugar"):
            totals["added_sugars_g"] += float(nut.get("sugars_g", 0) or 0) * factor
        polyols = float(nut.get("polyols_g", 0) or 0) * factor
        if polyols:
            kcal_per_g = POLYOL_KCAL.get(item.ingredient_id, DEFAULT_POLYOL_KCAL)
            totals["polyol_energy_kcal"] += polyols * kcal_per_g
        totals["so2_mg"] += item.grams * float(nut.get("so2_mg_per_kg", 0) or 0) / 1000.0

    finished = formulation.finished_g
    if finished <= 0:
        raise ValueError("Finished weight must be positive; check moisture_loss_pct.")
    scale = 100.0 / finished

    polyols = totals["polyols_g"] * scale
    fibre = totals["fibre_g"] * scale
    carb_total = totals["carbohydrate_total_g"] * scale
    available_carb = max(0.0, carb_total - fibre - polyols)

    energy = (
        KCAL_PER_G["protein_g"] * totals["protein_g"] * scale
        + KCAL_PER_G["fat_g"] * totals["fat_g"] * scale
        + KCAL_PER_G["available_carb_g"] * available_carb
        + KCAL_PER_G["fibre_g"] * fibre
        + totals["polyol_energy_kcal"] * scale
    )

    per_100g = {
        "energy_kcal": energy,
        "fat_g": totals["fat_g"] * scale,
        "saturates_g": totals["saturates_g"] * scale,
        "carbohydrate_total_g": carb_total,
        "available_carb_g": available_carb,
        "sugars_g": totals["sugars_g"] * scale,
        "polyols_g": polyols,
        "fibre_g": fibre,
        "protein_g": totals["protein_g"] * scale,
        "salt_g": totals["sodium_mg"] * scale * 2.5 / 1000.0,
        "sodium_mg": totals["sodium_mg"] * scale,
        "calcium_mg": totals["calcium_mg"] * scale,
        "iron_mg": totals["iron_mg"] * scale,
        "potassium_mg": totals["potassium_mg"] * scale,
        "vitamin_d_ug": totals["vitamin_d_ug"] * scale,
    }
    return Nutrition(
        per_100g={k: round(v, 6) for k, v in per_100g.items()},
        finished_g=finished,
        raw_g=formulation.total_raw_g,
        added_sugars_g=totals["added_sugars_g"] * scale,
        so2_mg_per_kg=round(totals["so2_mg"] * 1000.0 / finished, 1),
        energy_kcal_calculated=energy,
        energy_kcal_from_table=totals["energy_table_kcal"] * scale,
        available_carb_g=available_carb,
        polyols_g=polyols,
    )


# --------------------------------------------------------------------------- #
# US rounding (21 CFR 101.9(c))
# --------------------------------------------------------------------------- #


def _us_calories(value: float) -> tuple[float, int, float]:
    if value < 5:
        return 0.0, 0, 5.0
    if value <= 50:
        return _round_half_up(value, 5), 0, 5.0
    return _round_half_up(value, 10), 0, 10.0


def _us_fat(value: float) -> tuple[float, int, float]:
    if value < 0.5:
        return 0.0, 0, 0.5
    if value < 5:
        return _round_half_up(value, 0.5), 1, 0.5
    return _round_half_up(value, 1), 1, 1.0


def _us_mineral_mg(value: float) -> tuple[float, int, float]:
    if value < 5:
        return 0.0, 0, 5.0
    if value <= 140:
        return _round_half_up(value, 5), 0, 5.0
    return _round_half_up(value, 10), 0, 10.0


def _us_gram(value: float) -> tuple[float, int, float]:
    if value < 0.5:
        return 0.0, 0, 1.0
    return _round_half_up(value, 1), 1, 1.0


def _fixed(decimals: int, step: float):
    def fn(value: float) -> tuple[float, int, float]:
        return _round_half_up(value, step), decimals, step

    return fn


US_ROUNDERS = {
    "energy": _us_calories,
    "total_fat": _us_fat,
    "saturated_fat": _us_fat,
    "sodium": _us_mineral_mg,
    "total_carbohydrate": _us_gram,
    "dietary_fiber": _us_gram,
    "total_sugars": _us_gram,
    "added_sugars": _us_gram,
    "protein": _us_gram,
    "vitamin_d": _fixed(1, 0.1),
    "calcium": _fixed(0, 1),
    "iron": _fixed(1, 0.1),
    "potassium": _fixed(0, 1),
}

US_LABELS = {
    "energy": ("Calories", ""),
    "total_fat": ("Total Fat", "g"),
    "saturated_fat": ("Saturated Fat", "g"),
    "sodium": ("Sodium", "mg"),
    "total_carbohydrate": ("Total Carbohydrate", "g"),
    "dietary_fiber": ("Dietary Fiber", "g"),
    "total_sugars": ("Total Sugars", "g"),
    "added_sugars": ("Added Sugars", "g"),
    "protein": ("Protein", "g"),
    "vitamin_d": ("Vitamin D", "mcg"),
    "calcium": ("Calcium", "mg"),
    "iron": ("Iron", "mg"),
    "potassium": ("Potassium", "mg"),
}


def _fmt(value: float, decimals: int, unit: str) -> str:
    if decimals <= 0:
        text = f"{value:,.0f}"
    else:
        text = f"{value:,.{decimals}f}".rstrip("0").rstrip(".")
    return f"{text} {unit}".strip()


def us_panel(formulation, nutrition: Nutrition) -> list[dict[str, Any]]:
    """Nutrition Facts rows, per serving, already rounded to the FDA ladder."""
    pack = rulepacks.load("us")
    serving = float(formulation.product.serving_grams)
    dvs = pack["daily_values"]
    rows: list[dict[str, Any]] = []
    for key in pack["nutrition_rows"]:
        label, unit = US_LABELS[key]
        if key == "energy":
            raw = nutrition.energy_kcal_calculated * serving / 100.0
        elif key == "added_sugars":
            raw = nutrition.added_sugars_g * serving / 100.0
        else:
            raw = nutrition.per_serving(serving, _us_source_key(key))
        display, decimals, step = US_ROUNDERS[key](raw)
        dv = None
        if key in dvs and dvs[key]:
            dv = int(_round_half_up(display / dvs[key] * 100.0, 1))
        rows.append(
            {
                "key": key,
                "label": label,
                "value": _fmt(display, decimals, unit).strip(),
                "display": display,
                "decimals": decimals,
                "step": step,
                "unit": unit,
                "dv": dv,
                "basis": "per_serving",
            }
        )
    return rows


def _us_source_key(key: str) -> str:
    return {
        "energy": "energy_kcal",
        "total_fat": "fat_g",
        "saturated_fat": "saturates_g",
        "sodium": "sodium_mg",
        "total_carbohydrate": "carbohydrate_total_g",
        "dietary_fiber": "fibre_g",
        "total_sugars": "sugars_g",
        "added_sugars": "added_sugars_g",
        "protein": "protein_g",
        "vitamin_d": "vitamin_d_ug",
        "calcium": "calcium_mg",
        "iron": "iron_mg",
        "potassium": "potassium_mg",
    }[key]


# --------------------------------------------------------------------------- #
# EU / UK declaration (FIC Annex V and EU rounding guidance)
# --------------------------------------------------------------------------- #

EU_LABELS = {
    "energy": ("Energy", ""),
    "fat": ("Fat", "g"),
    "saturates": ("of which saturates", "g"),
    "carbohydrate": ("Carbohydrate", "g"),
    "sugars": ("of which sugars", "g"),
    "polyols": ("of which polyols", "g"),
    "fibre": ("Fibre", "g"),
    "protein": ("Protein", "g"),
    "salt": ("Salt", "g"),
}

EU_SOURCE = {
    "energy": "energy_kcal",
    "fat": "fat_g",
    "saturates": "saturates_g",
    "carbohydrate": "available_carb_g",
    "sugars": "sugars_g",
    "polyols": "polyols_g",
    "fibre": "fibre_g",
    "protein": "protein_g",
    "salt": "salt_g",
}

EU_INDENT = {"saturates", "sugars", "polyols"}


def _eu_round(key: str, value: float) -> tuple[float, int, float]:
    if key == "energy":
        return _round_half_up(value, 1), 0, 1.0
    if key == "salt":
        return _round_half_up(value, 0.01), 2, 0.01
    return _round_half_up(value, 0.1), 1, 0.1


def eu_panel(formulation, nutrition: Nutrition, market: str = "eu") -> list[dict[str, Any]]:
    pack = rulepacks.load(market)
    rows: list[dict[str, Any]] = []
    for key in pack["nutrition_rows"]:
        label, unit = EU_LABELS[key]
        value = nutrition.per_100g.get(EU_SOURCE[key], 0.0)
        if key == "polyols" and value < 0.1:
            continue
        if key == "energy":
            kcal, _, step = _eu_round("energy", value)
            kj = _round_half_up(kcal * 4.184, 1)
            text = f"{kj:,.0f} kJ / {kcal:,.0f} kcal"
            rows.append(
                {
                    "key": key,
                    "label": label,
                    "value": text,
                    "display": kcal,
                    "display_alt": kj,
                    "unit": "kcal",
                    "alt_unit": "kj",
                    "decimals": 0,
                    "step": step,
                    "basis": "per_100g",
                    "indent": False,
                }
            )
            continue
        display, decimals, step = _eu_round(key, value)
        rows.append(
            {
                "key": key,
                "label": label,
                "value": _fmt(display, decimals, unit),
                "display": display,
                "decimals": decimals,
                "step": step,
                "unit": unit,
                "basis": "per_100g",
                "indent": key in EU_INDENT,
            }
        )
    return rows


def panel(formulation, nutrition: Nutrition, market: str) -> list[dict[str, Any]]:
    if market == "us":
        return us_panel(formulation, nutrition)
    return eu_panel(formulation, nutrition, market)


def parse_quantities(text: str) -> dict[str, list[float]]:
    """Pull (unit -> [numbers]) out of a label string.

    Handles "1,653 kJ / 395 kcal", "8.4 g", "0,30 g" (comma decimal), "340 mg".
    """
    import re

    cleaned = str(text).replace("\u00a0", " ")
    out: dict[str, list[float]] = {}
    pattern = re.compile(r"(-?\d[\d\s.,]*)\s*(kcal|kj|mg|mcg|µg|ug|g|%)?", re.IGNORECASE)
    for match in pattern.finditer(cleaned):
        raw, unit = match.group(1).strip(), (match.group(2) or "").lower()
        raw = raw.replace(" ", "")
        if raw.count(",") == 1 and raw.count(".") == 0:
            head, _, tail = raw.partition(",")
            raw = f"{head}.{tail}" if len(tail) <= 2 else raw.replace(",", "")
        else:
            raw = raw.replace(",", "")
        try:
            value = float(raw)
        except ValueError:
            continue
        unit = {"µg": "mcg", "ug": "mcg"}.get(unit, unit)
        out.setdefault(unit, []).append(value)
    return out
