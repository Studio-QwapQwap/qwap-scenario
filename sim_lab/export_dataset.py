#!/usr/bin/env python3
"""
sim_lab/export_dataset.py — Phase 5 Small-Model (SLM) & Human Review Dataset Exporter
Exports deduplicated, spoiler-scrubbed JSONL datasets from simulation traces:
  1) SFT JSONL (`sft_intent_and_response.jsonl`): supervised intent classification & response generation
     (Note: exported `targetResponse` entries are deterministic engine template outputs for structural
      bootstrapping — NOT human-authored prose.)
  2) DPO JSONL (`dpo_preferences.jsonl`): (prompt, chosen, rejected) preference pairs
  3) Human Review Queue (`human_review_queue.jsonl`): borderline/high-disagreement traces for human QA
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

from evaluator import evaluate_trace


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return len(rows)


def export_sft_dataset(traces: list[dict[str, Any]], out_path: str | Path) -> int:
    """Export deduplicated, guard-passed SFT samples suitable for future lightweight intent/narrative SLMs."""
    seen: set[str] = set()
    rows: list[dict[str, Any]] = []
    for tr in traces:
        ev = evaluate_trace(tr)
        if ev["guardLeaks"] > 0:
            continue
        for t in tr.get("turns", []):
            act = t.get("action") or {}
            res = t.get("result") or {}
            if not res.get("ok", True) or not (res.get("guard") or {}).get("ok", True):
                continue
            nar = str(res.get("narration", "")).strip()
            if not nar:
                continue
            dedup = hashlib.sha256(
                f"{tr.get('genreModule')}|{tr.get('tone')}|{json.dumps(act, sort_keys=True, ensure_ascii=False)}|{nar[:80]}".encode("utf-8")
            ).hexdigest()[:16]
            if dedup in seen:
                continue
            seen.add(dedup)
            rows.append(
                {
                    "id": dedup,
                    "genre": tr.get("genreModule"),
                    "tone": tr.get("tone"),
                    "archetype": t.get("archetype"),
                    "inputAction": act,
                    "targetIntent": res.get("detectedIntent"),
                    "resolutionSource": res.get("resolutionSource"),
                    "targetResponse": nar,
                    "qualityScore": ev["deterministicOverall"],
                }
            )
    return _write_jsonl(Path(out_path), rows)


def export_dpo_preferences(traces: list[dict[str, Any]], out_path: str | Path) -> int:
    """Construct (prompt, chosen, rejected) DPO preference pairs by contrasting high-quality vs weak responses."""
    chosen_pool: dict[str, list[dict[str, Any]]] = {}
    rejected_pool: dict[str, list[dict[str, Any]]] = {}

    for tr in traces:
        key = f"{tr.get('genreModule')}:{tr.get('tone')}"
        for t in tr.get("turns", []):
            act = t.get("action") or {}
            res = t.get("result") or {}
            nar = str(res.get("narration", "")).strip()
            if not nar or not (res.get("guard") or {}).get("ok", True):
                continue
            src = res.get("resolutionSource")
            if res.get("ok", True) and src in ("world_rule", "learned_rule", "knowledge_package") and not res.get("antiRepetitionApplied"):
                chosen_pool.setdefault(key, []).append({"action": act, "response": nar, "source": src})
            elif (not res.get("ok", True)) or (src == "intent_parser" and res.get("detectedIntent") == "creative_improv"):
                rejected_pool.setdefault(key, []).append({"action": act, "response": nar, "source": src})

    rows: list[dict[str, Any]] = []
    for key, ch_list in chosen_pool.items():
        rej_list = rejected_pool.get(key, [])
        for ch, rej in zip(ch_list, rej_list):
            rows.append(
                {
                    "bucket": key,
                    "prompt": f"[{key}] Player action: {json.dumps(ch['action'], ensure_ascii=False)}",
                    "chosen": ch["response"],
                    "rejected": rej["response"],
                    "chosenSource": ch["source"],
                    "rejectedSource": rej["source"],
                }
            )
    return _write_jsonl(Path(out_path), rows)


def export_human_review_queue(human_queue: list[dict[str, Any]], out_path: str | Path) -> int:
    """Write flagged borderline/high-disagreement traces to JSONL for human reviewer inspection."""
    return _write_jsonl(Path(out_path), list(human_queue))
