"""Tool registry shared by the MCP server, the agent and the web app.

Each tool takes plain JSON (so it can cross a process boundary unchanged) and
returns plain JSON. The same handler powers `tools/call` over MCP, the agent's
tool loop and the browser's API, which is why all three give identical answers.
"""

from __future__ import annotations

from typing import Any, Callable

from . import api, claims as claimlib, rulepacks
from .models import Formulation
from .taxonomy import UnknownIngredient

MARKET_SCHEMA = {
    "type": "array",
    "items": {"type": "string", "enum": ["us", "eu", "uk"]},
    "description": "Markets to check. Defaults to all three.",
}

FORMULATION_SCHEMA = {
    "type": "object",
    "description": "A formulation: {product:{name,brand,category,serving_grams,claims,...}, ingredients:[{id|name,grams}], process:{moisture_loss_pct}}.",
    "properties": {
        "product": {"type": "object"},
        "ingredients": {"type": "array", "items": {"type": "object"}},
        "process": {"type": "object"},
    },
    "required": ["product", "ingredients"],
}


def _formulation(args: dict[str, Any]) -> Formulation:
    data = args.get("formulation")
    if data is None and args.get("sample"):
        return api.load_sample(str(args["sample"]))
    if not isinstance(data, dict):
        raise ValueError("Provide 'formulation' (object) or 'sample' (name).")
    return Formulation.from_dict(data)


def tool_samples(args: dict[str, Any]) -> dict[str, Any]:
    return {"samples": api.list_samples()}


def tool_verify(args: dict[str, Any]) -> dict[str, Any]:
    formulation = _formulation(args)
    markets = args.get("markets") or list(rulepacks.markets())
    drafts = args.get("drafts") or None
    claim_override = args.get("claims")
    if drafts is None and args.get("draft"):
        drafts = {markets[0]: api.load_draft(args["draft"])}
    report = api.check(formulation, markets, drafts, claims=claim_override)
    return {
        "product": report["product"],
        "finished_g": report["finished_g"],
        "summary": report["summary"],
        "markets": {
            m: {
                "verdict": r["verdict"],
                "score": r["score"],
                "counts": r["counts"],
                "findings": r["findings"],
                "nutrition": r["nutrition"],
            }
            for m, r in report["markets"].items()
        },
        "claims": report["claims"],
    }


def tool_draft(args: dict[str, Any]) -> dict[str, Any]:
    from . import labels

    formulation = _formulation(args)
    market = str(args.get("market") or "eu")
    return {"market": market, "draft": labels.render_draft(formulation, market, claims=args.get("claims"))}


def tool_nutrition(args: dict[str, Any]) -> dict[str, Any]:
    from . import nutrition as nut

    formulation = _formulation(args)
    nutrition = nut.compute(formulation)
    return {
        "finished_g": round(nutrition.finished_g, 2),
        "per_100g": {k: round(v, 3) for k, v in nutrition.per_100g.items()},
        "added_sugars_g_per_100g": round(nutrition.added_sugars_g, 2),
        "so2_mg_per_kg": nutrition.so2_mg_per_kg,
        "energy_check": nutrition.energy_check(),
        "panels": {m: nut.panel(formulation, nutrition, m) for m in rulepacks.markets()},
    }


def tool_claims(args: dict[str, Any]) -> dict[str, Any]:
    formulation = _formulation(args)
    markets = args.get("markets") or list(rulepacks.markets())
    texts = args.get("claims") or formulation.product.claims
    return {"claims": claimlib.translate(formulation, list(texts), markets)}


def tool_reformulate(args: dict[str, Any]) -> dict[str, Any]:
    formulation = _formulation(args)
    goals = args.get("goals") or {}
    return api.reformulate(formulation, goals)


def tool_diff(args: dict[str, Any]) -> dict[str, Any]:
    formulation = _formulation(args)
    markets = args.get("markets") or list(rulepacks.markets())
    result = api.diff(formulation, markets)
    return {"markets": result["markets"], "rows": result["rows"]}


def tool_rulepack(args: dict[str, Any]) -> dict[str, Any]:
    market = str(args.get("market") or "eu")
    return {"rulepack": rulepacks.describe(market), "full": rulepacks.load(market)}


def tool_record(args: dict[str, Any]) -> dict[str, Any]:
    formulation = _formulation(args)
    markets = args.get("markets") or list(rulepacks.markets())
    report = api.check(formulation, markets, claims=args.get("claims"))
    record = api.record(formulation, report, args.get("tool_trace"))
    return {"record": record, "verification": api.verify_record(record)}


def tool_verify_record(args: dict[str, Any]) -> dict[str, Any]:
    record = args.get("record")
    if not isinstance(record, dict):
        raise ValueError("Provide 'record' as an object.")
    return api.verify_record(record)


def tool_discover(args: dict[str, Any]) -> dict[str, Any]:
    need = str(args.get("need") or "")
    if not need:
        raise ValueError("Provide 'need'.")
    return api.discover(need, limit=int(args.get("limit") or 3), probe=bool(args.get("probe")))


REGISTRY: dict[str, dict[str, Any]] = {
    "list_samples": {
        "description": "List the example formulations shipped with ShelfReady.",
        "inputSchema": {"type": "object", "properties": {}},
        "handler": tool_samples,
    },
    "verify_labels": {
        "description": (
            "Verify a label draft against the recipe for one or more markets. Recomputes nutrition, "
            "re-derives allergens and re-evaluates claims; returns findings with provision citations, "
            "a verdict and a score per market. Omit 'draft' to verify a freshly rendered label."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "formulation": FORMULATION_SCHEMA,
                "sample": {"type": "string"},
                "markets": MARKET_SCHEMA,
                "drafts": {"type": "object", "description": "Optional per-market draft overrides."},
                "draft": {"type": "string", "description": "Path or sample draft name, applied to the first market."},
                "claims": {"type": "array", "items": {"type": "string"}},
            },
        },
        "handler": tool_verify,
    },
    "draft_label": {
        "description": "Render a market-correct label draft from a recipe (ingredient list, allergens, nutrition panel, QUID).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "formulation": FORMULATION_SCHEMA,
                "sample": {"type": "string"},
                "market": {"type": "string", "enum": ["us", "eu", "uk"]},
                "claims": {"type": "array", "items": {"type": "string"}},
            },
        },
        "handler": tool_draft,
    },
    "compute_nutrition": {
        "description": "Mass balance and nutrition per 100 g, per serving, with market panels and an energy cross-check.",
        "inputSchema": {
            "type": "object",
            "properties": {"formulation": FORMULATION_SCHEMA, "sample": {"type": "string"}},
        },
        "handler": tool_nutrition,
    },
    "translate_claims": {
        "description": "For each claim, say whether it holds in each market, by how much, and the strongest claim of the same family that does hold.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "formulation": FORMULATION_SCHEMA,
                "sample": {"type": "string"},
                "markets": MARKET_SCHEMA,
                "claims": {"type": "array", "items": {"type": "string"}},
            },
        },
        "handler": tool_claims,
    },
    "reformulate": {
        "description": (
            "Search the smallest recipe change that satisfies goals (markets, claims to keep, allergens to remove). "
            "Every candidate is re-verified; returns up to three with deltas."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "formulation": FORMULATION_SCHEMA,
                "sample": {"type": "string"},
                "goals": {
                    "type": "object",
                    "properties": {
                        "markets": MARKET_SCHEMA,
                        "keep_claims": {"type": "array", "items": {"type": "string"}},
                        "remove_allergens": {"type": "array", "items": {"type": "string"}},
                        "max_steps": {"type": "integer"},
                    },
                },
            },
        },
        "handler": tool_reformulate,
    },
    "diff_labels": {
        "description": "Show how the same recipe becomes different labels in each market, line by line, with the regulatory reason.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "formulation": FORMULATION_SCHEMA,
                "sample": {"type": "string"},
                "markets": MARKET_SCHEMA,
            },
        },
        "handler": tool_diff,
    },
    "describe_rulepack": {
        "description": "Return a rule pack: thresholds, reference values, required fields and citations, with its digest.",
        "inputSchema": {
            "type": "object",
            "properties": {"market": {"type": "string", "enum": ["us", "eu", "uk"]}},
            "required": ["market"],
        },
        "handler": tool_rulepack,
    },
    "export_record": {
        "description": "Build a tamper-evident compliance record (rule-pack digests, recipe digest, hash-chained tool calls) and verify it.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "formulation": FORMULATION_SCHEMA,
                "sample": {"type": "string"},
                "markets": MARKET_SCHEMA,
                "claims": {"type": "array", "items": {"type": "string"}},
            },
        },
        "handler": tool_record,
    },
    "check_record": {
        "description": "Re-verify a compliance record: hashes, chain links and rule-pack digests.",
        "inputSchema": {
            "type": "object",
            "properties": {"record": {"type": "object"}},
            "required": ["record"],
        },
        "handler": tool_verify_record,
    },
    "discover_capability": {
        "description": (
            "Ask the Wellknown live index for MCP tools that could supply a capability ShelfReady does not have "
            "(OCR, food composition data, PDF export). Returns candidates with observed liveness and a decision."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "need": {"type": "string"},
                "limit": {"type": "integer"},
                "probe": {"type": "boolean", "description": "Perform an MCP handshake against the recommended endpoint (initialize only, no tool execution)."},
            },
            "required": ["need"],
        },
        "handler": tool_discover,
    },
}


def list_tools() -> list[dict[str, Any]]:
    return [
        {"name": name, "description": spec["description"], "inputSchema": spec["inputSchema"]}
        for name, spec in REGISTRY.items()
    ]


def call_tool(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    if name not in REGISTRY:
        raise KeyError(f"Unknown tool {name!r}. Available: {', '.join(REGISTRY)}")
    handler: Callable[[dict[str, Any]], dict[str, Any]] = REGISTRY[name]["handler"]
    try:
        return handler(arguments or {})
    except (UnknownIngredient, ValueError, FileNotFoundError) as exc:
        return {"error": str(exc), "tool": name}
    except Exception as exc:  # noqa: BLE001 - a surface must not take the host down
        return {"error": f"{type(exc).__name__}: {exc}", "tool": name}
