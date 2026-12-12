# Review notes — what a critical judge would attack, and what we did about it

Written before submission, by working through the submission as an adversary. Kept in the repository because the weaknesses are real and the fixes are part of the work.

## Execution bugs found by attacking the build

| Attack | What broke | Fix |
|---|---|---|
| Claim that a US label is non-compliant because "milk" is not in the ingredient list | False positive: FALCPA allows the `Contains:` statement to carry the declaration | Removed the check; the US path now verifies the statement, and the EU path verifies emphasis |
| Compare the US "Calories" row against kJ/kcal units | False "unit wrong" finding on every US panel | Energy parsing is now per market (bare number for US, kJ+kcal for EU/UK) |
| Call `diff_labels` over two markets through MCP | `KeyError: 'uk'` — the diff rows hard-coded three markets | Rows are built from the requested market list |
| Ask the solver for a recipe change on an already-lawful product | Returned "add 1 g chicory fibre", a worse score, looking silly | Candidates must beat the baseline; otherwise the solver says the pack is already lawful |
| Check the compliance record the agent issued | It had an empty tool chain: a tamper-evident record with nothing to chain | The agent records every tool call (name, arguments, result summary) and passes the trace into the record |
| Compare the agent's final claim plan with the drafts it verified | They could disagree (plan recomputed after the drafts were rendered) | Plan is recomputed before the final drafts |
| Add 2 g of fibre to a single-serve bar | The label still said 45 g while the product weighed 46.7 g | The solver keeps single-serve net weight honest; the verifier flags any net quantity more than 2% off the finished weight |
| Declare 600 g of soup when the recipe finishes at 375 g | The sample itself was inconsistent | Sample corrected; the verifier now catches this class of error |
| Send a 100 MB POST body to the demo server | Unbounded read | Capped at 2 MB with a 413 |
| Rely on the Wellknown index during a demo | `resolve` can take 20 s, and a "callable" flag is not a handshake | 8 s timeout + `search` fallback + an `initialize` probe that reports 401 as "needs the provider's own token" |

## Weaknesses that remain (and why)

1. **No browser screenshot of the web app.** This build environment has no HTML renderer, so the visual artefacts are the cover image, the deck and the *real server-rendered HTML* in `docs/ui-*.html`. Open those files in a browser to see exactly what the app serves. A deployed URL is listed in `SUBMIT-CHECKLIST.md` step 3 and in the submission once the deployment is live.
2. **Model paths are not covered by tests.** `llm.py` speaks four provider APIs with `urllib`; without a key it cannot be exercised. The deterministic paths — verifier, solver, MCP, web, records — are all tested. The demo uses the deterministic planner.
3. **Rule packs are a subset.** Three regimes, prepacked food, no health claims, no vitamin declarations in the EU, no dual-column US panel. `docs/RULES.md` lists exactly what is covered; the packs are data and are meant to be reviewed by a compliance professional.
4. **Composition is reference data.** A real deployment replaces it with supplier specifications and laboratory results; the engine treats them identically, and the energy cross-check surfaces the difference.
5. **The video is generated from real command output**, not captured from a screen. It is honest about the numbers (it re-runs the commands), but it is a rendered screencast.
6. **The business model is a hypothesis.** The customer, wedge and moat are argued, not validated; the one hard number is the recall statistic, which is sourced.
7. **`may contain` is consistency-checked, not risk-assessed.** The tool catches a contradiction with the recipe; it does not replace an allergen risk assessment.
8. **The three markets are not the world.** Adding a market means a rule pack plus allergen mapping, not just a translation.

## What would make this fail in front of a judge

* A judge asks "is this just a rules engine?" — the answer is in the agent trace and in the refusal behaviour (dropped claim, reformulation search), but it must be shown, not asserted.
* A judge asks "why should I trust the rule packs?" — the citations are in every finding and in `docs/RULES.md`, and the record pins their digest. It is a reviewed subset, not a legal database, and the submission says so.
* A judge tries the demo URL and finds a 404 — hence `SUBMIT-CHECKLIST.md` step 3, with the four pages to check by hand.
