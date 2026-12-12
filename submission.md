# Submission — Agent Stack 48

## Project title

**ShelfReady — the verifier your food label passes before a regulator sees it**

## Short description (≤ 300 characters)

One recipe in; lawful US, EU and UK labels out. ShelfReady drafts each market's label, verifies any draft with cited provisions, finds the smallest lawful recipe change and issues a tamper-evident record. MCP server included.

## Long description

### The problem

A 45 g oat bar that says "high fibre" is lawful in Amsterdam and unlawful in Oakland: the EU threshold is 6 g per 100 g, the US threshold is 20% of the Daily Value per RACC, which is 5.6 g per 40 g. The bar has 10.8 g/100 g and 4.32 g per 40 g.

That is one of five differences that break real launches — and the failure is expensive: in 2024 undeclared allergens and ingredients were the single biggest cause of US food recalls (101 recalls, 34% of the FDA and USDA total; U.S. PIRG Education Fund, *Food for Thought 2025*).

* the US uses a `Contains:` statement; the EU and UK require the allergen to be **emphasised inside the ingredient list**;
* the US declares 9 major allergens and, among gluten cereals, only wheat; the EU/UK declare 14, including oats, celery, mustard, lupin, molluscs and sulphites above 10 mg/kg;
* the US declares per serving with step-rounded calories and sodium; the EU/UK declare per 100 g, to 0.1 g, and **salt = sodium × 2.5**;
* an ingredient in the product name needs a **QUID** percentage in the EU/UK and nothing in the US;
* the EU label needs an EU-established operator address; the UK label needs a UK address.

Small brands meet this with a spreadsheet, a consultant and hope. A general-purpose model makes it worse: it writes a confident label, and it cannot show the arithmetic.

### What ShelfReady does

ShelfReady is an agent and an MCP server that treats a label as a **legal statement that must be recomputed**, not as copy to be generated.

1. **Drafts** the correct label for each market from the recipe: ingredient order, QUID, emphasis vs contains statement, net quantity format, nutrition panel, energy in kJ and kcal, salt from sodium, claims.
2. **Verifies** any draft — from a brand, a consultant or an LLM — by recomputing everything: nutrition against the FDA rounding ladders, allergens from the recipe, claim thresholds, QUID, ingredient order, emphasis, mandatory fields, and whether the declared net quantity matches the finished weight.
3. **Cites** the provision behind every finding (`21 CFR 101.54(b)`, `FIC Art. 21(1)`, `Reg. (EC) 1924/2006 Annex`) and the smallest fix.
4. **Translates claims** across markets: when "high fibre" fails in the US, it returns the strongest claim of the same family that holds — "good source of fiber" — with the values that justify it.
5. **Searches for the smallest recipe change** that satisfies the whole market set, scored by re-running the verifier, and shows exact per-100 g deltas.
6. **Issues a compliance record** that pins the recipe digest, each rule pack's SHA-256 and a hash-chained tool log. Change a rule and the record invalidates.

### Proof in one command

```bash
python -m shelfready check cocoa-oat-bar --draft cocoa-oat-bar-eu-from-llm
```

A realistic model-written EU label comes back **FAIL, 5 critical, 10 major**: milk is not named as the allergen source, oats and soy are not emphasised, QUID is missing, the energy figure is invented, "Natural" is not an authorised claim, and the UK address sits on an EU label. Every finding carries its provision and its fix.

Then:

```bash
python -m shelfready reformulate cocoa-oat-bar \
  --keep-claims "High fibre;Source of protein" --remove-allergens milk
```

→ *add 2 g chicory root fibre; 7 g whey protein isolate → 7 g pea protein isolate*: US **pass**, EU **pass with advisories**, UK **pass with advisories**, verified again after the change.

### Technology

* **Python 3.10+, zero runtime dependencies.** No framework, no SDK, no build step.
* **Rule packs as data**: `rulepacks/{us,eu,uk}.json` hold thresholds, Daily Values, NRVs, required fields and citations, versioned and digest-pinned.
* **Deterministic core**: mass balance with process loss, Atwater energy with FIC Annex XIV factors, two carbohydrate definitions, FDA rounding ladders, EU precision, allergen derivation, sulphite threshold, QUID, claim evaluation.
* **MCP server**: stdio JSON-RPC, protocol `2025-06-18`, 11 tools, 5 resources, 2 prompts — the verifier is usable from Claude, Cursor, Codex, VS Code or any orchestrator.
* **Agent**: deterministic planner (compute → verify → claim plan → reformulate → re-verify → record). A model is optional, used only for spec-sheet intake and the memo, and cannot change a verdict.
* **Web review desk**: server-rendered, no client framework, JSON API at `/api/*`.
* **Wellknown integration**: runtime capability discovery over the live index (`POST /api/v1/resolve`, `GET /api/v1/search` fallback). The agent records what the index observed about a candidate (liveness, last successful handshake, callability) and decides visibly whether to use it or fall back to the bundled deterministic path.
* **Tests**: 48 unit tests covering rounding ladders, allergen scopes, claim thresholds, label round-trips, the solver, the record chain, the MCP handshake and the web page.

### Originality

* The unit of work is **one recipe across jurisdictions**; the artefact is the diff, with a reason on every line.
* The agent's job is **refusal and repair**: drop a claim it cannot substantiate, replace it with the strongest lawful variant, search for the smallest recipe change, re-verify, record.
* **The model drafts, the verifier proves**: no code path lets a model's output become a number on a label without recomputation.

### What is not claimed

Rule packs are a reviewed subset of three regimes, not a legal database. Composition is reference data; a commercial deployment replaces it with supplier specifications and laboratory results. The EU language version is reported as an advisory, not translated. The US dual-column panel for multi-serving packages is not modelled. This is a compliance aid, not legal advice.

### Links

* Repository: https://github.com/min1336/shelfready
* Live demo: https://shelfready-xi.vercel.app (`python -m shelfready serve` locally; health check `/api/health`)
* Demo video: https://shelfready-xi.vercel.app/demo/shelfready-demo.mp4 (39 s, 1280×720, generated from real command output)
* Slides: `presentation/slides.pdf`
* Judge's 5-minute guide: `docs/JUDGE-GUIDE.md`

## Track

**Track 01 — Specialized AI Agents.** The MCP server also qualifies under Track 02; the submission is made to Track 01 because the agent is the product and the tools exist to serve it.

## Technology tags

`Python`, `MCP`, `Wellknown`, `AI Agents`, `Regulatory Compliance`, `Food Tech`, `Deterministic Verification`, `Open Source`

## Category tags

`Healthcare & Life Sciences` (food safety), `Business Productivity`, `Developer Tools`

## Team

Solo build: 김민혁 (@kimminhyeog44).

## Built during the hackathon

Everything in the repository: the engine, the rule packs, the samples, the tests, the MCP server, the agent, the web desk, the slides and the demo. The only pre-existing inputs are public regulations and public food-composition reference values, both cited in `docs/RULES.md`.
