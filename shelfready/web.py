"""The web app: a server-rendered review desk.

Server-side rendering is a deliberate choice. The page a judge sees is the same
HTML the engine produced, with no client state to drift, and every control is a
plain link or form so it works in any browser and in a screenshot.
"""

from __future__ import annotations

import json
import secrets
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from . import api, labels, rulepacks
from .models import Formulation

STATIC_DIR = Path(__file__).resolve().parent / "web"
DEMO_DIR = Path(__file__).resolve().parent.parent / "demo"
DEMO_TYPES = {".mp4": "video/mp4", ".webm": "video/webm", ".txt": "text/plain; charset=utf-8",
              ".pdf": "application/pdf", ".png": "image/png"}
_STORE: dict[str, dict[str, Any]] = {}
_TTL = 60 * 60 * 6

SEVERITY_CLASS = {
    "critical": "sev-critical",
    "major": "sev-major",
    "unverified": "sev-unverified",
    "minor": "sev-minor",
    "advisory": "sev-advisory",
}
VERDICT_CLASS = {
    "fail": "v-fail",
    "needs_fixes": "v-fixes",
    "needs_evidence": "v-evidence",
    "pass_with_notes": "v-notes",
    "pass": "v-pass",
}


def _esc(text: Any) -> str:
    import html

    return html.escape(str(text), quote=True)


def _token(formulation: dict[str, Any], label: str) -> str:
    now = time.time()
    for key, value in list(_STORE.items()):
        if now - value["created"] > _TTL:
            del _STORE[key]
    token = secrets.token_urlsafe(6)
    _STORE[token] = {"formulation": formulation, "label": label, "created": now}
    return token


def _from_store(token: str | None) -> Formulation | None:
    if not token or token not in _STORE:
        return None
    return Formulation.from_dict(_STORE[token]["formulation"])


def _params(path: str) -> dict[str, str]:
    parsed = urlparse(path)
    return {k: v[-1] for k, v in parse_qs(parsed.query).items()}


def _pair_bold(escaped: str) -> str:
    out = []
    open_tag = False
    for chunk in escaped.split("**"):
        if open_tag:
            out.append(f"<strong>{chunk}</strong>")
        else:
            out.append(chunk)
        open_tag = not open_tag
    return "".join(out)


def _label_card(draft: dict[str, Any], market: str) -> str:
    rows = draft.get("nutrition", {}).get("rows", [])
    if market == "us":
        nutrition_rows = "".join(
            f"<tr><th>{_esc(row['label'])}</th><td class='num'>{_esc(row['value'])}</td>"
            f"<td class='dv'>{'' if row.get('dv') is None else str(row['dv']) + '%'}</td></tr>"
            for row in rows
        )
        serving = draft.get("nutrition", {}).get("serving", {})
        panel = f"""
        <div class="nf">
          <div class="nf-title">Nutrition Facts</div>
          <div class="nf-serving">{_esc(serving.get('servings_per_container', 1))} servings per container<br>
            <strong>Serving size {_esc(serving.get('serving_size', ''))}</strong></div>
          <table class="nf-table"><thead><tr><th>Amount per serving</th><th></th><th class="dv">% DV*</th></tr></thead>
          <tbody>{nutrition_rows}</tbody></table>
          <div class="nf-foot">*The % Daily Value tells you how much a nutrient in a serving contributes to a daily diet. 2,000 calories a day is used for general nutrition advice.</div>
        </div>"""
        allergens = draft.get("allergen_statement")
        allergen_html = f"<p class='allergen-line'>{_esc(allergens)}</p>" if allergens else ""
        quid_html = ""
    else:
        nutrition_rows = "".join(
            f"<tr class='{'sub' if row.get('indent') else ''}'><th>{_esc(row['label'])}</th><td class='num'>{_esc(row['value'])}</td></tr>"
            for row in rows
        )
        panel = f"""
        <table class="eu-table"><thead><tr><th>Nutrition</th><th class="num">per 100 g</th></tr></thead>
        <tbody>{nutrition_rows}</tbody></table>"""
        allergen_html = ""
        quid = draft.get("quid") or {}
        quid_html = (
            "<p class='quid'>QUID: " + ", ".join(f"{_esc(k)} {v:.0f}%" for k, v in quid.items()) + "</p>" if quid else ""
        )

    claims = draft.get("claims") or []
    claim_html = "".join(f"<span class='chip'>{_esc(c)}</span>" for c in claims)
    may = draft.get("may_contain") or []
    may_html = f"<p class='may'>May contain: {_esc(', '.join(may))}</p>" if may else ""
    business = draft.get("business") or {}
    return f"""
    <article class="label-card">
      <header>
        <div class="brand">{_esc(draft.get('brand', ''))}</div>
        <h3>{_esc(draft.get('product_name', ''))}</h3>
        <div class="net">{_esc(draft.get('net_quantity', ''))}</div>
      </header>
      <div class="claims">{claim_html}</div>
      <p class="ingredients"><span class="lead">Ingredients:</span> {_pair_bold(_esc(draft.get('ingredients', '')))}</p>
      {allergen_html}
      {quid_html}
      {panel}
      {may_html}
      <footer>
        <div>{_esc(business.get('name', ''))}, {_esc(business.get('address', ''))}</div>
        <div>{_esc(draft.get('storage', ''))}</div>
        <div>{_esc(draft.get('best_before', ''))}</div>
      </footer>
    </article>"""


def _finding_card(finding: dict[str, Any]) -> str:
    basis = f"<div class='basis'>{_esc(finding['basis'])}</div>" if finding.get("basis") else ""
    detail = f"<p>{_esc(finding['detail'])}</p>" if finding.get("detail") else ""
    fix = f"<div class='fix'><span>Fix</span> {_esc(finding['fix'])}</div>" if finding.get("fix") else ""
    return f"""
    <li class="finding {SEVERITY_CLASS.get(finding['severity'], '')}">
      <div class="finding-head"><span class="sev">{_esc(finding['severity'])}</span>
        <span class="cat">{_esc(finding['category'])}</span>
        <h4>{_esc(finding['title'])}</h4></div>
      {detail}{basis}{fix}
    </li>"""


def _market_section(report: dict[str, Any], market: str) -> str:
    result = report["markets"][market]
    counts = result["counts"]
    findings = [f for f in result["findings"] if f["severity"] != "advisory"]
    advisories = [f for f in result["findings"] if f["severity"] == "advisory"]
    finding_html = "".join(_finding_card(f) for f in findings) or "<li class='finding ok'>No blocking findings. This label can go to print.</li>"
    advisory_html = (
        "<details class='advisories'><summary>" + f"{len(advisories)} advisory note(s)</summary><ul>"
        + "".join(_finding_card(f) for f in advisories)
        + "</ul></details>"
        if advisories
        else ""
    )
    label = _label_card(result["draft"], market)
    return f"""
    <section class="market">
      <div class="verdict {VERDICT_CLASS.get(result['verdict'], '')}">
        <div class="badge">{_esc(result['verdict'].replace('_', ' ').upper())}</div>
        <div class="score"><span>{result['score']}</span>/100</div>
        <div class="counts">{counts['critical']} critical · {counts['major']} major · {counts['unverified']} unverified · {counts['minor']} minor</div>
      </div>
      <div class="market-grid">
        <div class="label-wrap">{label}</div>
        <div class="findings-wrap"><ul class="findings">{finding_html}</ul>{advisory_html}</div>
      </div>
    </section>"""


def _tabs(sample: str, market: str, draft_mode: str, claims: str, token: str | None = None) -> str:
    bits = []
    for m in rulepacks.markets():
        active = "active" if m == market else ""
        query = f"token={_esc(token)}" if token else f"sample={_esc(sample)}"
        bits.append(
            f"<a class='tab {active}' href='/?{query}&market={m}&draft={_esc(draft_mode)}&claims={_esc(claims)}'>{m.upper()}</a>"
        )
    return "<nav class='tabs'>" + "".join(bits) + "</nav>"


def _diff_section(report: dict[str, Any], sample: str, market: str, draft_mode: str, claims: str) -> str:
    diff = report.get("diff")
    if not diff:
        return ""
    head = "".join(f"<th>{m.upper()}</th>" for m in diff["markets"])
    body = "".join(
        f"<tr><th>{_esc(row['feature'])}</th>"
        + "".join(f"<td>{_esc(row[m])}</td>" for m in diff["markets"])
        + f"<td class='why'>{_esc(row['why'])}</td></tr>"
        for row in diff["rows"]
    )
    return f"""
    <section class="panel">
      <div class="panel-head"><h2>One recipe, three labels</h2><p>Each line differs because a market differs, not because a number was typed differently.</p></div>
      <table class="diff"><thead><tr><th></th>{head}<th>Why</th></tr></thead><tbody>{body}</tbody></table>
    </section>"""


def _fix_section(fix: dict[str, Any] | None, sample: str, market: str, draft_mode: str, claims: str) -> str:
    if not fix:
        return ""
    base = fix["baseline"]["metrics"]
    cards = []
    for index, candidate in enumerate(fix["candidates"], start=1):
        metrics = candidate["metrics"]
        verdicts = "".join(
            f"<span class='pill {VERDICT_CLASS.get(v['verdict'], '')}'>{m.upper()} {_esc(v['verdict'].replace('_', ' '))}</span>"
            for m, v in metrics["verdicts"].items()
        )
        deltas = " ".join(f"<span>{_esc(k)} {v:+g}</span>" for k, v in candidate["delta_vs_baseline"].items())
        token = _token(candidate["formulation"], "reformulated")
        cards.append(
            f"""
        <article class="candidate">
          <div class="cand-head"><span class="rank">{index}</span><h3>{_esc(candidate['summary'])}</h3></div>
          <div class="pills">{verdicts}</div>
          <div class="deltas">{deltas}</div>
          <ul class="reasons">{''.join(f"<li>{_esc(c['note'])}</li>" for c in candidate['changes'] if c.get('note'))}</ul>
          <a class="apply" href="/?token={token}&market={market}">Apply this recipe and re-verify</a>
        </article>"""
        )
    return f"""
    <section class="panel">
      <div class="panel-head"><h2>Smallest recipe change</h2>
        <p>Baseline {base['score']:g}/100. Every candidate below was re-verified; the engine that judged the original judged the fix.</p></div>
      <div class="candidates">{''.join(cards)}</div>
    </section>"""


def render_page(path: str) -> str:
    params = _params(path)
    sample = params.get("sample", "cocoa-oat-bar")
    market = params.get("market", "eu")
    draft_mode = params.get("draft", "gold")
    claims_param = params.get("claims", "")
    token = params.get("token")

    formulation = _from_store(token) or api.load_sample(sample)
    claims = [c for c in claims_param.split("|") if c] if claims_param else list(formulation.product.claims)
    if draft_mode == "pack" and sample == "cocoa-oat-bar":
        drafts = {"eu": api.load_draft("cocoa-oat-bar-eu-from-llm")}
    else:
        drafts = {}
    report = api.check(formulation, list(rulepacks.markets()), drafts, claims=claims)
    report["diff"] = api.diff(formulation) if draft_mode != "pack" else None

    fix = None
    if params.get("fix") == "1":
        fix = api.reformulate(
            formulation,
            {
                "markets": list(rulepacks.markets()),
                "keep_claims": ["High fibre", "Source of protein"],
                "remove_allergens": ["milk"],
                "max_steps": 2,
            },
        )
    record_html = ""
    if params.get("record") == "1":
        record = api.record(formulation, report)
        rtok = _token(formulation, "record")
        _STORE[rtok]["record"] = record
        record_html = f"""
        <section class="panel record">
          <div class="panel-head"><h2>Compliance record</h2><p>Rule-pack digests, recipe digest and a hash-chained tool log. Change a rule and the verdict invalidates.</p></div>
          <pre>{_esc(json.dumps(record, indent=2)[:2600])}</pre>
          <div class="row"><a class="apply" href="/record/{rtok}.json">Download record JSON</a>
          <span class="hash">sha256 {record['record_sha256'][:32]}…</span></div>
        </section>"""

    sample_links = " ".join(
        f"<a class='pill {'on' if s['slug'] == sample else ''}' href='/?sample={s['slug']}&market={market}'>{_esc(s['name'])}</a>"
        for s in api.list_samples()
    )
    claims_text = "|".join(claims)
    counts_line = " · ".join(
        f"{m.upper()} {report['markets'][m]['verdict'].replace('_', ' ')}" for m in report["markets"]
    )
    base_query = f"token={_esc(token)}" if token else f"sample={_esc(sample)}"
    draft_note = (
        "<p class='draft-note'>Reviewing the brand's EU pack copy. The US and UK labels are generated from the same recipe for comparison.</p>"
        if draft_mode == "pack"
        else ""
    )
    nav_extra = (
        f"<a class='pill {'on' if draft_mode == 'pack' else ''}' href='/?sample=cocoa-oat-bar&market=eu&draft={'gold' if draft_mode == 'pack' else 'pack'}'>"
        f"{'verifying the pack copy' if draft_mode == 'pack' else 'verify the pack copy (5 criticals)'}</a>"
    )
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ShelfReady — {_esc(formulation.product.name)} · {market.upper()}</title>
<link rel="stylesheet" href="/static/styles.css">
</head>
<body>
<header class="top">
  <div class="brandmark">
    <svg width="30" height="30" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M4 3h12l4 4v14H4z" stroke="currentColor" stroke-width="1.6"/>
      <path d="M8 12l2.6 2.6L16.5 8.8" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>
    </svg>
    <div><strong>ShelfReady</strong><span>one recipe · three lawful labels · with the receipts</span></div>
  </div>
  <div class="status">
    <span class="dot"></span> deterministic · offline
    <span class="sep">|</span> rule packs {', '.join(f'{m.upper()} {rulepacks.version(m)}' for m in rulepacks.markets())}
  </div>
</header>
<main>
  <section class="recipe panel">
    <div class="recipe-main">
      <h1>{_esc(formulation.product.name)}</h1>
      <p class="meta">{_esc(formulation.product.brand)} · {formulation.product.category.replace('_', ' ')} ·
        {report['finished_g']:g} g finished · serving {formulation.product.serving_grams:g} g ·
        {len(formulation.items)} ingredients</p>
      <div class="chips">{''.join(f"<span class='chip'>{_esc(c)}</span>" for c in claims) or '<span class="chip muted">no claims</span>'}</div>
      <p class="summary">{_esc(counts_line)}</p>
    </div>
    <div class="recipe-actions">
      <div class="samples">{sample_links}</div>
      <div class="actions">
        <a class="btn" href="/?{base_query}&market={market}&draft={draft_mode}&claims={_esc(claims_text)}&record=1">Issue record</a>
        <a class="btn ghost" href="/?{base_query}&market={market}&draft={draft_mode}&claims={_esc(claims_text)}&fix=1">Find recipe fix</a>
        {nav_extra}
      </div>
    </div>
  </section>
  {_tabs(sample, market, draft_mode, claims_text, token)}
  {draft_note}
  {_market_section(report, market)}
  {_diff_section(report, sample, market, draft_mode, claims_text)}
  {_fix_section(fix, sample, market, draft_mode, claims_text)}
  {record_html}
  <section class="panel api">
    <div class="panel-head"><h2>Use it from an agent</h2><p>The same engine is an MCP server. Point Claude, Cursor or your own orchestrator at it.</p></div>
    <pre>{{"mcpServers": {{"shelfready": {{"command": "python", "args": ["-m", "shelfready", "mcp"]}}}}}}</pre>
  </section>
</main>
<footer class="foot">
  <span>ShelfReady 1.0.0 · MIT · demo data only, not legal advice</span>
  <span><a href="/api/health">/api/health</a> · <a href="/api/samples">/api/samples</a></span>
</footer>
</body>
</html>"""


class Handler(BaseHTTPRequestHandler):
    server_version = "ShelfReady/1.0"

    def log_message(self, fmt: str, *args: Any) -> None:  # quieter server
        import sys

        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    # ------------------------------------------------------------------ #

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("content-type", content_type)
        self.send_header("content-length", str(len(body)))
        self.send_header("cache-control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data: Any, status: int = 200) -> None:
        self._send(status, json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _body(self) -> dict[str, Any]:
        length = int(self.headers.get("content-length") or 0)
        if not length:
            return {}
        if length > 2_000_000:
            raise ValueError("Request body too large (2 MB limit).")
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            try:
                self._send(200, render_page(self.path).encode("utf-8"), "text/html; charset=utf-8")
            except FileNotFoundError as exc:
                self._send(404, f"<h1>Not found</h1><p>{_esc(exc)}</p>".encode("utf-8"), "text/html; charset=utf-8")
            return
        if path.startswith("/static/"):
            name = Path(path).name
            file = STATIC_DIR / name
            if file.exists():
                ctype = {"css": "text/css; charset=utf-8", "js": "application/javascript", "svg": "image/svg+xml"}.get(
                    file.suffix.lstrip("."), "application/octet-stream"
                )
                self._send(200, file.read_bytes(), ctype)
            else:
                self._send(404, b"not found", "text/plain")
            return
        if path.startswith("/demo/") or path.startswith("/presentation/"):
            base = DEMO_DIR if path.startswith("/demo/") else DEMO_DIR.parent / "presentation"
            file = base / Path(path).name
            ctype = DEMO_TYPES.get(file.suffix.lower())
            if ctype and file.exists():
                self._send(200, file.read_bytes(), ctype)
            else:
                self._send(404, b"not found", "text/plain")
            return
        if path == "/.well-known/agent-card.json":
            card = DEMO_DIR.parent / "wellknown" / "agent-card.json"
            if card.exists():
                self._send(200, card.read_bytes(), "application/json")
            else:
                self._send(404, b"not found", "text/plain")
            return
        if path == "/api/health":
            self._json({"ok": True, "version": "1.0.0", "markets": rulepacks.markets(), "offline_capable": True})
            return
        if path == "/api/samples":
            self._json({"samples": api.list_samples()})
            return
        if path == "/api/rulepacks":
            self._json({"rulepacks": [rulepacks.describe(m) for m in rulepacks.markets()]})
            return
        if path.startswith("/record/") and path.endswith(".json"):
            token = path[len("/record/") : -len(".json")]
            record = (_STORE.get(token) or {}).get("record")
            if not record:
                self._json({"error": "record not found or expired"}, 404)
                return
            self._send(
                200,
                json.dumps(record, indent=2).encode("utf-8"),
                "application/json",
            )
            return
        self._send(404, b"not found", "text/plain")

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        try:
            body = self._body()
        except json.JSONDecodeError:
            self._json({"error": "invalid JSON body"}, 400)
            return
        except ValueError as exc:
            self._json({"error": str(exc)}, 413)
            return
        try:
            if path == "/api/check":
                formulation = api.load_sample(body["sample"]) if body.get("sample") else Formulation.from_dict(body["formulation"])
                report = api.check(
                    formulation,
                    body.get("markets"),
                    body.get("drafts"),
                    claims=body.get("claims"),
                )
                self._json(report)
            elif path == "/api/diff":
                formulation = api.load_sample(body["sample"]) if body.get("sample") else Formulation.from_dict(body["formulation"])
                result = api.diff(formulation, body.get("markets"))
                self._json({"markets": result["markets"], "rows": result["rows"]})
            elif path == "/api/reformulate":
                formulation = api.load_sample(body["sample"]) if body.get("sample") else Formulation.from_dict(body["formulation"])
                self._json(api.reformulate(formulation, body.get("goals")))
            elif path == "/api/record":
                formulation = api.load_sample(body["sample"]) if body.get("sample") else Formulation.from_dict(body["formulation"])
                report = api.check(formulation, body.get("markets"), claims=body.get("claims"))
                self._json(api.record(formulation, report, body.get("tool_trace")))
            elif path == "/api/discover":
                self._json(api.discover(str(body.get("need", "")), limit=int(body.get("limit", 3))))
            elif path == "/api/draft":
                formulation = api.load_sample(body["sample"]) if body.get("sample") else Formulation.from_dict(body["formulation"])
                self._json(labels.render_draft(formulation, body.get("market", "eu"), claims=body.get("claims")))
            else:
                self._json({"error": "not found"}, 404)
        except (ValueError, KeyError, FileNotFoundError) as exc:
            self._json({"error": str(exc)}, 400)


def serve(host: str = "127.0.0.1", port: int = 8000) -> int:
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"ShelfReady review desk on http://{host}:{port}  (Ctrl-C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        server.server_close()
    return 0
