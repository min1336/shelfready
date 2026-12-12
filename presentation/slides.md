# Slides — ShelfReady

The PDF in this folder (`slides.pdf`) is generated from the engine's own output by
`scripts/make_visuals.py`. This file is the text of the deck for editing.

## 1. Title

**ShelfReady** — one recipe in, three lawful food labels out, with the receipts.
Agent Stack 48 · Track 01 Specialized AI Agents · Lablab · December 2026.

## 2. The problem

The same bar, two legal answers.

A 45 g oat bar with 10.8 g fibre per 100 g says "high fibre". In the EU that is lawful (threshold 6 g/100 g). In the US it is not: the threshold is 20% of the Daily Value per RACC — 5.6 g per 40 g — and the bar has 4.32 g.

## 3. Why labels differ

Five lines, three jurisdictions, one recipe.

| | US | EU | UK |
|---|---|---|---|
| Allergens | Contains: statement, 9 | emphasis in list, 14 | as EU |
| Oats / celery / sulphites | not declarable | required | required |
| Nutrition basis | per serving, RACC | per 100 g | per 100 g |
| Salt | sodium in mg | salt = Na × 2.5 | salt = Na × 2.5 |
| QUID | not required | required | required |
| Operator address | place of business | EU-established | UK address |

## 4. The artefact

Three labels, one recipe. The image on this slide is the engine's own draft for each market: the US carries a `Contains:` statement and a per-serving panel; the EU/UK emphasise the allergens inside the list and carry QUID; the headings and precision differ because the rules do. `presentation/three-labels.png` is generated from `scripts/make_visuals.py`, which calls the same renderer the app uses.

## 5. What it does

Draft. Verify. Cite. Repair. Record.

1. Draft — market-correct label from the recipe: order, QUID, emphasis, panels, salt, claims.
2. Verify — recompute everything against the rule pack; never trust the draft's numbers.
3. Cite — every finding carries its provision and the smallest fix.
4. Repair — translate claims; search the smallest recipe change that satisfies all markets.
5. Record — pin recipe and rule-pack digests in a hash-chained record.

## 6. Proof

A model-written label, taken apart.

```
EU   FAIL  0/100   5 critical · 10 major · 1 unverified
  critical  Allergen missing from the ingredient list: milk
  critical  Allergen not emphasised: cereals containing gluten (oats)
  critical  Missing QUID for ingredients in the name
  major     Nutrition value incorrect: Energy ('1,990 kJ / 476 kcal' → '2,000 kJ / 478 kcal')
  major     No authorised basis for the claim 'Natural'
  unverified Claim needs evidence: 'Gluten free'
```

## 7. How it knows

Rule packs are data. The arithmetic is code.

* `rulepacks/us.json` — thresholds, Daily Values, required fields, citations
* `rulepacks/eu.json` — FIC articles, NRVs, QUID, salt = Na × 2.5
* `rulepacks/uk.json` — retained FIC, UK address, Natasha's Law
* Every pack versioned and SHA-256 pinned in the record

FDA rounding ladders, EU precision, two carbohydrate definitions, allergen derivation from the recipe, sulphites above 10 mg/kg, claim thresholds. Recomputable by hand.

## 8. Repair

The smallest change, verified again.

```
1. add 2 g Chicory root fibre; 7 g Whey protein isolate → 7 g Pea protein isolate
   US pass   EU pass   UK pass
   per 100 g: protein −2.5  fibre +4.2  energy −9 kcal  salt +0.20
```

Every candidate is scored by re-running the full verifier for all three markets. The solver proposes; the verifier decides. Net weight is kept honest when an addition changes the finished mass.

## 9. Record

A record that fails when the rules change. Rule-pack digests, recipe digest and a hash-chained tool log; edit a threshold and `verify-record` refuses the old record.

## 10. Surfaces

One engine, four ways in: CLI, server-rendered web desk, MCP server (11 tools, 5 resources, 2 prompts), Wellknown discovery for capabilities the verifier lacks.

## 11. Business

Who pays: SME food brands selling into two or three markets; co-packers; label consultancies; retailer supplier onboarding.
Wedge: verify an existing label in seconds, cite the provision, keep the record.
Moat: reviewed, versioned rule packs and the record trail, not the prompt.

## 12. Close

The model drafts. The verifier proves.

```
python -m unittest discover -s tests      # 48 tests, no dependencies
python -m shelfready check cocoa-oat-bar --draft cocoa-oat-bar-eu-from-llm
python -m shelfready agent cocoa-oat-bar --keep-claims "High fibre;Source of protein"
python -m shelfready mcp                  # any MCP host
```
