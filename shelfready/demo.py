"""The scripted demonstration used in the video and by `make demo`.

It runs real code: every number printed here comes from the same engine a judge
can run with one command.
"""

from __future__ import annotations

import json
import time
from typing import Any

from . import api, claims as claimlib, labels, rulepacks
from .models import Formulation

RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
ACCENT = "\033[38;5;150m"
WARN = "\033[38;5;214m"
BAD = "\033[41;97m"


def _c(on: bool, code: str, text: str) -> str:
    return f"{code}{text}{RESET}" if on else text


def _pause(slow: bool, seconds: float = 1.2) -> None:
    if slow:
        time.sleep(seconds)


def run_demo(*, color: bool = False, slow: bool = False) -> int:
    formulation = api.load_sample("cocoa-oat-bar")
    draft = api.load_draft("cocoa-oat-bar-eu-from-llm")

    print(_c(color, BOLD, "\nShelfReady — one recipe in, three lawful labels out, with the receipts.\n"))
    print(_c(color, DIM, "Act 1 — the EU pack copy the brand already has (written by a model, in a hurry).\n"))
    print(labels.as_text(draft))
    _pause(slow, 2.0)

    print(_c(color, BOLD, "\nAct 2 — verify that EU pack copy; the US and UK drafts are generated from the same recipe for comparison\n"))
    report = api.check(formulation, ["us", "eu", "uk"], drafts={"eu": draft})
    for market, result in report["markets"].items():
        print(
            _c(color, BOLD, f"{market.upper():<3} ")
            + _c(color, WARN if result["verdict"] != "pass" else ACCENT, f"{result['verdict']} ({result['score']}/100)")
        )
        for finding in result["findings"]:
            if finding["severity"] in ("critical", "major", "unverified"):
                print(f"    {finding['severity']:<10} {finding['title']}")
                if finding.get("basis"):
                    print(_c(color, DIM, f"               {finding['basis']}"))
    _pause(slow, 2.0)

    print(_c(color, BOLD, "\nAct 3 — the same claim is legal in Amsterdam and illegal in Oakland\n"))
    for market in ("us", "eu", "uk"):
        for claim in formulation.product.claims:
            verdict = claimlib.evaluate(formulation, market, claim)
            if verdict["status"] == "pass":
                line = f"passes ({verdict['value']:g} {verdict['unit']} vs {verdict['op']} {verdict['threshold']})"
            elif verdict["status"] == "fail":
                best = claimlib.best_variant(formulation, market, claim)
                line = f"fails ({verdict['value']:g} {verdict['unit']}) → use '{best['text']}'" if best else "fails"
            elif verdict["status"] == "needs_evidence":
                line = "needs a certificate and a lab result"
            else:
                line = "not authorised"
            print(f"  {market.upper():<3} {claim:<18} {line}")
    _pause(slow, 2.4)

    print(_c(color, BOLD, "\nAct 4 — three labels from one recipe, and the reason each line differs\n"))
    diff = api.diff(formulation)
    for row in diff["rows"][:6]:
        print(_c(color, BOLD, row["feature"]))
        for market in diff["markets"]:
            print(f"    {market.upper():<3} {row[market]}")
        print(_c(color, DIM, f"    why: {row['why']}"))
    _pause(slow, 2.6)

    print(_c(color, BOLD, "\nAct 5 — smallest recipe change that makes the pack lawful in all three markets\n"))
    solution = api.reformulate(
        formulation,
        {"markets": ["us", "eu", "uk"], "keep_claims": ["High fibre", "Source of protein"], "remove_allergens": ["milk"]},
    )
    best = solution["candidates"][0]
    print(f"  {best['summary']}")
    for change in best["changes"]:
        if change.get("note"):
            print(_c(color, DIM, f"    · {change['note']}"))
    print("  per 100 g change: " + ", ".join(f"{k} {v:+g}" for k, v in best["delta_vs_baseline"].items()))
    _pause(slow, 2.4)

    print(_c(color, BOLD, "\nAct 6 — re-verify the changed recipe and issue the record\n"))
    changed = Formulation.from_dict(best["formulation"])
    final = api.check(changed, ["us", "eu", "uk"], claims=["High fibre", "Source of protein"])
    for market, result in final["markets"].items():
        print(
            f"  {market.upper():<3} "
            + _c(color, ACCENT if result["verdict"].startswith("pass") else WARN, f"{result['verdict']} ({result['score']}/100)")
            + _c(color, DIM, f"  {result['counts']['critical']} critical, {result['counts']['major']} major")
        )
    record = api.record(changed, final, tool_trace=[{"tool": "verify_labels", "args": {"markets": ["us", "eu", "uk"]}, "result": final["summary"]}])
    print(_c(color, DIM, f"  record {record['record_sha256'][:32]}…  chain verified: {api.verify_record(record)['valid']}"))
    _pause(slow, 1.8)

    print(_c(color, BOLD, "\nAct 7 — a capability the verifier does not have: ask the Wellknown index\n"))
    discovery = api.discover("OCR a scanned supplier specification sheet", probe=True)
    if discovery["ok"]:
        top = discovery["candidates"][0]
        print(f"  {top['name']}  [{top['handle']}]  status={top['status']} — {top['status_reason']}")
        probe_result = discovery.get("probe")
        if probe_result:
            print(_c(color, DIM, f"  handshake probe: HTTP {probe_result.get('status')} — {str(probe_result.get('error') or 'ok')[:120]}"))
        print(_c(color, DIM, f"  decision: {discovery['decision']['use']} — {discovery['decision']['reason']}"))
    else:
        print(_c(color, DIM, f"  index unavailable ({discovery['reason']}); the deterministic path still ran."))
    print(_c(color, DIM, "\nEvery number above can be reproduced offline: python -m shelfready check cocoa-oat-bar\n"))
    return 0
