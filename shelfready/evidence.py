"""Tamper-evident compliance records.

A record is what a brand keeps after a label is signed off, and what an auditor
re-runs a year later. It pins the exact rule packs (by digest), the formulation
(by digest) and every tool call (hash-chained), so a changed rule or a changed
recipe invalidates the record instead of silently changing the verdict.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

from . import rulepacks


def canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_obj(obj: Any) -> str:
    return hashlib.sha256(canonical(obj).encode("utf-8")).hexdigest()


def build_record(report: dict[str, Any], formulation, tool_trace: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    markets = list(report["markets"].keys())
    chain: list[dict[str, Any]] = []
    prev = "0" * 64
    for index, call in enumerate(tool_trace or [], start=1):
        entry = {
            "seq": index,
            "tool": call.get("tool", "unknown"),
            "args_sha256": sha256_obj(call.get("args", {})),
            "result_sha256": sha256_obj(call.get("result", {})),
            "prev_sha256": prev,
        }
        entry["entry_sha256"] = sha256_obj(entry)
        chain.append(entry)
        prev = entry["entry_sha256"]

    record: dict[str, Any] = {
        "record_version": "1.0",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "product": {"name": formulation.product.name, "brand": formulation.product.brand},
        "formulation_sha256": sha256_obj(formulation.as_dict()),
        "finished_g": round(formulation.finished_g, 2),
        "rulepacks": [
            {"market": m, "version": rulepacks.version(m), "sha256": rulepacks.digest(m)} for m in markets
        ],
        "verdicts": {
            m: {
                "verdict": report["markets"][m]["verdict"],
                "score": report["markets"][m]["score"],
                "counts": report["markets"][m]["counts"],
                "findings": [
                    {"id": f["id"], "severity": f["severity"], "title": f["title"], "basis": f["basis"]}
                    for f in report["markets"][m]["findings"]
                ],
            }
            for m in markets
        },
        "claims": report.get("claims", {}),
        "tool_chain": chain,
        "tool_chain_head": prev,
        "engine": "shelfready 1.0.0",
    }
    record["record_sha256"] = sha256_obj(record)
    return record


def verify_record(record: dict[str, Any]) -> dict[str, Any]:
    problems: list[str] = []
    body = {k: v for k, v in record.items() if k != "record_sha256"}
    if sha256_obj(body) != record.get("record_sha256"):
        problems.append("record_sha256 does not match the record contents")
    prev = "0" * 64
    for entry in record.get("tool_chain", []):
        probe = {k: v for k, v in entry.items() if k != "entry_sha256"}
        if sha256_obj(probe) != entry.get("entry_sha256"):
            problems.append(f"tool_chain entry {entry.get('seq')} has been altered")
        if entry.get("prev_sha256") != prev:
            problems.append(f"tool_chain entry {entry.get('seq')} does not link to the previous entry")
        prev = entry.get("entry_sha256", "")
    if prev != record.get("tool_chain_head"):
        problems.append("tool_chain head does not match the last entry")
    for pack in record.get("rulepacks", []):
        if rulepacks.digest(pack["market"]) != pack["sha256"]:
            problems.append(f"rule pack {pack['market']} has changed since the record was made")
    return {"valid": not problems, "problems": problems}
