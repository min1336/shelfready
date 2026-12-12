# Judge's guide — verify everything in five minutes

Every claim in the submission can be checked offline, without an API key, on a stock Python 3.10+ interpreter.

```bash
cd shelfready
python -m unittest discover -s tests -v        # 48 tests, ~0.6 s, no dependencies
python -m shelfready demo                      # the scripted end-to-end run
python -m shelfready serve                     # the review desk, http://127.0.0.1:8000
```

## The four criteria, and what to look at

### 1. Presentation

* `python -m shelfready serve` → three market tabs, a label that looks like a label, findings with severity, provision and fix, a diff table and a reformulation panel. Server-rendered: the page is the engine's output, not a mock.
* `presentation/slides.pdf` — ten slides, the same story.
* `demo/shelfready-demo.mp4` — the 90-second cut.

### 2. Business value

* The problem is not hypothetical: "high fibre" on a 45 g oat bar is lawful in the EU (10.8 g/100 g ≥ 6 g) and unlawful in the US (4.32 g per 40 g RACC < 5.6 g). One pack, two answers.
* Who pays: SME food brands selling into two or three of the US/EU/UK; co-packers who print labels for several brands; label consultancies; retailers onboarding suppliers.
* What it replaces: a manual review per SKU per market, plus the rework when a market's rule was missed. What it adds: a verifiable record that pins the rule version used.
* Pricing hypothesis (not a claim): per-SKU-per-market review subscription, with the MCP server attached to the brand's existing tooling.

### 3. Application of technology

Look for the parts that are hard, not the parts that are shiny:

* **Mass balance with process loss** — `nutrition.compute` divides by finished weight, not raw weight. Test: `test_finished_weight_uses_process_loss`.
* **Two carbohydrate definitions** — US total vs EU available. Visible in the diff row "Carbohydrate".
* **Rounding ladders** — FDA step functions, EU precision, salt at 0.01 g. Tests: `test_us_*_ladder`.
* **Allergen derivation** — 9 vs 14, wheat vs gluten cereals, sulphites above 10 mg/kg computed from the recipe. Tests: `test_oats_is_an_eu_allergen_but_not_a_us_one`, `test_sulphites_only_above_ten_mg_per_kg`.
* **Claim thresholds and translation** — same claim, different answers; strongest lawful variant. Tests: `test_claim_thresholds_differ_by_market`, `test_claim_replacement_is_strongest_lawful`.
* **Verification of a foreign draft** — `python -m shelfready check cocoa-oat-bar --draft cocoa-oat-bar-eu-from-llm` finds 5 criticals and 10 majors in a realistic model-written label, each with a citation and a fix.
* **Search that is scored by the verifier** — `reformulate` proposes a recipe change only after re-running the full verification on it.
* **Evidence chain** — tamper with a record and `verify-record` fails; change a rule pack and old records fail. Test: `test_record_verifies_and_detects_tampering`.
* **MCP surface** — 11 tools over protocol `2025-06-18`; `test_mcp_handshake` drives the real handler.
* **Wellknown** — a live HTTP integration with a fallback path and a real handshake probe: `python -m shelfready discover "OCR a scanned supplier specification sheet" --probe` (index `resolve` → candidate → `initialize` probe → decision; a 401 is reported as `needs_auth`, not hidden).

### 4. Originality

* The unit of work is **one recipe, several jurisdictions**, not one label. The interesting artefact is the *diff* between markets, each line carrying its regulatory reason.
* The agent's job is **refusal and repair**, not generation: it drops a claim it cannot substantiate, replaces a claim with the strongest lawful variant, and searches for the smallest recipe change that satisfies the whole market set.
* Every verdict is **recomputable by hand** and pinned into a hash-chained record; the model is optional and cannot change a number.

## Claims and how to falsify them

| Claim | How to check |
|---|---|
| "No dependencies" | `python -c "import shelfready, sys; print([m for m in sys.modules if m.startswith('shelfready')])"`, `pip show` shows nothing |
| "Deterministic" | run `check` twice and diff the report JSON; run the solver twice, same candidate |
| "Offline" | `SHELFREADY_OFFLINE=1` makes discovery return a clean `builtin` decision; nothing else touches the network |
| "The verifier catches an LLM draft" | `check … --draft cocoa-oat-bar-eu-from-llm` |
| "Claims differ by market" | `diff cocoa-oat-bar`, row "Claim: High fibre" |
| "The record is tamper-evident" | edit one byte of `verdicts.us.verdict` in the JSON, run `verify-record` |
| "MCP works" | `printf '{"jsonrpc":"2.0","id":1,"method":"initialize"}\n' \| python -m shelfready mcp` |

## Questions we expect

**Is this just a rules engine?** The engine is the product, and the agent is how a person uses it: plan the checks, decide what to do with a failed claim, search for the smallest repair, re-verify, issue the record. A model is optional and cannot change a number. Rules engines do not get demoed as agents; agents that cannot show their arithmetic do not get trusted with a label.

**Why not use an LLM to read the regulation?** Because a label is a legal statement that has to be identical on Tuesday and on the day of an audit. The regulation is turned into reviewed, versioned data once — that is the work — and the model is used where it is good: messy intake and prose.

**What happens when the rule pack is wrong?** The record pins the digest, the reviewer can change the pack and bump its version, and every old record now fails verification instead of silently changing meaning. That is the audit behaviour you want.

**Does it replace a compliance consultant?** No. It removes the arithmetic and the checklist drudgery, and it makes the consultant's review faster and auditable. The rule pack is the consultant's knowledge, written down.
