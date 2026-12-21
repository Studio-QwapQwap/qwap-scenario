#!/usr/bin/env python3
"""
sim_lab/knowledge_pkg.py — Versioned Knowledge Package Manager & Release Gate
Packages validated, generalized learning artifacts (`intentRules`, `worldRules`,
`npcPatterns`, `templates`, `exceptionHandlers`, `autoTestCases`) with strict
creator-canon precedence, conflict detection, provenance metadata, and rollback.
"""

from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT_DIR / "scripts"))

from learning_engine import contains_sensitive_or_meta


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def create_empty_package(version: int = 0) -> dict[str, Any]:
    return {
        "packageFormat": "qwapqwap-knowledge-v1",
        "version": int(version),
        "createdAt": _utc_now(),
        "updatedAt": _utc_now(),
        "precedenceRule": "creator_canon > scenario_worldRules > explicit_genre_rules > knowledge_package > default_parser",
        "intentRules": [],
        "worldRules": [],
        "npcPatterns": [],
        "templates": {},
        "exceptionHandlers": [],
        "autoTestCases": [],
        "releaseHistory": [],
    }


def validate_package_addition(
    pkg: dict[str, Any],
    addition: dict[str, Any],
    reference_scenarios: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Validate candidate knowledge additions for schema integrity, secret/meta leaks, and conflicts."""
    errors: list[str] = []
    scenarios = reference_scenarios or []

    def _scan_text(txt: str, loc: str) -> None:
        if not isinstance(txt, str) or not txt.strip():
            return
        for sc in scenarios or [None]:
            for viol in contains_sensitive_or_meta(txt, sc):
                errors.append(f"{loc}: {viol}")

    existing_world_ids = {r.get("id") for r in pkg.get("worldRules", []) if isinstance(r, dict) and r.get("active", True)}
    existing_intent_ids = {r.get("id") for r in pkg.get("intentRules", []) if isinstance(r, dict) and r.get("active", True)}

    for idx, wr in enumerate(addition.get("worldRules", [])):
        if not isinstance(wr, dict) or not wr.get("id") or not wr.get("keywords"):
            errors.append(f"worldRules[{idx}]: id와 keywords 필수")
            continue
        if wr["id"] in existing_world_ids:
            errors.append(f"worldRules[{idx}]: 기존 활성 규칙 ID 충돌 '{wr['id']}'")
        for k in ("label", "strongHit", "partialHit", "miss"):
            _scan_text(wr.get(k, ""), f"worldRules[{idx}].{k}")

    for idx, ir in enumerate(addition.get("intentRules", [])):
        if not isinstance(ir, dict) or not ir.get("id") or not ir.get("keywords") or not ir.get("intentId"):
            errors.append(f"intentRules[{idx}]: id, intentId, keywords 필수")
            continue
        if ir["id"] in existing_intent_ids:
            errors.append(f"intentRules[{idx}]: 기존 의도 규칙 ID 충돌 '{ir['id']}'")
        _scan_text(ir.get("label", ""), f"intentRules[{idx}].label")

    for idx, eh in enumerate(addition.get("exceptionHandlers", [])):
        if not isinstance(eh, dict) or not eh.get("trigger") or not eh.get("response"):
            errors.append(f"exceptionHandlers[{idx}]: trigger와 response 필수")
            continue
        _scan_text(eh.get("response", ""), f"exceptionHandlers[{idx}].response")

    for tkey, tvals in (addition.get("templates") or {}).items():
        if isinstance(tvals, list):
            for idx, s in enumerate(tvals):
                _scan_text(s, f"templates.{tkey}[{idx}]")

    return {"ok": len(errors) == 0, "errors": errors}


def release_next_version(
    base_pkg: dict[str, Any],
    addition: dict[str, Any],
    *,
    source: str = "sim_lab_trainer",
    benchmark_diff: dict[str, Any] | None = None,
    reviewer: str = "release_gate",
) -> dict[str, Any]:
    """Produce an immutable next-version KnowledgePackage without mutating base_pkg."""
    nxt = copy.deepcopy(base_pkg)
    prev_ver = int(nxt.get("version", 0))
    new_ver = prev_ver + 1
    nxt["version"] = new_ver
    nxt["updatedAt"] = _utc_now()

    added_summary: dict[str, int] = {}
    for key in ("intentRules", "worldRules", "npcPatterns", "exceptionHandlers", "autoTestCases"):
        items = addition.get(key, [])
        if isinstance(items, list) and items:
            bucket = nxt.setdefault(key, [])
            for item in items:
                entry = copy.deepcopy(item)
                entry.setdefault("active", True)
                entry.setdefault("source", source)
                entry["introducedInVersion"] = new_ver
                bucket.append(entry)
            added_summary[key] = len(items)

    if isinstance(addition.get("templates"), dict) and addition["templates"]:
        tpl_bucket = nxt.setdefault("templates", {})
        tpl_count = 0
        for tk, tv in addition["templates"].items():
            if isinstance(tv, list):
                cur_list = tpl_bucket.setdefault(tk, [])
                for s in tv:
                    if isinstance(s, str) and s not in cur_list:
                        cur_list.append(s)
                        tpl_count += 1
        if tpl_count:
            added_summary["templates"] = tpl_count

    nxt.setdefault("releaseHistory", []).append(
        {
            "fromVersion": prev_ver,
            "toVersion": new_ver,
            "source": source,
            "reviewer": reviewer,
            "added": added_summary,
            "benchmarkDiff": copy.deepcopy(benchmark_diff) if benchmark_diff else None,
            "releasedAt": _utc_now(),
        }
    )
    return nxt


def rollback_package(pkg: dict[str, Any], target_version: int, reason: str = "rollback") -> dict[str, Any]:
    """Return a rolled-back copy of KnowledgePackage deactivating all entries introduced after target_version."""
    out = copy.deepcopy(pkg)
    prev_ver = int(out.get("version", 0))
    for key in ("intentRules", "worldRules", "npcPatterns", "exceptionHandlers"):
        for item in out.get(key, []):
            if isinstance(item, dict):
                item["active"] = int(item.get("introducedInVersion", 0)) <= target_version
    out["version"] = min(prev_ver, max(0, int(target_version)))
    out["updatedAt"] = _utc_now()
    out.setdefault("releaseHistory", []).append(
        {
            "action": "rollback",
            "fromVersion": prev_ver,
            "toVersion": out["version"],
            "reason": reason,
            "releasedAt": _utc_now(),
        }
    )
    return out


def save_package(pkg: dict[str, Any], path: str | Path) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(pkg, ensure_ascii=False, indent=2)
    fd, tmp_name = tempfile.mkstemp(prefix=".qwap_pkg_", suffix=".tmp", dir=str(p.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        os.replace(tmp_name, p)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def load_package(path: str | Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))
