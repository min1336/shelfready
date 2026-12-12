"""Data model for a formulation and its product context.

A formulation is the only input ShelfReady needs: what is in the product, in what
quantity, and the pack facts that do not depend on the market. Markets, claims and
label drafts are layered on top of it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable

from .taxonomy import ingredient, resolve_ingredient_id


class FormulationError(ValueError):
    """Raised when a formulation cannot be read or is internally inconsistent."""


@dataclass
class LineItem:
    ingredient_id: str
    grams: float

    def as_dict(self) -> dict[str, Any]:
        return {"id": self.ingredient_id, "grams": round(self.grams, 4)}


@dataclass
class Product:
    name: str
    brand: str
    category: str = "snack_bar"
    serving_grams: float = 45.0
    serving_description: str = "1 serving"
    servings_per_package: float = 1.0
    package_grams: float | None = None
    claims: list[str] = field(default_factory=list)
    may_contain: list[str] = field(default_factory=list)
    business_name: str = "Fernhill Foods Ltd"
    business_address: str = "Unit 4, 12 Mill Lane, Manchester M4 6AZ, United Kingdom"
    addresses: dict[str, str] = field(default_factory=dict)
    storage: str = "Store in a cool, dry place, away from direct sunlight."
    best_before: str = "See base of pack"
    origin: str = "Made in the United Kingdom"
    country_of_origin_supplied: bool = True

    def __post_init__(self) -> None:
        if self.package_grams is None:
            self.package_grams = round(self.serving_grams * self.servings_per_package, 2)

    def address_for(self, market: str) -> str:
        """The operator address to print in a market. A UK operator needs an EU
        address (or an importer) for the EU, and vice versa."""
        return self.addresses.get(market) or self.business_address


@dataclass
class Formulation:
    product: Product
    items: list[LineItem]
    moisture_loss_pct: float = 0.0
    # Optional supplier documentation, used only to substantiate claims that
    # cannot be computed from a recipe (gluten-free certificates, reference products).
    evidence: dict[str, Any] = field(default_factory=dict)

    # ---------- construction ----------

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Formulation":
        if not isinstance(data, dict):
            raise FormulationError("A formulation must be a JSON object.")
        product_data = data.get("product") or {}
        if not isinstance(product_data, dict):
            raise FormulationError("'product' must be a JSON object.")
        name = str(product_data.get("name") or "").strip()
        brand = str(product_data.get("brand") or "").strip()
        if not name:
            raise FormulationError("product.name is required: a label needs a name of the food.")
        if not brand:
            raise FormulationError("product.brand is required.")

        allowed = {f for f in Product.__dataclass_fields__}  # type: ignore[attr-defined]
        product = Product(
            name=name,
            brand=brand,
            **{k: v for k, v in product_data.items() if k in allowed and k not in ("name", "brand")},
        )

        raw_items = data.get("ingredients")
        if not isinstance(raw_items, list) or not raw_items:
            raise FormulationError("ingredients must be a non-empty list of {name|id, grams}.")
        items: list[LineItem] = []
        for row in raw_items:
            if not isinstance(row, dict):
                raise FormulationError("Each ingredient must be an object with 'name' or 'id' and 'grams'.")
            grams = row.get("grams")
            try:
                grams = float(grams)
            except (TypeError, ValueError):
                raise FormulationError(f"Ingredient {row!r} has no numeric 'grams'.")
            if grams < 0:
                raise FormulationError("Ingredient grams cannot be negative.")
            if grams == 0:
                continue
            ident = row.get("id")
            if ident:
                ingredient(str(ident))  # raises with a helpful message when unknown
                ingredient_id = str(ident)
            else:
                ingredient_id = resolve_ingredient_id(str(row.get("name", "")))
            items.append(LineItem(ingredient_id=ingredient_id, grams=grams))
        if not items:
            raise FormulationError("A formulation needs at least one ingredient with a positive weight.")

        process = data.get("process") or {}
        moisture = float(process.get("moisture_loss_pct", data.get("moisture_loss_pct", 0.0)) or 0.0)
        if not 0.0 <= moisture < 90.0:
            raise FormulationError("moisture_loss_pct must be between 0 and 90.")

        evidence = data.get("evidence") if isinstance(data.get("evidence"), dict) else {}
        return cls(product=product, items=items, moisture_loss_pct=moisture, evidence=dict(evidence))

    @classmethod
    def from_grams(cls, lines: Iterable[str], product: Product, moisture_loss_pct: float = 0.0) -> "Formulation":
        """Parse ``"rolled oats 24"`` / ``"rolled oats: 24 g"`` lines."""
        items: list[LineItem] = []
        for line in lines:
            text = line.strip()
            if not text or text.startswith("#"):
                continue
            if ":" in text:
                name, _, rest = text.partition(":")
            else:
                parts = text.rsplit(None, 1)
                if len(parts) != 2:
                    raise FormulationError(f"Cannot read ingredient line: {line!r}")
                name, rest = parts
            number = "".join(ch for ch in rest if ch.isdigit() or ch in ".,")
            number = number.replace(",", ".")
            if not number:
                raise FormulationError(f"No weight found in ingredient line: {line!r}")
            items.append(LineItem(resolve_ingredient_id(name.strip()), float(number)))
        return cls(product=product, items=items, moisture_loss_pct=moisture_loss_pct)

    # ---------- facts ----------

    @property
    def total_raw_g(self) -> float:
        return sum(i.grams for i in self.items)

    @property
    def finished_g(self) -> float:
        return self.total_raw_g * (1.0 - self.moisture_loss_pct / 100.0)

    def sorted_items(self) -> list[LineItem]:
        """Descending by weight, stable for equal weights (order as entered)."""
        return sorted(self.items, key=lambda i: -i.grams)

    def with_items(self, items: list[LineItem]) -> "Formulation":
        import copy

        return Formulation(
            product=copy.deepcopy(self.product),
            items=items,
            moisture_loss_pct=self.moisture_loss_pct,
            evidence=copy.deepcopy(self.evidence),
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "product": {
                "name": self.product.name,
                "brand": self.product.brand,
                "category": self.product.category,
                "serving_grams": self.product.serving_grams,
                "serving_description": self.product.serving_description,
                "servings_per_package": self.product.servings_per_package,
                "package_grams": self.product.package_grams,
                "claims": list(self.product.claims),
                "may_contain": list(self.product.may_contain),
                "business_name": self.product.business_name,
                "business_address": self.product.business_address,
                "addresses": dict(self.product.addresses),
                "storage": self.product.storage,
                "best_before": self.product.best_before,
                "origin": self.product.origin,
            },
            "ingredients": [i.as_dict() for i in self.items],
            "process": {"moisture_loss_pct": self.moisture_loss_pct},
            "evidence": self.evidence,
        }

    def ingredient_names(self, market: str = "eu") -> list[tuple[str, float]]:
        return [(ingredient(i.ingredient_id)["label"].get(market, i.ingredient_id), i.grams) for i in self.sorted_items()]
