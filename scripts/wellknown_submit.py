#!/usr/bin/env python3
"""Announce ShelfReady to the Wellknown index once it is deployed.

    python scripts/wellknown_submit.py --url https://shelfready.example.com --dry-run

This creates an *unverified* record (Wellknown then offers a DNS, well-known-file
or repository proof to claim it). The authoritative route is the index's own
``submit_agent`` MCP tool; this script posts the same card to the HTTP API and
prints the response, so read it before assuming success. Run it after deployment
so the homepage and repository resolve.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CARD = ROOT / "wellknown" / "agent-card.json"
BASE = os.environ.get("WELLKNOWN_BASE_URL", "https://wellknown.network/api/v1")


def main() -> int:
    parser = argparse.ArgumentParser(description="Submit ShelfReady's agent card to Wellknown.")
    parser.add_argument("--url", required=True, help="Public base URL where the demo is deployed")
    parser.add_argument("--dry-run", action="store_true", help="Print the card that would be submitted")
    args = parser.parse_args()

    card = json.loads(CARD.read_text(encoding="utf-8"))
    card["homepage"] = args.url
    payload = {"card": card}
    if args.dry_run:
        print(json.dumps(payload, indent=2))
        return 0

    headers = {"content-type": "application/json", "user-agent": "shelfready/1.0"}
    key = os.environ.get("WELLKNOWN_API_KEY")
    if key:
        headers["authorization"] = f"Bearer {key}"
    request = urllib.request.Request(f"{BASE}/submit", data=json.dumps(payload).encode(), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            print(response.read().decode())
    except urllib.error.HTTPError as exc:
        print(f"HTTP {exc.code}: {exc.read().decode()[:500]}", file=sys.stderr)
        print("If the HTTP path differs, submit through the index's MCP tool instead:", file=sys.stderr)
        print("  claude mcp add wellknown -- npx -y wellknown-mcp   # then tools/call submit_agent", file=sys.stderr)
        print("  card: wellknown/agent-card.json", file=sys.stderr)
        return 1
    except (urllib.error.URLError, TimeoutError) as exc:
        print(f"Index unreachable: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
