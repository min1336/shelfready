"""Vercel entry point.

The review desk is a stdlib ``http.server`` handler, so the function is the same
handler class. Everything below it — routing, rendering, the JSON API — is the
engine in ``shelfready/web.py``; nothing is reimplemented here.

Vercel rewrites every request to this function, and a function sees the rewrite
destination as its path, so ``vercel.json`` passes the original path in ``__p``.
The two overrides below put that path back before the engine sees the request.
"""

from __future__ import annotations

import sys
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shelfready.web import Handler as _Handler  # noqa: E402


def _original(path: str) -> str:
    parsed = urlparse(path)
    params = parse_qs(parsed.query, keep_blank_values=True)
    raw = params.pop("__p", [""])[0]
    original = "/" + raw.lstrip("/")
    rest = urlencode({k: v[-1] for k, v in params.items()})
    return original + (("?" + rest) if rest else "")


class handler(_Handler):
    """Vercel's Python runtime calls a BaseHTTPRequestHandler subclass."""

    def do_GET(self) -> None:  # noqa: N802
        self.path = _original(self.path)
        super().do_GET()

    def do_POST(self) -> None:  # noqa: N802
        self.path = _original(self.path)
        super().do_POST()
