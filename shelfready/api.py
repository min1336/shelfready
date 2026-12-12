"""The one façade every surface uses: CLI, MCP server, web app and agent.

Keeping the surfaces thin and the logic here is what lets the web UI, the MCP
tools and the CLI produce byte-identical verdicts for the same recipe.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import claims as claimlib
from . import evidence, labels, rulepacks, solver
from . import nutrition as nut
from .models import Formulation
from .taxonomy import allergens_present, market_allergen_names
from .verify import verify

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "samples"


def list_samples() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for path in sorted(SAMPLES_DIR.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            product = data.get("product", {})
            out.append(
                {
                    "slug": path.stem,
                    "name": product.get("name", path.stem),
                    "category": product.get("category", ""),
                    "claims": product.get("claims", []),
                    "ingredients": len(data.get("ingredients", [])),
                }
            )
        except (json.JSONDecodeError, OSError):
            continue
    return out


def load_sample(slug: str) -> Formulation:
    path = SAMPLES_DIR / f"{slug}.json"
    if not path.exists():
        raise FileNotFoundError(f"No sample named {slug!r}. Available: {', '.join(s['slug'] for s in list_samples())}")
    return Formulation.from_dict(json.loads(path.read_text(encoding="utf-8")))


def load_draft(path_or_data: str | dict[str, Any]) -> dict[str, Any]:
    if isinstance(path_or_data, dict):
        return path_or_data
    path = Path(path_or_data)
    if not path.exists():
        candidate = SAMPLES_DIR / "drafts" / f"{path_or_data}.json"
        if candidate.exists():
            path = candidate
        else:
            raise FileNotFoundError(f"Draft not found: {path_or_data}")
    return json.loads(path.read_text(encoding="utf-8"))


def check(
    formulation: Formulation,
    markets: list[str] | None = None,
    drafts: dict[str, dict[str, Any]] | None = None,
    *,
    claims: list[str] | None = None,
) -> dict[str, Any]:
    markets = markets or list(rulepacks.markets())
    drafts = drafts or {}
    base_claims = formulation.product.claims if claims is None else claims
    results: dict[str, Any] = {}
    for market in markets:
        draft = drafts.get(market)
        if draft is None:
            draft = labels.render_draft(formulation, market, claims=base_claims)
        results[market] = verify(formulation, market, draft)

    nutrition = nut.compute(formulation)
    return {
        "product": {
            "name": formulation.product.name,
            "brand": formulation.product.brand,
            "category": formulation.product.category,
        },
        "formulation": formulation.as_dict(),
        "finished_g": round(nutrition.finished_g, 2),
        "markets": results,
        "claims": claimlib.translate(formulation, base_claims, markets),
        "allergens": {m: sorted(allergens_present(formulation, m)) for m in markets},
        "summary": {
            "verdicts": {m: results[m]["verdict"] for m in markets},
            "scores": {m: results[m]["score"] for m in markets},
            "findings": {m: results[m]["counts"] for m in markets},
        },
    }


def diff(formulation: Formulation, markets: list[str] | None = None) -> dict[str, Any]:
    markets = markets or list(rulepacks.markets())
    drafts = {m: labels.render_draft(formulation, m) for m in markets}
    reports = {m: verify(formulation, m, drafts[m]) for m in markets}

    def first_row(market: str, key: str) -> str:
        for row in drafts[market]["nutrition"]["rows"]:
            if row.get("key") == key:
                return str(row["value"])
        return "—"

    def claim_state(market: str, claim: str) -> str:
        verdict = claimlib.evaluate(formulation, market, claim)
        if verdict["status"] == "fail":
            best = claimlib.best_variant(formulation, market, claim)
            return f"fails → '{best['text']}' ({best['value']:g} {best['unit']})" if best else "fails"
        if verdict["status"] == "needs_evidence":
            return "needs evidence"
        if verdict["status"] == "unsupported":
            return "not authorised"
        return f"passes ({verdict['value']:g} {verdict['unit']})"

    rows: list[dict[str, str]] = []

    def add(feature: str, values: dict[str, str], why: str) -> None:
        rows.append({"feature": feature, **{m: values.get(m, "—") for m in markets}, "why": why})

    add(
        "Nutrition basis",
        {m: drafts[m]["nutrition"]["basis"].replace("_", " ") for m in markets},
        "The US panel is per serving (RACC); the EU and UK declare per 100 g (FIC Annex V).",
    )
    add(
        "Energy",
        {m: first_row(m, "energy") for m in markets},
        "Same recipe, different basis and precision rules: 1 kcal rounding in the EU, nearest-10 above 50 kcal in the US.",
    )
    add(
        "Fat / saturates",
        {m: first_row(m, "total_fat" if m == "us" else "fat") for m in markets},
        "Per serving in the US, per 100 g in the EU/UK; the underlying value is the same.",
    )
    add(
        "Salt vs sodium",
        {m: first_row(m, "sodium" if m == "us" else "salt") for m in markets},
        "EU/UK must declare salt (sodium × 2.5); the US declares sodium in mg.",
    )
    add(
        "Carbohydrate",
        {
            m: first_row(m, "total_carbohydrate" if m == "us" else "carbohydrate")
            + (" (includes fibre)" if m == "us" else " (available)")
            for m in markets
        },
        "US total carbohydrate includes fibre; EU/UK carbohydrate is available carbohydrate. Both are correct for the same bar.",
    )
    add(
        "Allergen mechanism",
        {m: "'Contains: ...' statement" if m == "us" else "emphasis inside the ingredient list" for m in markets},
        "FALCPA uses a contains statement; FIC Art. 21 requires the allergen itself to be emphasised.",
    )
    add(
        "Allergens declared",
        {m: ", ".join(market_allergen_names(formulation, m)) or "none" for m in markets},
        "Nine US major allergens against fourteen EU/UK Annex II allergens: oats and celery are declarable in the EU/UK and not in the US.",
    )
    add(
        "Ingredient list",
        {m: drafts[m]["ingredients"][:90] + ("…" if len(drafts[m]["ingredients"]) > 90 else "") for m in markets},
        "The EU/UK list emphasises allergens and carries QUID; the US list is plain and relies on the contains statement.",
    )
    add(
        "QUID",
        {
            m: ", ".join(f"{k} {v:.0f}%" for k, v in drafts[m].get("quid", {}).items()) or "not required"
            for m in markets
        },
        "FIC Art. 22 requires the percentage of an ingredient named in the product name; the US has no equivalent.",
    )
    for claim in formulation.product.claims:
        add(f"Claim: {claim}", {m: claim_state(m, claim) for m in markets}, "The same words carry different thresholds in each market.")
    add(
        "Verdict",
        {m: f"{reports[m]['verdict']} ({reports[m]['score']}/100)" for m in markets},
        "Each market is judged by its own rule pack; a label can pass in one market and fail in another.",
    )
    return {"markets": markets, "rows": rows, "reports": reports}


def reformulate(formulation: Formulation, goals: dict[str, Any] | None = None) -> dict[str, Any]:
    return solver.reformulate(formulation, goals)


def record(formulation: Formulation, report: dict[str, Any], tool_trace: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return evidence.build_record(report, formulation, tool_trace)


def verify_record(record: dict[str, Any]) -> dict[str, Any]:
    return evidence.verify_record(record)


def discover(need: str, *, limit: int = 3, timeout: float = 8.0, probe: bool = False) -> dict[str, Any]:
    from .broker import discover as _discover

    return _discover(need, limit=limit, timeout=timeout, probe_endpoint=probe)
