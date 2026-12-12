# Architecture

## Shape

ShelfReady is a deterministic engine with four thin surfaces. Everything that decides a verdict lives in the engine; every surface calls the same functions, so the CLI, the web desk, the MCP tools and the agent cannot disagree.

```
                    ┌──────────────────────────────┐
  formulation JSON ─▶│ nutrition.compute            │  mass balance, energy, per-100 g
                    └──────────────┬───────────────┘
                                   │
                    ┌──────────────▼───────────────┐
                    │ labels.render_draft(market)  │  order, QUID, emphasis, panels
                    └──────────────┬───────────────┘
                                   │ draft (JSON, could come from anywhere)
                    ┌──────────────▼───────────────┐        rulepacks/{us,eu,uk}.json
                    │ verify.verify(formulation,   │◀────── data/ingredients.json
                    │        market, draft)        │        data/allergens.json
                    └──────────────┬───────────────┘
                                   │ findings + citations + verdict + score
              ┌────────────────────┼─────────────────────┐
              ▼                    ▼                     ▼
         claims.translate     solver.reformulate    evidence.build_record
```

## Why each decision is where it is

**Mass balance before anything else.** A baked bar weighs less than its ingredients. Every nutrient is divided by the finished weight, so a 16.67% process loss changes every number on the label. Getting this wrong is the most common arithmetic error in home-made label tools, and it is not visible in a single nutrient value.

**Carbohydrate has two definitions.** US "Total Carbohydrate" includes fibre; EU/UK "Carbohydrate" is available carbohydrate. The engine stores `carbohydrate_total_g`, `fibre_g` and `polyols_g` separately and derives the two declarations from them. The web diff shows both numbers side by side, with the reason.

**Energy is calculated, not copied.** Energy is computed with the FIC Annex XIV factors (protein 4, fat 9, available carbohydrate 4, fibre 2, polyols 2.4 — erythritol 0) so that the declared macros and the declared energy cannot drift apart. The ingredient table's own energy values are kept as a cross-check; a departure above 15% raises a data-gap advisory instead of being silently printed.

**Rounding is code, thresholds are data.** The FDA ladders (calories < 5 → 0, 5–50 → nearest 5, > 50 → nearest 10; fat < 0.5 → 0, < 5 → nearest 0.5; sodium < 5 → 0, 5–140 → nearest 5, > 140 → nearest 10) are arithmetic, so they live in `nutrition.py` with the citation attached. Thresholds, Daily Values, NRVs, required fields and claim conditions are JSON, because a compliance team must be able to review and version them without reading Python.

**Allergens are derived, never listed twice.** An ingredient carries canonical allergen ids (`milk`, `tree_nut:almond`, `gluten_cereal:oats`, `sulphites`). The market decides what that means:

* US: 9 major allergens; among gluten cereals only *wheat*; tree nuts and fish must be named by species; a `Contains:` statement is the mechanism.
* EU/UK: 14 Annex II allergens; oats, celery, mustard, lupin and molluscs included; the allergen must be emphasised inside the ingredient list; sulphites only above 10 mg/kg of SO₂ in the finished product (computed from the recipe, not assumed).

**Verification compares a draft with a recomputation.** `verify.verify` never trusts the draft's numbers. It parses the draft's strings, recomputes the values, applies the market's rounding ladder, and reports three levels: correct, imprecise but acceptable, or wrong. That is why it can catch a model's plausible-looking label: `protein 27 g` against a ladder that gives `27.2 g`, or energy computed from kJ mistaken for kcal.

**Claims are legal statements with thresholds.** `claims.evaluate` returns pass/fail/needs_evidence/unsupported with the value, the unit and the threshold. `best_variant` returns the strongest claim of the same family that holds, which is how "high fibre" becomes "good source of fiber" in the US and stays "high fibre" in the EU.

**Reformulation is verified, not asserted.** The solver enumerates substitutions and additions, applies them, and scores each candidate by running the full verifier for every target market. The score is dominated by markets that come back clean, then by claims kept and allergens removed, then by how little the recipe moved. It returns three candidates and their exact deltas. It also keeps the declared net weight honest when an addition changes the finished mass.

**Records are hash chains.** The record contains the recipe digest, each rule pack's SHA-256, and a chain of tool calls where each entry hashes the previous one. `verify_record` recomputes the chain and re-hashes the rule packs on disk, so a later edit to a threshold makes the old record fail loudly.

## Surfaces

| Surface | Entry point | Notes |
|---|---|---|
| CLI | `python -m shelfready <command>` | `check`, `label`, `diff`, `reformulate`, `record`, `verify-record`, `discover`, `agent`, `serve`, `mcp`, `demo` |
| Web | `python -m shelfready serve` | Server-rendered review desk; JSON API at `/api/*`; no client framework |
| MCP | `python -m shelfready mcp` | stdio JSON-RPC, protocol `2025-06-18`, 11 tools, 5 resources, 2 prompts |
| Agent | `python -m shelfready agent` | Deterministic planner: compute → verify → claim plan → reformulate → re-verify → record |

All surfaces share `shelfready/tools.py`. `tools.call_tool(name, args)` is the only way a surface reaches the engine, which is what keeps the MCP tool output and the web page identical.

## Model boundary

`shelfready/llm.py` speaks to OpenAI-compatible endpoints, Anthropic, Google and Ollama with `urllib` only. It is used for two things:

1. `agent.parse_supplier_sheet` — turn a messy specification sheet into a formulation. Falls back to a strict `name <amount> g` line parser.
2. `agent.write_memo` — write the compliance memo. Falls back to a deterministic template.

Neither path can alter a finding. There is no code path in which a model's output becomes a number on a label without passing through `verify.verify`.

## Extension points

* **New market**: add `rulepacks/<market>.json` (thresholds, DVs, required fields, claims, citations), extend `MARKETS` and the allergen mapping table. All three markets are parameterised the same way; there is no per-market branch outside taxonomy and panel layout.
* **New ingredient**: add a row to `data/ingredients.json` with composition, label names, synonyms and allergens. Unknown ingredients fail closed with a message telling the operator what to add, rather than being silently skipped.
* **Supplier data**: replace reference composition with specification values; the engine treats them identically and the energy cross-check will show the difference.
* **Deeper claims**: the claim rule schema supports `per_100g`, `per_racc`, `energy_pct` and `absolute` bases; adding a new basis is one function.

## Deliberate limits

* One product category model (prepacked food). No menu labelling, no supplements, no infant formula.
* No PDF/spec-sheet OCR in-engine; that is what the Wellknown discovery path is for.
* No persistence beyond the in-memory web store; records are files by design.
* Rule packs are a reviewed subset, not a legal database. See `docs/RULES.md` for exactly what is covered.
