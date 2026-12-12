"""Write a self-contained HTML snapshot of the review desk.

The page is the real server-rendered output, with the stylesheet inlined so it opens
from a file without a server. Useful for a judge who wants to look before running
anything, and for attaching to a submission that cannot host a live URL.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from shelfready.web import STATIC_DIR, render_page  # noqa: E402

DOCS = ROOT / "docs"
DOCS.mkdir(exist_ok=True)

PAGES = {
    "ui-eu.html": "/?sample=cocoa-oat-bar&market=eu",
    "ui-pack-copy.html": "/?sample=cocoa-oat-bar&market=eu&draft=pack",
    "ui-us.html": "/?sample=cocoa-oat-bar&market=us",
}


def inline(html: str) -> str:
    css = (STATIC_DIR / "styles.css").read_text(encoding="utf-8")
    banner = (
        "<!-- Static snapshot of the ShelfReady review desk, produced by scripts/snapshot.py.\n"
        "     This is the real server-rendered output with the stylesheet inlined; links that need\n"
        "     a server (apply/record/api) are inert in the file. Run `python -m shelfready serve`\n"
        "     for the interactive version. -->\n"
    )
    html = html.replace('<link rel="stylesheet" href="/static/styles.css">', f"<style>\n{css}\n</style>")
    return banner + html


def main() -> None:
    for name, path in PAGES.items():
        html = inline(render_page(path))
        target = DOCS / name
        target.write_text(html, encoding="utf-8")
        print(f"{target}  ({len(html) // 1024} KB)")


if __name__ == "__main__":
    main()
