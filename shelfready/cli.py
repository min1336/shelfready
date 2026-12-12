"""Command line interface: the same engine the web app and the MCP server use."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from . import agent as agentlib
from . import api, labels, rulepacks
from .models import Formulation

SEVERITY_COLOR = {
    "critical": "\033[41;97m",
    "major": "\033[38;5;208m",
    "unverified": "\033[38;5;214m",
    "minor": "\033[38;5;111m",
    "advisory": "\033[38;5;245m",
}
VERDICT_COLOR = {
    "fail": "\033[41;97m",
    "needs_fixes": "\033[38;5;208m",
    "needs_evidence": "\033[38;5;214m",
    "pass_with_notes": "\033[38;5;111m",
    "pass": "\033[42;97m",
}
RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"


def _color(enabled: bool, code: str, text: str) -> str:
    return f"{code}{text}{RESET}" if enabled else text


def _use_color() -> bool:
    value = os.environ.get("FORCE_COLOR")
    if value is not None:
        return value.strip().lower() not in ("0", "false", "no", "")
    return sys.stdout.isatty()


def _load(target: str) -> Formulation:
    path = Path(target)
    if path.exists():
        return Formulation.from_dict(json.loads(path.read_text(encoding="utf-8")))
    return api.load_sample(target)


def print_report(report: dict[str, Any], *, color: bool | None = None, show_draft: bool = False) -> None:
    color = _use_color() if color is None else color
    print()
    print(_color(color, BOLD, f"{report['product']['name']}  ·  {report['product']['brand']}  ·  {report['finished_g']:g} g finished"))
    for market, result in report["markets"].items():
        counts = result["counts"]
        badge = _color(color, VERDICT_COLOR[result["verdict"]], f" {result['verdict'].upper()} ")
        print(
            f"\n{market.upper():<3} {badge} {result['score']:>3}/100   "
            + _color(color, DIM, f"{counts['critical']} critical · {counts['major']} major · {counts['unverified']} unverified · "
                                  f"{counts['minor']} minor · {counts['advisory']} advisory")
        )
        for finding in result["findings"]:
            if finding["severity"] == "advisory" and not os.environ.get("SHELFREADY_VERBOSE"):
                continue
            tag = _color(color, SEVERITY_COLOR[finding["severity"]], f"{finding['severity']:>10}")
            print(f"     {tag}  {finding['title']}")
            if finding.get("detail"):
                print(f"                {_color(color, DIM, finding['detail'])}")
            if finding.get("basis"):
                print(f"                {_color(color, DIM, 'basis: ' + finding['basis'])}")
            if finding.get("fix") and finding["severity"] in ("critical", "major"):
                print(f"                fix: {finding['fix']}")
        if show_draft:
            print()
            print(_color(color, DIM, labels.as_text(result["draft"])))


def cmd_samples(args: argparse.Namespace) -> int:
    for row in api.list_samples():
        print(f"{row['slug']:<26} {row['name']:<28} {row['category']:<12} claims: {', '.join(row['claims']) or '—'}")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    formulation = _load(args.source)
    markets = [m.strip() for m in args.markets.split(",")] if args.markets else None
    drafts = {}
    if args.draft:
        draft = api.load_draft(args.draft)
        target = draft.get("market") or (markets or ["eu"])[0]
        drafts[target] = draft
    claims = [c.strip() for c in args.claims.split(";")] if args.claims else None
    report = api.check(formulation, markets, drafts, claims=claims)
    print_report(report, show_draft=args.show_label)
    if args.json:
        Path(args.json).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"\nJSON written to {args.json}")
    return 0 if all(r["verdict"] in ("pass", "pass_with_notes") for r in report["markets"].values()) else 1


def cmd_label(args: argparse.Namespace) -> int:
    formulation = _load(args.source)
    draft = labels.render_draft(formulation, args.market)
    if args.json:
        print(json.dumps(draft, indent=2, ensure_ascii=False))
    else:
        print(labels.as_text(draft))
    return 0


def cmd_diff(args: argparse.Namespace) -> int:
    formulation = _load(args.source)
    color = _use_color()
    result = api.diff(formulation, [m.strip() for m in args.markets.split(",")] if args.markets else None)
    for row in result["rows"]:
        print(_color(color, BOLD, row["feature"]))
        for market in result["markets"]:
            print(f"   {market.upper():<3} {row[market]}")
        print(f"   {_color(color, DIM, 'why: ' + row['why'])}")
        print()
    return 0


def cmd_reformulate(args: argparse.Namespace) -> int:
    formulation = _load(args.source)
    goals: dict[str, Any] = {}
    if args.markets:
        goals["markets"] = [m.strip() for m in args.markets.split(",")]
    if args.keep_claims:
        goals["keep_claims"] = [c.strip() for c in args.keep_claims.split(";")]
    if args.remove_allergens:
        goals["remove_allergens"] = [a.strip() for a in args.remove_allergens.split(",")]
    goals["max_steps"] = args.max_steps
    result = api.reformulate(formulation, goals)
    color = _use_color()
    base = result["baseline"]["metrics"]
    print(_color(color, BOLD, f"\nBaseline score {base['score']:g}  " + ", ".join(f"{m.upper()} {v['verdict']}" for m, v in base["verdicts"].items())))
    for index, candidate in enumerate(result["candidates"], start=1):
        metrics = candidate["metrics"]
        print(_color(color, BOLD, f"\n{index}. {candidate['summary']}"))
        print(
            "   "
            + ", ".join(f"{m.upper()} {v['verdict']} ({v['score']}/100)" for m, v in metrics["verdicts"].items())
            + f"   ranking {metrics['score']:g}"
        )
        print("   per 100 g delta: " + ", ".join(f"{k} {v:+g}" for k, v in candidate["delta_vs_baseline"].items()))
        for change in candidate["changes"]:
            if change.get("note"):
                print(_color(color, DIM, "   · " + change["note"]))
    return 0


def cmd_record(args: argparse.Namespace) -> int:
    formulation = _load(args.source)
    report = api.check(formulation)
    record = api.record(formulation, report)
    text = json.dumps(record, indent=2, ensure_ascii=False)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"Record written to {args.out}")
    else:
        print(text)
    print("verification:", api.verify_record(record))
    return 0


def cmd_verify_record(args: argparse.Namespace) -> int:
    record = json.loads(Path(args.file).read_text(encoding="utf-8"))
    result = api.verify_record(record)
    print(("VALID  " if result["valid"] else "INVALID ") + f"record {record.get('record_sha256', '')[:16]}…")
    for problem in result["problems"]:
        print("  -", problem)
    return 0 if result["valid"] else 1


def cmd_discover(args: argparse.Namespace) -> int:
    result = api.discover(args.need, limit=args.limit, probe=args.probe)
    if not result["ok"]:
        print(f"index unavailable: {result['reason']}")
        print("decision:", result["decision"]["reason"])
        return 1
    print(f"need: {result['need']}\nindex: {result['api']}\n")
    for candidate in result["candidates"]:
        print(
            f"  {candidate['name']}  [{candidate['handle']}]  status={candidate['status']}  score={candidate['score']}"
        )
        print(f"    {candidate['summary']}")
        callable_text = {True: "yes", False: "no", None: "unknown"}.get(candidate["callable"], "unknown")
        print(f"    last ok: {candidate['last_ok_at']}  callable={callable_text}")
    recommendation = result["recommendation"]
    if recommendation:
        print("\nrecommendation:", json.dumps(recommendation, indent=2))
    else:
        print("\nrecommendation: none ranked; using the first live candidate that exposes an endpoint")
    if result.get("probe"):
        print("probe:", json.dumps(result["probe"], indent=2))
    print("decision:", result["decision"]["use"], "—", result["decision"]["reason"])
    return 0


def cmd_agent(args: argparse.Namespace) -> int:
    formulation = _load(args.source)
    goals: dict[str, Any] = {}
    if args.markets:
        goals["markets"] = [m.strip() for m in args.markets.split(",")]
    if args.keep_claims:
        goals["keep_claims"] = [c.strip() for c in args.keep_claims.split(";")]
    if args.remove_allergens:
        goals["remove_allergens"] = [a.strip() for a in args.remove_allergens.split(",")]
    goals["max_steps"] = args.max_steps
    color = _use_color()

    def show(step: dict[str, Any]) -> None:
        prefix = {
            "reason": _color(color, "\033[38;5;111m", "plan  "),
            "tool": _color(color, "\033[38;5;150m", "call  "),
            "observe": _color(color, "\033[38;5;214m", "see   "),
            "prove": _color(color, "\033[42;97m", "proof "),
        }.get(step["phase"], step["phase"])
        print(f"{step['n']:02d} {prefix} {step['summary']}")
        if step.get("detail") and args.verbose:
            print(f"            {_color(color, DIM, step['detail'])}")

    result = agentlib.run(formulation, goals, on_step=show)
    print_report(result["final_report"])
    if args.memo:
        memo = agentlib.write_memo(result, provider=args.provider, model=args.model)
        print("\n" + _color(color, BOLD, "Memo") + f"  ({memo['source']})")
        print(memo["text"])
    if result["open_items"]:
        print("\n" + _color(color, BOLD, "Open items"))
        for item in result["open_items"]:
            print("  -", item)
    if args.json:
        Path(args.json).write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"\nJSON written to {args.json}")
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    from .web import serve

    return serve(host=args.host, port=args.port)


def cmd_mcp(args: argparse.Namespace) -> int:
    from .mcp_server import main as mcp_main

    return mcp_main()


def cmd_demo(args: argparse.Namespace) -> int:
    from .demo import run_demo

    return run_demo(color=_use_color() or bool(os.environ.get("FORCE_COLOR")), slow=args.slow)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="shelfready", description="Multi-market food label compliance, with receipts.")
    parser.add_argument("--version", action="version", version="shelfready 1.0.0")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("samples", help="list the bundled formulations")
    p.set_defaults(func=cmd_samples)

    p = sub.add_parser("check", help="verify drafts for every market")
    p.add_argument("source", help="sample name or path to a formulation JSON")
    p.add_argument("--markets", help="comma separated: us,eu,uk")
    p.add_argument("--draft", help="path or sample draft name to verify instead of the rendered label")
    p.add_argument("--claims", help="semicolon separated claim text to check")
    p.add_argument("--show-label", action="store_true", help="print the drafted label under the findings")
    p.add_argument("--json", help="write the full report to this path")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("label", help="print a label draft")
    p.add_argument("source")
    p.add_argument("--market", default="eu", choices=["us", "eu", "uk"])
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_label)

    p = sub.add_parser("diff", help="show how one recipe becomes three labels")
    p.add_argument("source")
    p.add_argument("--markets")
    p.set_defaults(func=cmd_diff)

    p = sub.add_parser("reformulate", help="find the smallest recipe change that meets goals")
    p.add_argument("source")
    p.add_argument("--markets")
    p.add_argument("--keep-claims", help="semicolon separated claims that must remain lawful")
    p.add_argument("--remove-allergens", help="comma separated allergen ids")
    p.add_argument("--max-steps", type=int, default=2)
    p.set_defaults(func=cmd_reformulate)

    p = sub.add_parser("record", help="issue and verify a compliance record")
    p.add_argument("source")
    p.add_argument("--out")
    p.set_defaults(func=cmd_record)

    p = sub.add_parser("verify-record", help="re-verify an issued record")
    p.add_argument("file")
    p.set_defaults(func=cmd_verify_record)

    p = sub.add_parser("discover", help="ask Wellknown for a capability ShelfReady lacks")
    p.add_argument("need")
    p.add_argument("--limit", type=int, default=3)
    p.add_argument("--probe", action="store_true", help="attempt an MCP handshake with the recommended endpoint")
    p.set_defaults(func=cmd_discover)

    p = sub.add_parser("agent", help="run the plan-and-verify agent")
    p.add_argument("source")
    p.add_argument("--markets")
    p.add_argument("--keep-claims")
    p.add_argument("--remove-allergens")
    p.add_argument("--max-steps", type=int, default=2)
    p.add_argument("--provider", help="openai|anthropic|google|groq|ollama")
    p.add_argument("--model")
    p.add_argument("--memo", action="store_true", help="write the compliance memo (model or template)")
    p.add_argument("--verbose", action="store_true")
    p.add_argument("--json")
    p.set_defaults(func=cmd_agent)

    p = sub.add_parser("serve", help="run the web app")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("mcp", help="run the MCP server on stdio")
    p.set_defaults(func=cmd_mcp)

    p = sub.add_parser("demo", help="run the scripted end-to-end demonstration")
    p.add_argument("--slow", action="store_true", help="pause between acts")
    p.set_defaults(func=cmd_demo)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
