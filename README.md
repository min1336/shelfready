# ShelfReady

**One recipe in. Three lawful food labels out. With the receipts.**

ShelfReady is a specialised AI agent and an MCP server for a job that costs small food brands real money: getting one product's label right in the **US (FDA)**, **EU (FIC 1169/2011)** and **UK** at the same time. It drafts each market's label from the recipe, verifies any label draft against that market's rule pack, cites the provision behind every finding, finds the smallest recipe change that makes the pack lawful everywhere, and issues a tamper-evident compliance record.

It runs offline, with no API key and no model, and every number in a verdict can be recomputed by hand.

> **Live demo: <https://shelfready-xi.vercel.app>** · Run it: `python -m shelfready serve` · Demo video: <https://shelfready-xi.vercel.app/demo/shelfready-demo.mp4> · Slides: `presentation/slides.pdf`
> Judge's guide: `docs/JUDGE-GUIDE.md` · Page snapshots (the real server-rendered HTML, open in a browser): `docs/ui-eu.html`, `docs/ui-us.html`, `docs/ui-pack-copy.html`

```
$ python -m shelfready check cocoa-oat-bar

Cocoa Oat Bar  ·  Fernhill Foods  ·  45 g finished

US   NEEDS_FIXES  85/100   0 critical · 1 major · 1 unverified · 0 minor
     major  Claim not substantiated: 'High fiber'
            The recipe gives 4.32 g/RACC (per RACC (40 g)); the condition is >= 5.6.
            basis: 21 CFR 101.54(b): 'high' means 20% or more of the Daily Value per RACC.
     unverified  Claim needs evidence: 'Gluten free'
            A gluten-free claim requires < 20 ppm gluten, established by a supplier certificate
            and a laboratory result for each lot (21 CFR 101.91).

EU   NEEDS_EVIDENCE  94/100   0 critical · 0 major · 1 unverified
UK   NEEDS_EVIDENCE  94/100   0 critical · 0 major · 1 unverified
```

The same recipe, the same claim, two different legal answers. That sentence is the product.

---

## The problem, precisely
A 45 g oat bar carrying "high fibre" is lawful in Amsterdam and unlawful in Oakland, because the EU threshold is **6 g per 100 g** and the US threshold is **20% of the Daily Value per RACC (5.6 g per 40 g)**. The bar has 10.8 g/100 g and 4.32 g per 40 g. Nothing about the food changed; the law did.

This is not a rounding-error problem. In 2024, undeclared allergens and ingredients were the single biggest cause of US food recalls — 101 recalls, 34% of the FDA and USDA total (U.S. PIRG Education Fund, *Food for Thought 2025*). A label that is right in one market and wrong in another is exactly the failure that produces those recalls.

Three more differences that break real launches:

| | US | EU | UK |
|---|---|---|---|
| Allergen mechanism | `Contains: Milk, Almond, Soy.` | the allergen inside the list must be **emphasised** (Art. 21) | same as EU |
| Allergen scope | 9 major allergens, and only *wheat* among the gluten cereals | 14 Annex II allergens, including **oats**, celery, mustard, lupin, molluscs, sulphites > 10 mg/kg | same as EU |
| Nutrition basis | per serving (RACC), nearest-10 kcal above 50, sodium to nearest 5 mg below 140 | per 100 g, 0.1 g and **salt = sodium × 2.5** | same as EU |
| Ingredient named in the product name | no percentage needed | **QUID** percentage required (Art. 22) | QUID required |
| Operator address | name and place of business | an **EU-established** operator or importer | a **UK** address |

A label tool that knows one market cannot answer this. A general-purpose model cannot either: it will confidently round protein to 27 g when the ladder gives 27.2 g, and it cannot prove the arithmetic.

![The same recipe as three lawful labels: US contains statement, EU/UK emphasised allergens and QUID](presentation/three-labels.png)

## What ShelfReady does

1. **Mass balance from the recipe.** Ingredients and process loss produce the finished weight; nutrients are computed per 100 g of the *finished* product, with US total carbohydrate and EU available carbohydrate kept apart.
2. **Market-correct drafting.** Ingredient order, QUID, allergen emphasis vs contains statement, net quantity format, nutrition panel, energy in kJ and kcal, salt from sodium, claims.
3. **Verification, not generation.** Feed it a label draft written by anyone — a brand, a consultant, an LLM — and it recomputes everything: nutrition against FDA rounding ladders, allergens from the recipe, claims against the thresholds, QUID, order, emphasis, mandatory fields, even whether the declared net quantity matches the finished weight.
4. **Every finding carries its provision and a fix.** `basis:` is a regulation reference; `fix:` is the smallest correction.
5. **Claim translation.** When a claim fails, it returns the strongest claim of the same family that *does* hold in that market ("high fibre" → "good source of fiber" in the US), with the values that justify it.
6. **Reformulation search.** Beam search over a curated substitution table, scored by re-running the verifier. It proposes at most three candidates with exact per-100 g deltas; it never asserts a result it has not re-verified.
7. **Evidence.** A compliance record pins the recipe digest, each rule pack's digest and a hash-chained tool log. Change a rule or a recipe and the record invalidates rather than silently changing the verdict.
8. **Surfaces.** The same engine is a CLI, a server-rendered web review desk, an MCP server (11 tools, 5 resources, 2 prompts) and an agent.

## Try it in five minutes

```bash
git clone https://github.com/min1336/shelfready && cd shelfready
python -m unittest discover -s tests -v      # 48 tests, no dependencies
python -m shelfready samples
python -m shelfready check cocoa-oat-bar --show-label
python -m shelfready check cocoa-oat-bar --draft cocoa-oat-bar-eu-from-llm   # verify a bad LLM draft
python -m shelfready diff cocoa-oat-bar                                      # one recipe, three labels
python -m shelfready reformulate cocoa-oat-bar --keep-claims "High fibre;Source of protein" --remove-allergens milk
python -m shelfready agent cocoa-oat-bar --keep-claims "High fibre;Source of protein" --remove-allergens milk --memo
python -m shelfready serve                    # http://127.0.0.1:8000
python -m shelfready mcp                      # MCP server on stdio
```

Python 3.10+. No third-party packages. No network call is made unless you ask Wellknown for a capability.

### What a bad draft looks like when the verifier is done with it

`samples/drafts/cocoa-oat-bar-eu-from-llm.json` is a realistic model-written EU label: right ingredients, no allergen emphasis, a contains box, no QUID, an invented energy figure, "Natural" as a claim, and the UK address on an EU label.

```
EU   FAIL  0/100   5 critical · 10 major · 1 unverified · 1 minor
     critical  Allergen missing from the ingredient list: milk
     critical  Allergen not emphasised: cereals containing gluten (oats)
     critical  Missing or incomplete: QUID for ingredients in the name
     major     Nutrition value incorrect: Energy  ('1,990 kJ / 476 kcal' → '2,000 kJ / 478 kcal')
     major     No authorised basis for the claim 'Natural'
     unverified Claim needs evidence: 'Gluten free'
```

## Architecture

```
recipe JSON ──► mass balance ──► market panels (US / EU / UK)
                    │                    │
                    │              label draft ──► VERIFIER ──► findings + citations + fixes
                    │                    ▲                        │
                    │                    │                   compliance record (hash chain)
                    │              reformulation ◄── goals ──────┘
                    │                    │
              rule packs (JSON)     claim rules / thresholds
                    │
        MCP server ── tools ── agent (deterministic planner) ── web desk
                    │
              Wellknown index (optional: discover a capability the verifier lacks)
```

* `shelfready/rulepacks/*.json` — thresholds, Daily Values, required fields, citations, claim conditions. Data, versioned, digest-pinned.
* `shelfready/nutrition.py` — mass balance, Atwater energy, FDA rounding ladders, EU precision, panel construction.
* `shelfready/taxonomy.py` — ingredient lexicon, allergen derivation (US 9 vs EU/UK 14), sulphite threshold, emphasis terms.
* `shelfready/labels.py` — market draft renderer.
* `shelfready/verify.py` — the verifier (structure, ingredients, allergens, nutrition, claims).
* `shelfready/claims.py` — claim evaluation, strongest lawful variant, per-market translation.
* `shelfready/solver.py` — reformulation beam search, scored by the verifier.
* `shelfready/evidence.py` — record building and verification.
* `shelfready/tools.py` — one tool registry for MCP, the agent and the web API.
* `shelfready/{mcp_server,web,agent,cli}.py` — surfaces.

## MCP

```json
{"mcpServers": {"shelfready": {"command": "python", "args": ["-m", "shelfready", "mcp"]}}}
```

Tools: `list_samples`, `verify_labels`, `draft_label`, `compute_nutrition`, `translate_claims`, `reformulate`, `diff_labels`, `describe_rulepack`, `export_record`, `check_record`, `discover_capability`.
Resources: `shelfready://rulepack/{us,eu,uk}`, `shelfready://ingredients`, `shelfready://allergens`.
Prompts: `compliance_review`, `market_launch`.

Protocol `2025-06-18`, stdio, dependency-free. Any host (Claude, Cursor, Codex, VS Code, your own orchestrator) can call the verifier; the tool output is data, and the server says so in its instructions.

## Wellknown: discovery with evidence, not vibes

A compliance desk does not only check labels: supplier specifications arrive as scans, composition as spreadsheets, output as PDFs. ShelfReady does not bundle an OCR model. When a task needs a capability it lacks, it asks the [Wellknown](https://wellknown.network) live index which MCP servers can do the job and records what the index *observed*:

```
$ python -m shelfready discover "OCR a scanned supplier specification sheet" --probe
  Image & Scanned PDF to Text (OCR)  [image-scanned-pdf-to-text-ocr]  status=live
    OCR text from images, screenshots and scanned PDFs in 41 languages, with line positions.
    last ok: 2026-12-10T22:28:02.029Z  callable=unknown
probe: {"ok": false, "status": 401, "error": "Missing or invalid access token. Pass an Apify API token…"}
decision: needs_auth — The endpoint answered the MCP handshake with 401: it is real and reachable,
but needs the provider's own API token, so this run records it and keeps the built-in path.
```

That is the whole point of the index: an agent that can tell a live tool from a dead one, that probes the endpoint it is about to trust, that keeps the evidence, and that degrades honestly when it cannot call it. If a candidate exposes an open endpoint, the same probe completes the `initialize` handshake and the decision becomes `third_party_ready`, with the server's protocol and capability list recorded. It is a real, tested HTTP integration (`POST /api/v1/resolve`, `GET /api/v1/search` fallback, `initialize` over streamable HTTP), not a logo.

Registering ShelfReady itself in the index is one command once the demo is deployed (`python scripts/wellknown_submit.py --url https://shelfready-xi.vercel.app`); the agent card is in `wellknown/agent-card.json`.

## Deterministic core, optional model

The verifier is not a prompt. The same recipe and rule packs produce the same verdict on any machine, offline, with 48 tests to prove it. A model is optional and confined to two edges:

* reading a messy supplier specification sheet into a formulation (`parse_supplier_sheet`), with a strict line parser as the fallback;
* writing the compliance memo (`write_memo`), with a template as the fallback.

A model cannot change a number, a threshold or a verdict. That separation is the point: **the model drafts, the verifier proves.**

The model paths are optional and are not exercised by the test suite (they need a provider key); the deterministic planner, the MCP server, the web desk and the verifier are. `python -m shelfready agent` without a key is the tested path and the one in the demo.

## Scope and honesty

* Rule packs cover **US, EU and UK** for **prepacked food labels**; they are a subset of each regime, not the whole of it. Micronutrient claims, health claims, organic, nutrition labelling exemptions and country-specific language variants are out of scope in v1.
* Composition values are **reference approximations** (USDA/McCance style) so the demo can be audited by hand. Commercial use needs supplier specifications and, for a gluten-free claim, a laboratory result per lot.
* This is a compliance aid, **not legal advice**. The rule packs are data: a compliance team reviews and versions them, and every record pins the version it used.
* Demo data is fictional (Fernhill Foods). No personal data is used anywhere.

## Review notes

The adversarial review of this submission — the bugs it found, the fixes, and the weaknesses that remain — is in `docs/RED-TEAM.md`. It is worth reading before believing any claim here.

## Repository

```
shelfready/            the engine (no dependencies)
samples/               three formulations + a deliberately flawed LLM draft
tests/                 48 unit tests
docs/                  architecture, rule inventory, demo notes, judge guide
presentation/          slides (PDF), cover image
demo/                  demo video and shot-by-shot script
scripts/               make_visuals, make_video, publish, wellknown_submit
wellknown/             agent card for the index
submission.md          form-ready submission text
```

MIT licensed.

* Public repository: <https://github.com/min1336/shelfready>
* Live demo: <https://shelfready-xi.vercel.app> (health check `<https://shelfready-xi.vercel.app/api/health>`)

---

*Built for [Agent Stack 48](https://lablab.build/ai-hackathons/agent-stack-48-ai-agents-hackathon) (Lablab), 11–13 December 2026, Track 01 — Specialised AI Agents.*
