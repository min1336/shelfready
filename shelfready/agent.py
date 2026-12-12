"""The agent: plan, call tools, prove, record.

The planner is deterministic on purpose. A compliance decision has to be the same
on Tuesday as it was on Monday, and it has to be explainable to an auditor, so the
agent's job is to decide *which checks to run and what to do about the results*,
not to invent numbers. A model can be attached for reading supplier paperwork and
for writing the memo; it cannot change a verdict.
"""

from __future__ import annotations

import re
from typing import Any, Callable

from . import claims as claimlib, labels, rulepacks, tools
from .models import Formulation

VERDICT_ORDER = {"fail": 0, "needs_fixes": 1, "needs_evidence": 2, "pass_with_notes": 3, "pass": 4}


def _summarise(result: dict[str, Any]) -> dict[str, Any]:
    """Keep a hashable, small summary of a tool result for the record chain."""
    if not isinstance(result, dict):
        return {"value": str(result)[:200]}
    keys = ("verdicts", "summary", "record_sha256", "score", "decision", "note", "market", "finished_g", "candidates")
    summary = {k: result[k] for k in keys if k in result}
    if "candidates" in summary and isinstance(summary["candidates"], list):
        summary["candidates"] = len(summary["candidates"])
    return summary or {"keys": sorted(result)[:8]}


def plan_claims(formulation: Formulation, markets: list[str], claims: list[str], hard: bool) -> tuple[dict[str, list[str]], list[str]]:
    """Decide what each market's pack may say.

    With ``hard`` the claims are goals the recipe must satisfy; without it a claim
    that fails is replaced by the strongest lawful claim of the same family.
    """
    plan: dict[str, list[str]] = {}
    raw_notes: list[dict[str, str]] = []
    for market in markets:
        keep: list[str] = []
        for claim in claims:
            verdict = claimlib.evaluate(formulation, market, claim)
            if verdict["status"] == "pass":
                keep.append(claim)
            elif verdict["status"] == "fail":
                replacement = claimlib.best_variant(formulation, market, claim)
                if replacement and not hard:
                    keep.append(replacement["text"])
                    raw_notes.append({"market": market, "text": f"'{claim}' is not lawful here; print '{replacement['text']}' instead."})
                else:
                    raw_notes.append(
                        {
                            "market": market,
                            "text": f"'{claim}' fails ({verdict.get('value')} {verdict.get('unit')} vs "
                            f"{verdict.get('op')} {verdict.get('threshold')}).",
                        }
                    )
            elif verdict["status"] == "needs_evidence":
                raw_notes.append({"market": market, "text": f"'{claim}' needs a certificate and a laboratory result; dropped."})
            else:
                raw_notes.append({"market": market, "text": f"'{claim}' is not an authorised claim; dropped."})
        plan[market] = keep
    notes: list[str] = []
    for text in dict.fromkeys(n["text"] for n in raw_notes):
        markets_hit = [n["market"] for n in raw_notes if n["text"] == text]
        if len(markets_hit) == len(markets):
            notes.append(text)
        else:
            notes.extend(f"{m.upper()}: {text}" for m in markets_hit)
    return plan, notes


class AgentRun:
    def __init__(
        self,
        formulation: Formulation,
        goals: dict[str, Any] | None = None,
        on_step: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self.formulation = formulation
        self.goals = dict(goals or {})
        self.markets = list(self.goals.get("markets") or rulepacks.markets())
        self.on_step = on_step
        self.steps: list[dict[str, Any]] = []
        self.tool_trace: list[dict[str, Any]] = []
        self._n = 0

    # ------------------------------------------------------------------ #

    def _step(self, phase: str, summary: str, *, tool: str | None = None, detail: str = "", result: Any = None) -> None:
        self._n += 1
        step = {"n": self._n, "phase": phase, "summary": summary, "tool": tool, "detail": detail}
        self.steps.append(step)
        if self.on_step:
            self.on_step(step)

    def _call(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        result = tools.call_tool(name, args)
        self.tool_trace.append({"tool": name, "args": args, "result": _summarise(result)})
        return result

    # ------------------------------------------------------------------ #

    def run(self) -> dict[str, Any]:
        goals = self.goals
        hard_claims = list(goals.get("keep_claims") or [])
        remove_allergens = list(goals.get("remove_allergens") or [])
        markets = self.markets

        self._step(
            "reason",
            f"Goal: get '{self.formulation.product.name}' sale-ready in {', '.join(m.upper() for m in markets)}"
            + (f", keeping {hard_claims}" if hard_claims else "")
            + (f", removing {remove_allergens}" if remove_allergens else "")
            + ".",
            detail="Read the recipe, then let each market's rule pack decide. Nothing is signed off that cannot be recomputed.",
        )

        nutrition = self._call("compute_nutrition", {"formulation": self.formulation.as_dict()})
        self._step(
            "tool",
            f"Mass balance: {nutrition.get('finished_g')} g finished from {self.formulation.total_raw_g:g} g of ingredients "
            f"({self.formulation.moisture_loss_pct:g}% process loss); {nutrition.get('per_100g', {}).get('energy_kcal', 0):.0f} kcal/100 g.",
            tool="compute_nutrition",
            result={"finished_g": nutrition.get("finished_g"), "energy_kcal": nutrition.get("per_100g", {}).get("energy_kcal")},
        )

        base_claims = hard_claims or list(self.formulation.product.claims)
        drafts = {m: labels.render_draft(self.formulation, m, claims=base_claims) for m in markets}
        report = self._call(
            "verify_labels",
            {"formulation": self.formulation.as_dict(), "markets": markets, "drafts": drafts},
        )
        self._step(
            "tool",
            "Verified the draft labels: "
            + ", ".join(
                f"{m.upper()} {report['markets'][m]['verdict']} ({report['markets'][m]['counts']['critical']} critical, "
                f"{report['markets'][m]['counts']['major']} major)"
                for m in markets
            )
            + ".",
            tool="verify_labels",
            result={"summary": report.get("summary")},
        )

        claim_rows = self._call(
            "translate_claims",
            {"formulation": self.formulation.as_dict(), "markets": markets, "claims": base_claims},
        )["claims"]
        claims_plan, notes = plan_claims(self.formulation, markets, base_claims, hard=bool(hard_claims))
        self._step(
            "reason",
            "Claim plan: " + "; ".join(f"{m.upper()} → {', '.join(v) or 'no claims'}" for m, v in claims_plan.items()),
            detail="A claim is a legal statement with a threshold, and the threshold is not the same in each market.",
        )

        # If hard claims are impossible, or a market still has blocking findings, search for a recipe change.
        initial_blocking = {
            m: report["markets"][m]["counts"]["critical"] + report["markets"][m]["counts"]["major"] for m in markets
        }
        needs_recipe_change = any(initial_blocking.values()) or any(
            claimlib.evaluate(self.formulation, m, c)["status"] != "pass" for m in markets for c in hard_claims
        )
        candidate = None
        if needs_recipe_change:
            solution = self._call(
                "reformulate",
                {
                    "formulation": self.formulation.as_dict(),
                    "goals": {
                        "markets": markets,
                        "keep_claims": hard_claims or [c for row in claims_plan.values() for c in row],
                        "remove_allergens": remove_allergens,
                        "max_steps": int(goals.get("max_steps", 2)),
                    },
                },
            )
            candidates = solution.get("candidates") or []
            candidate = candidates[0] if candidates else None
            if candidate:
                self._step(
                    "tool",
                    f"Reformulation found: {candidate['summary']}",
                    tool="reformulate",
                    detail=" / ".join(c["note"] for c in candidate["changes"] if c.get("note")),
                    result={"metrics": candidate["metrics"]},
                )
                self.formulation = Formulation.from_dict(candidate["formulation"])
                drafts = {m: labels.render_draft(self.formulation, m, claims=hard_claims or claims_plan[m]) for m in markets}
                report = self._call(
                    "verify_labels",
                    {"formulation": self.formulation.as_dict(), "markets": markets, "drafts": drafts},
                )
                self._step(
                    "observe",
                    "Re-verified the changed recipe: "
                    + ", ".join(f"{m.upper()} {report['markets'][m]['verdict']}" for m in markets)
                    + ".",
                    tool="verify_labels",
                    result={"summary": report.get("summary")},
                )
            else:
                self._step("observe", "No recipe change satisfies every goal without a full product trial; the label stays as drafted.", detail="")

        # Final per-market labels with the resolved claim text.
        final_plan, final_notes = plan_claims(self.formulation, markets, base_claims, hard=bool(hard_claims))
        final_drafts = {m: labels.render_draft(self.formulation, m, claims=hard_claims or final_plan[m]) for m in markets}
        final_report = self._call(
            "verify_labels",
            {"formulation": self.formulation.as_dict(), "markets": markets, "drafts": final_drafts},
        )
        self._step(
            "observe",
            "Final claim position: " + "; ".join(f"{m.upper()} → {', '.join(v) or 'no claims'}" for m, v in final_plan.items()),
            detail="Claims that cannot be substantiated are dropped, not softened.",
        )
        record = self._call(
            "export_record",
            {
                "formulation": self.formulation.as_dict(),
                "markets": markets,
                "claims": hard_claims or claims_plan[markets[0]],
                "tool_trace": self.tool_trace,
            },
        )
        self._step(
            "prove",
            f"Compliance record issued: {record['record']['record_sha256'][:16]}… (chain verified: {record['verification']['valid']}).",
            tool="export_record",
            detail="Rule-pack digests and the recipe digest are pinned, so a later rule change invalidates the record instead of silently changing the verdict.",
            result={"record_sha256": record["record"]["record_sha256"]},
        )

        open_items = [n for n in final_notes if "dropped" in n or "fails" in n or "instead" in n]
        for m in markets:
            for finding in final_report["markets"][m]["findings"]:
                if finding["severity"] in ("critical", "major", "unverified"):
                    open_items.append(f"{m.upper()}: {finding['title']}")

        return {
            "goal": goals,
            "steps": self.steps,
            "claims_plan": final_plan,
            "claims_translation": claim_rows,
            "initial_report": report,
            "final_report": final_report,
            "final_formulation": self.formulation.as_dict(),
            "record": record["record"],
            "record_verification": record["verification"],
            "candidate": candidate,
            "open_items": sorted(set(open_items)),
            "markets": markets,
        }


def run(formulation: Formulation, goals: dict[str, Any] | None = None, on_step: Callable[[dict[str, Any]], None] | None = None) -> dict[str, Any]:
    return AgentRun(formulation, goals, on_step).run()


# --------------------------------------------------------------------------- #
# Optional model-assisted intake and memo
# --------------------------------------------------------------------------- #

INTAKE_SYSTEM = """You read food supplier specification sheets and turn them into a formulation.
Return only JSON: {"product": {"name": ..., "brand": ..., "category": "snack_bar|yogurt|soup|cereal|confectionery|cheese|bread|beverage",
"serving_grams": number, "servings_per_package": number, "claims": [..], "may_contain": [..]},
"ingredients": [{"name": "<ingredient as written>", "grams": number}], "process": {"moisture_loss_pct": number}}
Use grams per batch. If a mass is given per 100 g, convert it to the batch total and say nothing else.
Do not invent ingredients that are not in the sheet. If an amount is missing, omit that ingredient and add it to "unparsed"."""


def parse_supplier_sheet(text: str, *, provider: str | None = None, model: str | None = None) -> dict[str, Any]:
    """Read a spec sheet into a formulation. Falls back to a strict line parser."""
    from .llm import LLMError, chat, extract_json

    try:
        answer = chat(
            [{"role": "system", "content": INTAKE_SYSTEM}, {"role": "user", "content": text[:12000]}],
            provider=provider,
            model=model,
            json_mode=True,
        )
        data = extract_json(answer)
        data["_parsed_by"] = "model"
        return data
    except LLMError as exc:
        parsed = _fallback_parse(text)
        parsed["_parsed_by"] = "deterministic"
        parsed["_model_error"] = str(exc)
        return parsed


def _fallback_parse(text: str) -> dict[str, Any]:
    ingredients = []
    for line in text.splitlines():
        match = re.match(r"^\s*[-*]?\s*([A-Za-z][A-Za-z ()\-/]+?)[\s:.,]+(\d+(?:[.,]\d+)?)\s*(g|kg)\b", line)
        if match:
            grams = float(match.group(2).replace(",", ".")) * (1000 if match.group(3) == "kg" else 1)
            ingredients.append({"name": match.group(1).strip(), "grams": grams})
    name = "Untitled product"
    for line in text.splitlines()[:6]:
        if ":" in line and line.lower().startswith(("product", "name")):
            name = line.split(":", 1)[1].strip()
            break
    return {
        "product": {"name": name, "brand": "Imported supplier", "category": "snack_bar", "serving_grams": 45, "claims": []},
        "ingredients": ingredients,
        "process": {"moisture_loss_pct": 0},
    }


MEMO_SYSTEM = """You are a food labelling compliance reviewer writing a short internal memo.
Use only the facts in the JSON. Never invent a number, a threshold or a regulation.
Write 120-180 words: what is ready, what blocks release, what the next action is, per market.
Plain English, no headings, no bullet points."""


def write_memo(result: dict[str, Any], *, provider: str | None = None, model: str | None = None) -> dict[str, Any]:
    from .llm import LLMError, chat

    brief = {
        "product": result["final_formulation"]["product"]["name"],
        "markets": {
            m: {
                "verdict": result["final_report"]["markets"][m]["verdict"],
                "findings": [
                    {"severity": f["severity"], "title": f["title"], "basis": f["basis"]}
                    for f in result["final_report"]["markets"][m]["findings"]
                    if f["severity"] in ("critical", "major", "unverified")
                ],
            }
            for m in result["markets"]
        },
        "open_items": result["open_items"],
    }
    try:
        text = chat(
            [{"role": "system", "content": MEMO_SYSTEM}, {"role": "user", "content": str(brief)}],
            provider=provider,
            model=model,
        )
        return {"text": text.strip(), "source": "model"}
    except LLMError as exc:
        return {"text": _template_memo(brief), "source": "template", "model_error": str(exc)}


def _template_memo(brief: dict[str, Any]) -> str:
    lines = []
    for market, data in brief["markets"].items():
        if not data["findings"]:
            lines.append(f"{market.upper()} is ready to print.")
        else:
            first = data["findings"][0]
            lines.append(f"{market.upper()} is {data['verdict'].replace('_', ' ')}: {first['title']} ({first['basis']}).")
    tail = (
        " Next actions: " + "; ".join(item.rstrip(".") for item in brief["open_items"]) + "."
        if brief.get("open_items")
        else ""
    )
    return f"{brief['product']}. " + " ".join(lines) + tail
