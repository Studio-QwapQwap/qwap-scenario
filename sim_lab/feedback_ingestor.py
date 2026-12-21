#!/usr/bin/env python3
"""
sim_lab/feedback_ingestor.py — Stage 4 Real Playtest Feedback -> QwapLab Ingestion Pipeline
Reads human playtest reports (`playtest_feedback.jsonl`), scrubs any secrets/PII,
exports deduplicated human regression test cases (`sim_lab/regression_human/cases.json`),
and feeds unhandled intent/freeform failures into QwapLab's ExperienceStore for v5 training.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

SIM_DIR = Path(__file__).resolve().parent
ROOT_DIR = SIM_DIR.parent
for p in (str(SIM_DIR), str(ROOT_DIR / "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)

from learning_engine import ExperienceStore, contains_sensitive_or_meta


def ingest_feedback_log(
    feedback_jsonl: str | Path,
    *,
    regression_out: str | Path | None = None,
    experience_store_path: str | Path | None = None,
) -> dict[str, Any]:
    fb_path = Path(feedback_jsonl)
    if not fb_path.exists():
        return {"ingested": 0, "skipped": 0, "regressionCases": 0}

    reg_path = Path(regression_out) if regression_out else (SIM_DIR / "regression_human" / "cases.json")
    existing_cases: list[dict[str, Any]] = []
    if reg_path.exists():
        existing_cases = json.loads(reg_path.read_text(encoding="utf-8-sig"))
    seen_ids = {c.get("caseHash") for c in existing_cases if isinstance(c, dict)}

    exp_store = ExperienceStore.from_file(experience_store_path) if experience_store_path else None
    ingested = 0
    skipped = 0
    category_counts: dict[str, int] = {}

    for line in fb_path.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        ptext = str(row.get("playerText", "")).strip()
        cat = str(row.get("category", "unnatural"))
        if not ptext or contains_sensitive_or_meta(ptext):
            skipped += 1
            continue

        chash = hashlib.sha256(f"{row.get('scenarioId')}|{cat}|{ptext}".encode("utf-8")).hexdigest()[:16]
        category_counts[cat] = category_counts.get(cat, 0) + 1
        if chash in seen_ids:
            skipped += 1
            continue
        seen_ids.add(chash)
        ingested += 1

        existing_cases.append(
            {
                "caseHash": chash,
                "sourceFeedbackId": row.get("feedbackId"),
                "scenarioId": row.get("scenarioId"),
                "genreModule": row.get("genreModule"),
                "tone": row.get("tone"),
                "category": cat,
                "playerText": ptext,
                "expectedIntent": row.get("expectedIntent") or None,
                "note": row.get("note", ""),
                "timestamp": row.get("timestamp"),
            }
        )

        if exp_store is not None:
            exp_store.record_turn_telemetry(
                genre=str(row.get("genreModule", "trpg")),
                tone=str(row.get("tone", "drama")),
                deadlock=(cat == "state_bug"),
                guard_blocked=(cat == "leak"),
                unhandled_freeform={"text": ptext, "intent": row.get("expectedIntent") or "creative_improv"}
                if cat == "intent_miss"
                else None,
            )

    reg_path.parent.mkdir(parents=True, exist_ok=True)
    reg_path.write_text(json.dumps(existing_cases, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "ingested": ingested,
        "skipped": skipped,
        "totalRegressionCases": len(existing_cases),
        "categoryCounts": category_counts,
        "regressionPath": str(reg_path),
    }


if __name__ == "__main__":
    default_fb = ROOT_DIR / "playtest_logs" / "playtest_feedback.jsonl"
    print(json.dumps(ingest_feedback_log(sys.argv[1] if len(sys.argv) > 1 else default_fb), ensure_ascii=False, indent=2))
