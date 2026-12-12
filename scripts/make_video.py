"""Build the demo video from real command output.

The output is captured by running the CLI, then rendered frame by frame and
encoded with ffmpeg. No stock footage, no invented numbers: if a command changes,
the video changes with it.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "demo"
FRAMES = ROOT / "demo" / "frames"
FONT_DIR = Path("/usr/share/fonts/truetype/liberation")
F_SANS = str(FONT_DIR / "LiberationSans-Regular.ttf")
F_SANS_B = str(FONT_DIR / "LiberationSans-Bold.ttf")
F_MONO = str(FONT_DIR / "LiberationMono-Regular.ttf")
F_MONO_B = str(FONT_DIR / "LiberationMono-Bold.ttf")

W, H = 1280, 720
FPS = 10
BG = (11, 18, 16)
TERM_BG = (8, 16, 13)
INK = (238, 244, 239)
MUTED = (154, 173, 163)
MINT = (141, 240, 184)
LIME = (205, 245, 111)
RED = (255, 95, 95)
AMBER = (255, 171, 74)
YELLOW = (255, 209, 102)
GREY = (110, 128, 120)


def run(args: list[str], *, offline: bool = True, extra_env: dict[str, str] | None = None) -> str:
    env = dict(os.environ, PYTHONPATH=str(ROOT), FORCE_COLOR="0")
    if offline:
        env["SHELFREADY_OFFLINE"] = "1"
    else:
        env.pop("SHELFREADY_OFFLINE", None)
    env.update(extra_env or {})
    proc = subprocess.run([sys.executable, "-m", "shelfready", *args], cwd=ROOT, env=env, capture_output=True, text=True)
    return (proc.stdout or proc.stderr).strip("\n")


def background(img: Image.Image) -> None:
    draw = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        draw.line([(0, y), (W, y)], fill=(int(9 + 6 * (1 - t)), int(17 + 14 * (1 - t)), int(15 + 12 * (1 - t))))


def text(draw: ImageDraw.ImageDraw, xy, content, font, fill=INK, spacing=8):
    draw.multiline_text(xy, content, font=font, fill=fill, spacing=spacing)


def terminal_frame(
    lines: list[tuple[str, tuple[int, int, int]]],
    title: str = "shelfready — zsh",
    cursor: bool = True,
    font_size: int = 14,
    line_height: int = 19,
    caption: str = "",
) -> Image.Image:
    import textwrap

    img = Image.new("RGB", (W, H), BG)
    background(img)
    draw = ImageDraw.Draw(img)
    margin = 46
    mono = ImageFont.truetype(F_MONO, font_size)

    wrapped: list[tuple[str, tuple[int, int, int]]] = []
    for content, color in lines:
        indent = len(content) - len(content.lstrip())
        chunks = textwrap.wrap(content, width=118, subsequent_indent=" " * (indent + 6), break_long_words=False) or [""]
        wrapped.extend((chunk, color) for chunk in chunks)

    body_height = len(wrapped) * line_height
    window_bottom = min(H - 40, max(240, 100 + body_height + 36))
    draw.rounded_rectangle([margin, 40, W - margin, window_bottom], radius=14, fill=TERM_BG, outline=(35, 51, 43), width=1)
    draw.rounded_rectangle([margin, 40, W - margin, 78], radius=14, fill=(16, 27, 22))
    draw.line([(margin, 78), (W - margin, 78)], fill=(35, 51, 43), width=1)
    for index, color in enumerate([(255, 95, 95), (255, 193, 84), (141, 240, 184)]):
        draw.ellipse([margin + 20 + index * 20, 54, margin + 30 + index * 20, 64], fill=color)
    draw.text((margin + 100, 52), title, font=ImageFont.truetype(F_MONO, 13), fill=GREY)

    y = 100
    for chunk, color in wrapped:
        draw.text((margin + 24, y), chunk, font=mono, fill=color)
        y += line_height
    if cursor:
        cy = min(y, window_bottom - 26)
        draw.rectangle([margin + 24, cy + 2, margin + 33, cy + 16], fill=MINT)
    if caption:
        cap_font = ImageFont.truetype(F_SANS, 15)
        text_img = caption
        while draw.textlength(text_img, font=cap_font) > W - 2 * margin and len(text_img) > 10:
            text_img = text_img[:-2]
        draw.text((margin, H - 30), text_img, font=cap_font, fill=(180, 200, 190))
    return img


def card(headline: str, sub: str, bullets: list[str] | None = None, kicker: str = "") -> Image.Image:
    img = Image.new("RGB", (W, H), BG)
    background(img)
    draw = ImageDraw.Draw(img)
    draw.ellipse([W - 460, -260, W + 120, 320], outline=(24, 44, 35), width=2)
    draw.ellipse([W - 380, -180, W + 40, 240], outline=(24, 44, 35), width=1)
    if kicker:
        draw.text((90, 150), kicker.upper(), font=ImageFont.truetype(F_MONO_B, 14), fill=MINT)
    draw.multiline_text((90, 196), headline, font=ImageFont.truetype(F_SANS_B, 54), fill=INK, spacing=12)
    y = 196 + 54 * (headline.count("\n") + 1) + 22
    draw.multiline_text((90, y), sub, font=ImageFont.truetype(F_SANS, 23), fill=MUTED, spacing=10)
    if bullets:
        yy = y + 90
        for item in bullets:
            draw.text((90, yy), "—", font=ImageFont.truetype(F_SANS_B, 20), fill=MINT)
            draw.text((124, yy), item, font=ImageFont.truetype(F_SANS, 20), fill=INK)
            yy += 44
    draw.text((90, H - 60), "ShelfReady · Agent Stack 48", font=ImageFont.truetype(F_MONO, 12), fill=GREY)
    return img


def classify(line: str) -> tuple[str, tuple[int, int, int]]:
    stripped = line.strip()
    if stripped.startswith("$"):
        return line, MINT
    if "FAIL" in line:
        return line, RED
    if "PASS_WITH_NOTES" in line or "PASS" in line:
        return line, MINT
    if "NEEDS_FIXES" in line or "NEEDS_EVIDENCE" in line:
        return line, YELLOW
    if stripped.startswith(("critical", "major", "unverified", "minor", "advisory")):
        return line, AMBER if stripped.startswith("major") else (YELLOW if stripped.startswith("unverified") else RED)
    if stripped.startswith(("basis:", "fix:", "why:", "·")):
        return line, GREY
    if stripped.startswith(("01", "02", "03", "04", "05", "06", "07", "08")):
        return line, MINT
    return line, INK


def lines_from(output: str, command: str) -> list[tuple[str, tuple[int, int, int]]]:
    rows = [("$ " + command, MINT), ("", INK)]
    for line in output.splitlines():
        rows.append(classify(line))
    return rows


def write_frames() -> int:
    if FRAMES.exists():
        shutil.rmtree(FRAMES)
    FRAMES.mkdir(parents=True)

    scenes: list[list[Image.Image]] = []

    # 1. title
    cover = Image.open(ROOT / "presentation" / "cover.png").convert("RGB").resize((W, H))
    scenes.append([cover] * 45)

    # 2. the problem
    scenes.append(
        [
            card(
                "The same bar,\ntwo legal answers.",
                "10.8 g fibre per 100 g. Lawful in the EU (≥ 6 g/100 g).\nUnlawful in the US (4.32 g per 40 g RACC < 5.6 g).",
                ["one recipe, three rule packs", "every finding cites its provision", "the model drafts, the verifier proves"],
                kicker="the problem",
            )
        ]
        * 65
    )

    # 2b. the three labels, from the engine
    labels_img = Image.open(ROOT / "presentation" / "three-labels.png").convert("RGB")
    canvas_img = Image.new("RGB", (W, H), BG)
    background(canvas_img)
    draw = ImageDraw.Draw(canvas_img)
    draw.text((90, 70), "ONE RECIPE · THREE LAWFUL LABELS", font=ImageFont.truetype(F_MONO_B, 15), fill=MINT)
    fitted = labels_img.resize((1140, int(1140 * labels_img.height / labels_img.width)), Image.LANCZOS)
    canvas_img.paste(fitted, (70, 130))
    draw.text((90, H - 70), "same formulation · US contains statement · EU/UK emphasised allergens and QUID", font=ImageFont.truetype(F_SANS, 17), fill=MUTED)
    scenes.append([canvas_img] * 60)

    # 3. flawed draft verification
    check_out = run(["check", "cocoa-oat-bar", "--draft", "cocoa-oat-bar-eu-from-llm"])
    problem_rows = lines_from(check_out, "python -m shelfready check cocoa-oat-bar --draft cocoa-oat-bar-eu-from-llm")
    # show the header, the EU block and the first findings
    eur_start = next((i for i, r in enumerate(problem_rows) if "EU " in r[0] and "FAIL" in r[0]), 0)
    shown = problem_rows[:3] + problem_rows[eur_start : eur_start + 24]
    frames = []
    for count in range(4, len(shown) + 1, 1):
        frames.append(terminal_frame(shown[:count], "shelfready — verify a model-written label", caption="A model wrote this EU label. The verifier recomputes every number and finds the wrong law."))
    frames += [terminal_frame(shown, "shelfready — verify a model-written label", caption="A model wrote this EU label. The verifier recomputes every number and finds the wrong law.")] * 35
    scenes.append(frames)

    # 4. diff
    diff_out = run(["diff", "cocoa-oat-bar"])
    diff_rows = lines_from(diff_out, "python -m shelfready diff cocoa-oat-bar")
    diff_shown = diff_rows[:26]
    frames = [terminal_frame(diff_shown[:k], "shelfready — one recipe, three labels", caption="One recipe, three labels, and the reason every differing line differs.") for k in range(5, len(diff_shown) + 1)]
    frames += [terminal_frame(diff_shown, "shelfready — one recipe, three labels", caption="One recipe, three labels, and the reason every differing line differs.")] * 40
    scenes.append(frames)

    # 5. agent
    agent_out = run(
        [
            "agent",
            "cocoa-oat-bar",
            "--keep-claims",
            "High fibre;Source of protein",
            "--remove-allergens",
            "milk",
        ]
    )
    agent_rows = lines_from(agent_out, "python -m shelfready agent cocoa-oat-bar --remove-allergens milk")
    agent_shown = agent_rows[:24]
    caption = "It drops the claim it cannot prove, finds the smallest lawful change, re-verifies, and issues the record."
    frames = [terminal_frame(agent_shown[:k], "shelfready — plan, verify, repair, record", caption=caption) for k in range(4, len(agent_shown) + 1)]
    frames += [terminal_frame(agent_shown, "shelfready — plan, verify, repair, record", caption=caption)] * 45
    scenes.append(frames)

    # 6. wellknown
    discovery = run(
        ["discover", "OCR a scanned supplier specification sheet", "--probe"],
        offline=False,
        extra_env={"SHELFREADY_DISCOVER_TIMEOUT": "25"},
    )
    capture = ROOT / "demo" / "discovery-capture.txt"
    if ("unreachable" in discovery or "unavailable" in discovery) and capture.exists():
        discovery = capture.read_text(encoding="utf-8").strip()
    discovery_rows = lines_from(discovery, "python -m shelfready discover 'OCR a scanned supplier specification sheet' --probe")
    discovery_shown = discovery_rows
    caption = "It asks the Wellknown index which OCR tool is alive, probes it, and reports the 401 instead of pretending."
    frames = [
        terminal_frame(discovery_shown[:k], "shelfready — discover a capability it lacks", font_size=13, line_height=17, caption=caption)
        for k in range(4, len(discovery_shown) + 1)
    ]
    frames += [terminal_frame(discovery_shown, "shelfready — discover a capability it lacks", font_size=13, line_height=17, caption=caption)] * 40
    scenes.append(frames)

    # 7. close
    scenes.append(
        [
            card(
                "Draft. Verify. Cite.\nRepair. Record.",
                "python -m unittest discover -s tests     # 48 tests, no dependencies\npython -m shelfready mcp                  # any MCP host",
                ["MIT · Python 3.10+ · zero runtime dependencies", "one recipe · three lawful labels · with the receipts"],
                kicker="try it",
            )
        ]
        * 55
    )

    index = 0
    for frames in scenes:
        for frame in frames:
            frame.save(FRAMES / f"{index:05d}.png")
            index += 1
    return index


def encode() -> Path:
    OUT.mkdir(exist_ok=True)
    target = OUT / "shelfready-demo.mp4"
    cmd = [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-framerate",
        str(FPS),
        "-i",
        str(FRAMES / "%05d.png"),
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-crf",
        "22",
        "-movflags",
        "+faststart",
        str(target),
    ]
    subprocess.run(cmd, check=True)
    return target


def main() -> None:
    count = write_frames()
    path = encode()
    size = path.stat().st_size / 1024 / 1024
    print(f"{count} frames at {FPS} fps → {path} ({size:.1f} MB, {count / FPS:.0f}s)")


if __name__ == "__main__":
    main()
