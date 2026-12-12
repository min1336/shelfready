"""Vercel entry point.

The review desk is a stdlib ``http.server`` handler, so the function is the same
handler class. Everything below it — routing, rendering, the JSON API — is the
engine in ``shelfready/web.py``; nothing is reimplemented here.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shelfready.web import Handler as _Handler  # noqa: E402


class handler(_Handler):
    """Vercel's Python runtime calls a BaseHTTPRequestHandler subclass."""

    pass
