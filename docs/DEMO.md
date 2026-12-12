# Demo runbook

Three ways to show ShelfReady. All of them run real code; none of them needs a network connection or an API key.

## A. The scripted demo (90 seconds, used for the video)

```bash
python -m shelfready demo --slow
```

| Act | What happens | Why it matters |
|---|---|---|
| 1 | The brand's pack copy, written by a model in a hurry | This is the artefact a real team starts from |
| 2 | Verify it: EU **FAIL**, 5 criticals, 10 majors | The verifier recomputes instead of trusting |
| 3 | The same "high fibre" claim: passes in EU, fails in US | The core insight of the product |
| 4 | Three labels from one recipe, with the reason per line | This is what "multi-market" actually means |
| 5 | Smallest recipe change: +2 g chicory fibre, whey → pea | Search that is scored by the verifier |
| 6 | Re-verify: US pass, EU/UK pass with advisories; record issued | Proof, not a promise |
| 7 | Wellknown: which OCR tool is alive, a 401 from its handshake, and why we did not call it | Discovery with evidence and an honest fallback |

## B. The review desk (for a live demo)

```bash
python -m shelfready serve
# http://127.0.0.1:8000
```

1. Land on **Cocoa Oat Bar**, EU tab. Point at the label: allergens emphasised, QUID percentages, per-100 g panel with salt.
2. Click **US**: same recipe, contains statement, per-serving panel, sodium in mg, and the "High fibre" claim flagged at 4.32 g/RACC.
3. Click **verify the pack copy (5 criticals)** in the recipe panel: the EU tab now shows the model-written draft being taken apart — no emphasis, no QUID, invented energy, "Natural" claim, UK address on an EU label.
4. Scroll to **One recipe, three labels**: the diff table, each row with its regulatory reason.
5. Click **Find recipe fix**: three candidates, each with per-market verdicts and per-100 g deltas. Click **Apply this recipe and re-verify**.
6. Click **Issue record**: the JSON with rule-pack digests and the hash chain.

## C. Terminal, for a technical judge

```bash
python -m shelfready check cocoa-oat-bar --show-label
python -m shelfready diff cocoa-oat-bar
python -m shelfready reformulate cocoa-oat-bar \
    --keep-claims "High fibre;Source of protein" --remove-allergens milk
python -m shelfready agent cocoa-oat-bar \
    --keep-claims "High fibre;Source of protein" --remove-allergens milk --memo
python -m shelfready discover "OCR a scanned supplier specification sheet"
python -m shelfready record cocoa-oat-bar --out /tmp/record.json
python -m shelfready verify-record /tmp/record.json
```

## What to say when asked "is this real?"

Open two terminals:

```bash
# 1. Change a threshold in the rule pack
$EDITOR shelfready/rulepacks/eu.json          # 6.0 -> 12.0 for high fibre
python -m shelfready check cocoa-oat-bar      # EU now fails the claim
python -m shelfready verify-record /tmp/record.json   # the old record no longer verifies

# 2. Change the recipe
python -m shelfready check cocoa-oat-bar --json /tmp/a.json
# edit samples/cocoa-oat-bar.json: honey 3 -> 0, erythritol 3
python -m shelfready check cocoa-oat-bar      # "No added sugar" becomes possible
```

The engine re-derives everything from data. There is nothing to keep in sync.

## Failure modes to mention before a judge finds them

* The composition table is reference data, not supplier data; a real deployment replaces it.
* Rule packs are a reviewed subset; they are not a legal database.
* The EU language version is an advisory, not a translation.
* The US dual-column panel for multi-serving packages is not modelled.
* Discovery records a live third-party tool but does not call it without the provider's own account — deliberately.
