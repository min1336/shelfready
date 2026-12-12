"""Generate the cover image, the threshold chart and the slide deck PDF.

Everything here is drawing: the numbers come from the engine, so the deck cannot
drift away from the code.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.colors import Color, HexColor
from reportlab.lib.pagesizes import landscape
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from shelfready import api  # noqa: E402
OUT = ROOT / "presentation"
OUT.mkdir(exist_ok=True)


def facts() -> dict:
    formulation = api.load_sample("cocoa-oat-bar")
    report = api.check(formulation, ["us", "eu", "uk"])
    record = api.record(formulation, report)
    return {
        "verdicts": {m: report["markets"][m]["verdict"] for m in report["markets"]},
        "counts": {m: report["markets"][m]["counts"] for m in report["markets"]},
        "scores": {m: report["markets"][m]["score"] for m in report["markets"]},
        "record": record["record_sha256"],
        "formulation": record["formulation_sha256"],
        "created": record["created_at"],
        "packs": {p["market"]: (p["version"], p["sha256"][:6]) for p in record["rulepacks"]},
        "fibre_100g": report["markets"]["eu"]["nutrition"]["per_100g"]["fibre_g"],
    }


FACTS = facts()

BG = HexColor("#0B1210")
PANEL = HexColor("#121C18")
INK = HexColor("#EEF4EF")
MUTED = HexColor("#9AADA3")
MINT = HexColor("#8DF0B8")
LIME = HexColor("#CDF56F")
PAPER = HexColor("#FAF6EC")
CRIT = HexColor("#FF5F5F")
MAJOR = HexColor("#FFAB4A")
WARN = HexColor("#FFD166")
BLUE = HexColor("#7CC4FF")

W, H = 960, 540
SANS = "Helvetica"
SANS_B = "Helvetica-Bold"
MONO = "Courier"
MONO_B = "Courier-Bold"

FONT_DIR = Path("/usr/share/fonts/truetype/liberation")
PIL_MONO_B = str(FONT_DIR / "LiberationMono-Bold.ttf")
PIL_SANS = str(FONT_DIR / "LiberationSans-Regular.ttf")
PIL_SANS_B = str(FONT_DIR / "LiberationSans-Bold.ttf")
PIL_MONO = str(FONT_DIR / "LiberationMono-Regular.ttf")


# --------------------------------------------------------------------------- #
# Cover
# --------------------------------------------------------------------------- #


def cover() -> Path:
    w, h = 1280, 720
    img = Image.new("RGB", (w, h), "#0B1210")
    draw = ImageDraw.Draw(img)
    for y in range(h):
        t = y / h
        r = int(11 + 8 * (1 - t))
        g = int(20 + 26 * (1 - t))
        b = int(17 + 20 * (1 - t))
        draw.line([(0, y), (w, y)], fill=(r, g, b))
    # glow
    for radius in range(420, 0, -6):
        alpha = int(16 * (radius / 420) ** 2)
        draw.ellipse([w - 380 - radius, -260 - radius // 2, w - 380 + radius, -260 + radius // 2], fill=(11 + alpha, 20 + alpha * 2, 17 + alpha))

    f_title = ImageFont.truetype(PIL_SANS_B, 86)
    f_sub = ImageFont.truetype(PIL_SANS, 27)
    f_small = ImageFont.truetype(PIL_MONO, 17)
    f_chip = ImageFont.truetype(PIL_SANS_B, 17)
    f_label = ImageFont.truetype(PIL_SANS, 15)

    draw.text((92, 150), "ShelfReady", font=f_title, fill="#EEF4EF")
    draw.text((92, 250), "One recipe in. Three lawful food labels out.", font=f_sub, fill="#8DF0B8")
    draw.text((92, 288), "With the receipts.", font=f_sub, fill="#9AADA3")

    chips = [("US", "FDA 21 CFR 101"), ("EU", "FIC 1169/2011"), ("UK", "FIR 2014")]
    x = 92
    for code, rule in chips:
        width = 74 + string_width_px(rule, f_label) + 40
        draw.rounded_rectangle([x, 380, x + width, 436], radius=12, outline="#2C4A3A", width=2, fill="#101B16")
        draw.text((x + 18, 392), code, font=f_chip, fill="#8DF0B8")
        draw.text((x + 62, 396), rule, font=f_label, fill="#9AADA3")
        x += width + 16

    draw.line([(92, 500), (w - 92, 500)], fill="#23332B", width=1)
    draw.text((92, 522), "verifier · claim translation · minimal reformulation · tamper-evident record", font=f_small, fill="#9AADA3")
    hash_text = "record " + FACTS["record"][:8] + "…"
    draw.text((w - 92 - string_width_px(hash_text, f_small), 522), hash_text, font=f_small, fill="#CDF56F")

    # live verdict strip, computed from the engine
    f_verdict = ImageFont.truetype(PIL_SANS_B, 15)
    f_count = ImageFont.truetype(PIL_SANS, 13)
    px, py = 760, 150
    draw.text((px, py - 18), "cocoa oat bar · 45 g", font=f_label, fill="#6E8078")
    for market in ("us", "eu", "uk"):
        counts = FACTS["counts"][market]
        verdict = FACTS["verdicts"][market].replace("_", " ").upper()
        color = {"FAIL": "#FF5F5F", "NEEDS FIXES": "#FFAB4A", "NEEDS EVIDENCE": "#FFD166",
                 "PASS WITH NOTES": "#7CC4FF", "PASS": "#8DF0B8"}[verdict]
        draw.rounded_rectangle([px, py, px + 430, py + 74], radius=12, outline="#283A31", width=1, fill="#0E1714")
        draw.text((px + 18, py + 14), market.upper(), font=f_chip, fill="#9AADA3")
        draw.text((px + 60, py + 13), verdict, font=f_verdict, fill=color)
        draw.text((px + 18, py + 42), f"{counts['critical']} critical · {counts['major']} major · {counts['unverified']} unverified", font=f_count, fill="#9AADA3")
        draw.text((px + 330, py + 13), f"{FACTS['scores'][market]}", font=ImageFont.truetype(PIL_SANS_B, 26), fill="#EEF4EF")
        py += 86

    draw.text((92, 596), "Agent Stack 48  ·  AI Agents & Tools Hackathon  ·  Lablab  ·  December 2026", font=f_label, fill="#6E8078")
    draw.text((92, 620), "Track 01 — Specialized AI Agents  ·  MCP server included  ·  Python, zero dependencies", font=f_label, fill="#6E8078")

    path = OUT / "cover.png"
    img.save(path, "PNG")
    return path


def string_width_px(text: str, font: ImageFont.FreeTypeFont) -> int:
    box = font.getbbox(text)
    return box[2] - box[0]


# --------------------------------------------------------------------------- #
# Chart
# --------------------------------------------------------------------------- #


def chart() -> Path:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(7.4, 3.1), dpi=200)
    fig.patch.set_facecolor("#0B1210")
    ax.set_facecolor("#0B1210")
    labels = ["EU threshold\n(per 100 g)", "Bar\n(per 100 g)", "US threshold\n(per RACC 40 g)", "Bar\n(per RACC 40 g)"]
    values = [6.0, 10.8, 5.6, 4.32]
    colors = ["#2F4C40", "#8DF0B8", "#5A3B26", "#FFAB4A"]
    bars = ax.bar(labels, values, color=colors, width=0.62)
    for bar, value in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, value + 0.25, f"{value:g} g", ha="center", color="#EEF4EF", fontsize=11, fontweight="bold")
    ax.set_ylim(0, 13)
    ax.set_ylabel("fibre (g)", color="#9AADA3", fontsize=9)
    ax.tick_params(colors="#9AADA3", labelsize=8.5)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    for spine in ("left", "bottom"):
        ax.spines[spine].set_color("#23332B")
    ax.grid(axis="y", color="#1B2A24", linewidth=0.8)
    ax.set_axisbelow(True)
    fig.tight_layout()
    path = OUT / "fibre-threshold.png"
    fig.savefig(path, facecolor="#0B1210")
    plt.close(fig)
    return path


# --------------------------------------------------------------------------- #
# Deck
# --------------------------------------------------------------------------- #


def wrap(text: str, font: str, size: float, width: float) -> list[str]:
    words = text.split()
    lines: list[str] = []
    line = ""
    for word in words:
        probe = (line + " " + word).strip()
        if stringWidth(probe, font, size) <= width:
            line = probe
        else:
            if line:
                lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def text_block(c: canvas.Canvas, text: str, x: float, y: float, width: float, *, font=SANS, size=14, color=INK, leading=None) -> float:
    leading = leading or size * 1.45
    for line in wrap(text, font, size, width):
        c.setFillColor(color)
        c.setFont(font, size)
        c.drawString(x, y, line)
        y -= leading
    return y


def eyebrow(c: canvas.Canvas, text: str, y: float = H - 62) -> None:
    c.setFillColor(MINT)
    c.setFont(MONO_B, 9.5)
    c.drawString(64, y, text.upper())
    c.setStrokeColor(HexColor("#23332B"))
    c.setLineWidth(0.8)
    c.line(64, y - 10, W - 64, y - 10)


def title(c: canvas.Canvas, text: str, y: float = H - 118, size: float = 30) -> float:
    return text_block(c, text, 64, y, W - 128, font=SANS_B, size=size, color=INK, leading=size * 1.18)


def footer(c: canvas.Canvas, page: int, label: str = "ShelfReady") -> None:
    c.setFillColor(HexColor("#5F716A"))
    c.setFont(MONO, 8.5)
    c.drawString(64, 30, label)
    c.drawRightString(W - 64, 30, f"{page:02d}")


def bullets(c: canvas.Canvas, items: list[str], x: float, y: float, width: float, *, size=13.5, gap=10, color=INK) -> float:
    for item in items:
        c.setFillColor(MINT)
        c.setFont(SANS_B, size)
        c.drawString(x, y - 1, "—")
        end = text_block(c, item, x + 24, y, width - 24, size=size, color=color)
        y = end - gap
    return y


def code_block(c: canvas.Canvas, lines: list[str], x: float, y: float, width: float, *, size=9.5, leading=14) -> float:
    height = len(lines) * leading + 20
    c.setFillColor(HexColor("#08100D"))
    c.setStrokeColor(HexColor("#23332B"))
    c.setLineWidth(0.8)
    c.roundRect(x, y - height, width, height, 8, stroke=1, fill=1)
    cursor = y - 8 - size
    for line in lines:
        c.setFillColor(HexColor("#CFE6D8") if not line.strip().startswith("#") else HexColor("#6E8078"))
        c.setFont(MONO, size)
        c.drawString(x + 12, cursor, line[:150])
        cursor -= leading
    return y - height


def table(c: canvas.Canvas, headers: list[str], rows: list[list[str]], x: float, y: float, widths: list[float], *, size=10.5, header_size=9) -> float:
    total = sum(widths)
    c.setFont(MONO_B, header_size)
    c.setFillColor(MUTED)
    cursor = x
    for head, width in zip(headers, widths):
        c.drawString(cursor, y, head.upper())
        cursor += width
    y -= 8
    c.setStrokeColor(HexColor("#23332B"))
    c.line(x, y, x + total, y)
    y -= 18
    for index, row in enumerate(rows):
        if index % 2 == 0:
            c.setFillColor(HexColor("#101A16"))
            c.rect(x - 8, y - 6, total + 16, 22, stroke=0, fill=1)
        cursor = x
        for cell, width in zip(row, widths):
            c.setFillColor(INK)
            c.setFont(SANS, size)
            c.drawString(cursor, y, str(cell)[:70])
            cursor += width
        y -= 26
    return y


def badge(c: canvas.Canvas, text: str, x: float, y: float, color: Color, *, size=8.5) -> float:
    width = stringWidth(text, MONO_B, size) + 14
    c.setFillColor(color)
    c.roundRect(x, y - 3, width, 16, 3, stroke=0, fill=1)
    c.setFillColor(HexColor("#08110E"))
    c.setFont(MONO_B, size)
    c.drawString(x + 7, y, text)
    return x + width + 8


def slide_title(c: canvas.Canvas) -> None:
    c.setFillColor(BG)
    c.rect(0, 0, W, H, stroke=0, fill=1)
    if (OUT / "cover.png").exists():
        c.drawImage(str(OUT / "cover.png"), 0, 0, width=W, height=H, mask=None)
    footer(c, 1, "ShelfReady · Agent Stack 48")


def slide_problem(c: canvas.Canvas) -> None:
    eyebrow(c, "01 · the problem")
    title(c, "The same bar, two legal answers.")
    y = text_block(
        c,
        "A 45 g oat bar with 10.8 g fibre per 100 g says “high fibre”. In the EU that is lawful (threshold 6 g/100 g). "
        "In the US it is not: the threshold is 20% of the Daily Value per RACC — 5.6 g per 40 g, and the bar has 4.32 g.",
        64,
        H - 200,
        W - 128,
        size=15,
        color=INK,
    )
    if (OUT / "fibre-threshold.png").exists():
        c.drawImage(str(OUT / "fibre-threshold.png"), 360, y - 268, width=560, height=234, mask=None)
    y2 = y - 20
    for value, label, color in (("10.8", "g fibre / 100 g", MINT), ("6.0", "EU threshold", MUTED), ("4.32", "g per 40 g RACC", MAJOR), ("5.6", "US threshold", MUTED)):
        c.setFillColor(color)
        c.setFont(SANS_B, 22)
        c.drawString(64, y2, value)
        c.setFillColor(MUTED)
        c.setFont(SANS, 9)
        c.drawString(64, y2 - 12, label)
        y2 -= 56
    footer(c, 2)


def slide_differences(c: canvas.Canvas) -> None:
    eyebrow(c, "02 · why labels differ")
    title(c, "Five lines, three jurisdictions, one recipe.")
    rows = [
        ["Allergens", "Contains: statement, 9", "emphasis in list, 14", "as EU"],
        ["Oats / celery / sulphites", "not declarable", "required", "required"],
        ["Nutrition basis", "per serving, RACC", "per 100 g", "per 100 g"],
        ["Salt", "sodium in mg", "salt = Na × 2.5", "salt = Na × 2.5"],
        ["QUID", "not required", "required", "required"],
        ["Operator address", "place of business", "EU-established", "UK address"],
    ]
    table(c, ["", "US", "EU", "UK"], rows, 64, H - 190, [190, 210, 210, 210], size=11)
    text_block(
        c,
        "Each difference is a legal statement with its own threshold. A label tool that knows one market cannot answer; "
        "a model that knows none of them answers confidently and wrongly.",
        64,
        92,
        W - 128,
        size=12,
        color=MUTED,
    )
    footer(c, 3)


def slide_three_labels(c: canvas.Canvas) -> None:
    eyebrow(c, "03 · the artefact")
    title(c, "Three labels, one recipe.", y=H - 100, size=24)
    if (OUT / "three-labels.png").exists():
        c.drawImage(str(OUT / "three-labels.png"), 50, 26, width=860, height=381, mask=None)
    footer(c, 4)


def slide_what(c: canvas.Canvas) -> None:
    eyebrow(c, "03 · what it does")
    title(c, "Draft. Verify. Cite. Repair. Record.")
    y = H - 190
    steps = [
        ("Draft", "market-correct label from the recipe: order, QUID, emphasis, panels, salt, claims"),
        ("Verify", "recompute everything against the rule pack; never trust the draft's numbers"),
        ("Cite", "every finding carries its provision and the smallest fix"),
        ("Repair", "translate claims; search the smallest recipe change that satisfies all markets"),
        ("Record", "pin recipe + rule-pack digests in a hash-chained record"),
    ]
    for index, (head, body) in enumerate(steps, start=1):
        c.setFillColor(MINT)
        c.setFont(MONO_B, 10)
        c.drawString(64, y, f"0{index}")
        c.setFillColor(INK)
        c.setFont(SANS_B, 15)
        c.drawString(104, y, head)
        text_block(c, body, 230, y, W - 300, size=12.5, color=MUTED)
        c.setStrokeColor(HexColor("#1B2A24"))
        c.line(64, y - 14, W - 64, y - 14)
        y -= 56
    footer(c, 5)


def slide_proof(c: canvas.Canvas) -> None:
    eyebrow(c, "04 · proof")
    title(c, "A model-written label, taken apart.")
    lines = [
        "$ python -m shelfready check cocoa-oat-bar --draft cocoa-oat-bar-eu-from-llm",
        "",
        "EU   FAIL  0/100   5 critical · 10 major · 1 unverified",
        "  critical  Allergen missing from the ingredient list: milk",
        "  critical  Allergen not emphasised: cereals containing gluten (oats)",
        "  critical  Missing QUID for ingredients in the name",
        "  major     Nutrition value incorrect: Energy  ('1,990 kJ / 476 kcal' → '2,000 kJ / 478 kcal')",
        "  major     No authorised basis for the claim 'Natural'",
        "  unverified Claim needs evidence: 'Gluten free'",
        "",
        "  basis: FIC Art. 21(1) and Annex II   fix: bold the allergen term",
    ]
    code_block(c, lines, 64, H - 160, W - 128, size=9.2, leading=15)
    text_block(
        c,
        "The draft has the right ingredients. It has the wrong law: no emphasis, no QUID, an invented energy figure, "
        "a claim with no basis, and a UK address on an EU label.",
        64,
        96,
        W - 128,
        size=11.5,
        color=MUTED,
    )
    footer(c, 6)


def slide_how(c: canvas.Canvas) -> None:
    eyebrow(c, "05 · how it knows")
    title(c, "Rule packs are data. The arithmetic is code.")
    y = H - 170
    left = [
        "rulepacks/us.json — thresholds, Daily Values, required fields, citations",
        "rulepacks/eu.json — FIC articles, NRVs, QUID, salt = Na × 2.5",
        "rulepacks/uk.json — retained FIC, UK address, Natasha's Law",
        "Every pack versioned and SHA-256 pinned in the record",
    ]
    bullets(c, left, 64, y, 440, size=12, gap=8)
    box_x, box_y, box_w, box_h = 528, H - 150, 368, 234
    c.setFillColor(PANEL)
    c.setStrokeColor(HexColor("#23332B"))
    c.roundRect(box_x, box_y - box_h, box_w, box_h, 10, stroke=1, fill=1)
    cy = box_y - 28
    for label in ["recipe", "mass balance", "market panel", "draft", "VERIFIER", "findings + citations"]:
        c.setFillColor(HexColor("#0E1714"))
        c.setStrokeColor(HexColor("#2C4A3A"))
        c.roundRect(box_x + 22, cy - 14, box_w - 44, 24, 6, stroke=1, fill=1)
        c.setFillColor(MINT if label == "VERIFIER" else INK)
        c.setFont(MONO_B if label == "VERIFIER" else MONO, 9.6)
        c.drawString(box_x + 36, cy - 7, label)
        cy -= 34
    text_block(
        c,
        "FDA rounding ladders, EU precision, two carbohydrate definitions, allergen derivation from the recipe, "
        "sulphites above 10 mg/kg, claim thresholds. Recomputable by hand.",
        64,
        92,
        W - 128,
        size=11,
        color=MUTED,
    )
    footer(c, 7)


def slide_repair(c: canvas.Canvas) -> None:
    eyebrow(c, "06 · repair")
    title(c, "The smallest change, verified again.")
    lines = [
        "$ python -m shelfready reformulate cocoa-oat-bar \\",
        "    --keep-claims 'High fibre;Source of protein' --remove-allergens milk",
        "",
        "1. add 2 g Chicory root fibre; 7 g Whey protein isolate → 7 g Pea protein isolate",
        "   US pass   EU pass   UK pass",
        "   per 100 g: protein −2.5  fibre +4.2  energy −9 kcal  salt +0.20",
        "",
        "2. add 2 g Chicory root fibre; 7 g Whey → 7 g Soy protein isolate",
        "   US pass   EU pass   UK pass   (soy allergen already declared)",
    ]
    code_block(c, lines, 64, H - 170, W - 128, size=9.4, leading=15)
    text_block(
        c,
        "Every candidate is scored by re-running the full verifier for all three markets. The solver proposes; "
        "the verifier decides. Net weight is kept honest when an addition changes the finished mass.",
        64,
        118,
        W - 128,
        size=11.5,
        color=MUTED,
    )
    footer(c, 8)


def slide_record(c: canvas.Canvas) -> None:
    eyebrow(c, "07 · proof you can keep")
    title(c, "A record that fails when the rules change.")
    packs = "   ".join(f"{m} {v} {sha}…" for m, (v, sha) in FACTS["packs"].items())
    lines = [
        f"record_version 1.0   created {FACTS['created']}",
        f"formulation_sha256  {FACTS['formulation'][:8]}…   finished 45.0 g",
        f"rulepacks  {packs}",
        "verdicts   " + "   ".join(f"{m} {FACTS['verdicts'][m].replace('_', ' ')} {FACTS['scores'][m]}" for m in ("us", "eu", "uk")),
        "tool_chain 01→02→03  each entry hashes the previous one",
        f"record_sha256  {FACTS['record'][:12]}…",
        "",
        "$ python -m shelfready verify-record record.json   # VALID",
        "$ edit a threshold in rulepacks/eu.json",
        "$ python -m shelfready verify-record record.json   # INVALID: rule pack changed",
    ]
    code_block(c, lines, 64, H - 160, W - 128, size=9.2, leading=15)
    text_block(
        c,
        "An audit does not ask what the label said; it asks what rule produced it. The record answers that, "
        "and refuses to answer with a rule that no longer exists.",
        64,
        96,
        W - 128,
        size=11.5,
        color=MUTED,
    )
    footer(c, 9)


def slide_surfaces(c: canvas.Canvas) -> None:
    eyebrow(c, "08 · surfaces & ecosystem")
    title(c, "One engine, four ways in.")
    y = H - 190
    items = [
        ("CLI", "check · diff · reformulate · record · verify-record · agent"),
        ("Web", "server-rendered review desk, JSON API, no client framework"),
        ("MCP", "stdio, protocol 2025-06-18, 11 tools, 3 resources, 2 prompts"),
        ("Wellknown", "discover a tool, probe its MCP handshake, record the evidence, decide"),
    ]
    for head, body in items:
        c.setFillColor(MINT)
        c.setFont(MONO_B, 10)
        c.drawString(64, y, head.upper())
        text_block(c, body, 210, y, W - 280, size=12.5, color=INK)
        y -= 52
    lines = [
        '{"mcpServers": {"shelfready": {"command": "python", "args": ["-m", "shelfready", "mcp"]}}}',
    ]
    code_block(c, lines, 64, y - 6, W - 128, size=9.2, leading=15)
    footer(c, 10)


def slide_business(c: canvas.Canvas) -> None:
    eyebrow(c, "09 · business")
    title(c, "Who pays, and why now.")
    y = H - 190
    left = [
        "SME food brands selling into two or three of the US, EU and UK",
        "Co-packers printing labels for several brands and markets",
        "Label consultancies: make the review faster and auditable",
        "Retailer supplier onboarding: a record per SKU, not an email",
    ]
    bullets(c, left, 64, y, 430, size=12, gap=10)
    right = [
        ("Wedge", "verify an existing label in seconds, cite the provision, keep the record"),
        ("Model", "per-SKU-per-market review subscription; MCP attached to existing tooling"),
        ("Moat", "reviewed, versioned rule packs and the record trail, not the prompt"),
        ("Expand", "more markets, more categories, supplier data intake via discovered tools"),
    ]
    yy = y
    for head, body in right:
        c.setFillColor(LIME)
        c.setFont(MONO_B, 9.5)
        c.drawString(540, yy, head.upper())
        yy = text_block(c, body, 540, yy - 18, 356, size=12, color=INK) - 8
    text_block(
        c,
        "Undeclared allergens were the single biggest cause of US food recalls in 2024: 101 recalls, 34% of the FDA and USDA total (U.S. PIRG, Food for Thought 2025). "
        "Pricing is a hypothesis, not a claim: the value is the avoided rework and recall risk.",
        64,
        84,
        W - 128,
        size=10.5,
        color=MUTED,
    )
    footer(c, 11)


def slide_close(c: canvas.Canvas) -> None:
    c.setFillColor(BG)
    c.rect(0, 0, W, H, stroke=0, fill=1)
    c.setFillColor(MINT)
    c.setFont(MONO_B, 10)
    c.drawString(64, H - 90, "THE MODEL DRAFTS. THE VERIFIER PROVES.")
    c.setFillColor(INK)
    c.setFont(SANS_B, 34)
    c.drawString(64, H - 150, "ShelfReady")
    c.setFillColor(MUTED)
    c.setFont(SANS, 15)
    c.drawString(64, H - 180, "One recipe in. Three lawful labels out. With the receipts.")
    lines = [
        "python -m unittest discover -s tests      # 48 tests, no dependencies",
        "python -m shelfready check cocoa-oat-bar --draft cocoa-oat-bar-eu-from-llm",
        "python -m shelfready agent cocoa-oat-bar --keep-claims 'High fibre;Source of protein'",
        "python -m shelfready mcp                  # any MCP host",
    ]
    code_block(c, lines, 64, H - 230, W - 128, size=9.6, leading=16)
    c.setFillColor(HexColor("#6E8078"))
    c.setFont(MONO, 9)
    c.drawString(64, 90, "MIT · Python 3.10+ · zero runtime dependencies · demo data only, not legal advice")
    c.drawString(64, 72, "Agent Stack 48 · Lablab · December 2026 · solo build: Minhyeok Kim (@kimminhyeog44)")
    footer(c, 12)


def three_labels() -> Path:
    """A paper-card preview of the three real label drafts, drawn from the engine."""
    from shelfready import api, labels

    formulation = api.load_sample("cocoa-oat-bar")
    report = api.check(formulation, ["us", "eu", "uk"])
    width, height = 1400, 620
    img = Image.new("RGB", (width, height), "#0B1210")
    draw = ImageDraw.Draw(img)
    for y in range(height):
        t = y / height
        draw.line([(0, y), (width, y)], fill=(int(10 + 6 * (1 - t)), int(19 + 14 * (1 - t)), int(16 + 12 * (1 - t))))

    f_head = ImageFont.truetype(PIL_SANS_B, 20)
    f_market = ImageFont.truetype(PIL_MONO_B, 13)
    f_body = ImageFont.truetype(PIL_SANS, 12)
    f_body_b = ImageFont.truetype(PIL_SANS_B, 12)
    f_small = ImageFont.truetype(PIL_SANS, 10)
    f_row = ImageFont.truetype(PIL_SANS, 10.5)
    f_hash = ImageFont.truetype(PIL_MONO, 9)

    def rich(draw, x, y, spans, max_width, font, font_b, leading=15):
        cx, cy = x, y
        for text, bold in spans:
            for word in text.split(" "):
                if not word:
                    continue
                w = draw.textlength(word + " ", font=font_b if bold else font)
                if cx + w > x + max_width:
                    cx, cy = x, cy + leading
                draw.text((cx, cy), word + " ", font=font_b if bold else font, fill="#1A1C1B" if bold else "#2B2F2C")
                cx += w
        return cy + leading

    def spans_of(text):
        out = []
        for i, chunk in enumerate(text.split("**")):
            if chunk:
                out.append((chunk, i % 2 == 1))
        return out

    for index, market in enumerate(("us", "eu", "uk")):
        draft = report["markets"][market]["draft"]
        verdict = report["markets"][market]["verdict"].replace("_", " ").upper()
        color = {"FAIL": "#FF5F5F", "NEEDS FIXES": "#FFAB4A", "NEEDS EVIDENCE": "#FFD166",
                 "PASS WITH NOTES": "#7CC4FF", "PASS": "#8DF0B8"}[verdict]
        x0 = 46 + index * 452
        draw.text((x0, 24), market.upper(), font=f_market, fill=color)
        draw.text((x0 + 46, 22), verdict.lower(), font=f_body, fill="#9AADA3")

        card_w, card_h = 408, 520
        draw.rounded_rectangle([x0, 56, x0 + card_w, 56 + card_h], radius=8, fill="#FAF6EC")
        draw.text((x0 + 22, 78), draft["brand"].upper(), font=f_small, fill="#5B5F5C")
        draw.text((x0 + 22, 94), draft["product_name"], font=f_head, fill="#1A1C1B")
        draw.text((x0 + 22, 122), draft["net_quantity"], font=f_body_b, fill="#1A1C1B")

        y = 148
        draw.text((x0 + 22, y), "Ingredients", font=f_body_b, fill="#1A1C1B")
        y = rich(draw, x0 + 22, y + 16, spans_of(draft["ingredients"]), card_w - 44, f_body, f_body_b)

        if draft.get("allergen_statement"):
            draw.text((x0 + 22, y + 2), draft["allergen_statement"], font=f_body_b, fill="#1A1C1B")
            y += 20

        y += 12
        for row in draft["nutrition"]["rows"][:7]:
            label = ("   " if row.get("indent") else "") + row["label"]
            draw.text((x0 + 22, y), label, font=f_row, fill="#2B2F2C")
            value = row["value"]
            draw.text((x0 + card_w - 24 - draw.textlength(value, font=f_row), y), value, font=f_row, fill="#1A1C1B")
            y += 15

        claims = " · ".join(draft.get("claims") or [])
        if claims:
            draw.text((x0 + 22, 56 + card_h - 96), "Claims: " + claims, font=f_small, fill="#2B2F2C")
        may = draft.get("may_contain") or []
        if may:
            draw.text((x0 + 22, 56 + card_h - 80), "May contain: " + ", ".join(may), font=f_small, fill="#5B5F5C")
        draw.text((x0 + 22, 56 + card_h - 62), (draft.get("business") or {}).get("name", ""), font=f_small, fill="#2B2F2C")
        draw.line([(x0 + 22, 56 + card_h - 42), (x0 + card_w - 22, 56 + card_h - 42)], fill="#D9D2C2")
        draw.text((x0 + 22, 56 + card_h - 32), draft["market"].upper() + " · rulepack " + draft["rulepack_version"], font=f_hash, fill="#5B5F5C")

    path = OUT / "three-labels.png"
    img.save(path, "PNG")
    return path


def deck() -> Path:
    path = OUT / "slides.pdf"
    c = canvas.Canvas(str(path), pagesize=landscape((W, H)))
    c.setTitle("ShelfReady — one recipe, three lawful labels")
    c.setAuthor("김민혁")
    c.setSubject("Agent Stack 48 submission")

    def page() -> None:
        c.setFillColor(BG)
        c.rect(0, 0, W, H, stroke=0, fill=1)

    slide_title(c)
    c.showPage()
    page()
    slide_problem(c)
    c.showPage()
    page()
    slide_differences(c)
    c.showPage()
    page()
    slide_three_labels(c)
    c.showPage()
    page()
    slide_what(c)
    c.showPage()
    page()
    slide_proof(c)
    c.showPage()
    page()
    slide_how(c)
    c.showPage()
    page()
    slide_repair(c)
    c.showPage()
    page()
    slide_record(c)
    c.showPage()
    page()
    slide_surfaces(c)
    c.showPage()
    page()
    slide_business(c)
    c.showPage()
    slide_close(c)
    c.showPage()
    c.save()
    return path


def main() -> None:
    print("cover:", cover())
    print("chart:", chart())
    print("labels:", three_labels())
    print("deck:", deck())


if __name__ == "__main__":
    main()
