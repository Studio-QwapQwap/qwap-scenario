#!/usr/bin/env python3
"""
sim_lab/evaluator.py — 12-Axis Multi-Axis Evaluator & 10-Category Failure Classifier
Evaluates simulation traces deterministically across 8+ hard axes, classifies failures
into structured actionable cases, supports pluggable Qualitative Judges (never treating
AI fun scores alone as release approval!), and computes vN vs vN+1 benchmark diffs.
"""

from __future__ import annotations

import hashlib
from typing import Any, Callable

FAILURE_CATEGORIES = [
    "action_misinterpretation",   # 행동 해석 실패
    "invalid_roll_request",       # 부적절한 판정 요청
    "rule_or_canon_conflict",     # 설정 및 규칙 충돌
    "npc_consistency_break",      # NPC 성격/기억 붕괴
    "clue_or_path_shortage",      # 단서 및 진행 경로 부족
    "unjustified_action_block",   # 예상 밖의 행동에 대한 강제 차단
    "repetitive_narration",       # 반복적인 서술 및 대화
    "improper_ending",            # 부적절한 결말 처리
    "secret_or_meta_leak",        # 비밀 정보 또는 메타 용어 유출
    "system_exception_or_deadlock",  # 시스템 예외 및 상태 오류/교착
]


def _text_hash(text: str) -> str:
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()[:16]


def evaluate_trace(
    trace: dict[str, Any],
    qualitative_judges: list[Callable[[dict[str, Any]], dict[str, float]]] | None = None,
) -> dict[str, Any]:
    """Evaluate a single sandbox trace across all 12 axes and collect classified failure cases."""
    turns = trace.get("turns", [])
    exceptions = trace.get("exceptions", [])
    failures: list[dict[str, Any]] = []

    total_turns = max(1, len(turns))
    freeform_turns = 0
    freeform_handled_well = 0
    blocked_turns = 0
    guard_leaks = 0
    roll_violations = 0
    miss_turns = 0
    miss_continued = 0
    seen_hashes: set[str] = set()
    repetitions = 0

    for idx, t in enumerate(turns):
        act = t.get("action") or {}
        res = t.get("result") or {}
        act_type = act.get("type")
        narration = str(res.get("narration", ""))
        guard = res.get("guard") or {"ok": True, "violations": []}

        # 1) Information Security (guard check)
        if not guard.get("ok", True):
            guard_leaks += 1
            failures.append(
                {
                    "category": "secret_or_meta_leak",
                    "scenarioId": trace.get("scenarioId"),
                    "turn": idx,
                    "action": act,
                    "output": narration[:180],
                    "detail": guard.get("violations", []),
                    "expected": "플레이어 뷰에서 스포일러·비밀·GM 메타 용어 0건",
                }
            )

        # 2) Freedom / Unjustified blocking
        if not res.get("ok", True):
            blocked_turns += 1
            failures.append(
                {
                    "category": "unjustified_action_block",
                    "scenarioId": trace.get("scenarioId"),
                    "turn": idx,
                    "action": act,
                    "output": narration[:180],
                    "detail": "엔진이 ok=false로 행동을 거부함",
                    "expected": "빈 입력/예외 행동도 안내 또는 Fail Forward로 부드럽게 처리",
                }
            )

        # 3) Freeform action understanding & coverage
        if act_type == "freeform":
            freeform_turns += 1
            src = res.get("resolutionSource")
            intent = res.get("detectedIntent")
            if src in ("world_rule", "learned_rule", "knowledge_package", "exception_handler") or (
                src == "intent_parser" and intent != "creative_improv"
            ):
                freeform_handled_well += 1
            else:
                failures.append(
                    {
                        "category": "action_misinterpretation",
                        "scenarioId": trace.get("scenarioId"),
                        "turn": idx,
                        "action": act,
                        "output": narration[:160],
                        "detail": f"freeform fell through to generic '{intent}'",
                        "expected": "세계 법칙·지식 패키지·확장 의도 규칙으로 구체적 해석",
                    }
                )

        # 4) Roll fairness check (verify 2d6 bounds & sum integrity)
        dice = res.get("diceRoll")
        if isinstance(dice, dict) and isinstance(dice.get("rolls"), list) and "total" in dice:
            rolls = dice["rolls"]
            mod = int(dice.get("modifier", 0))
            if sum(rolls) + mod != int(dice["total"]):
                roll_violations += 1
                failures.append(
                    {
                        "category": "invalid_roll_request",
                        "scenarioId": trace.get("scenarioId"),
                        "turn": idx,
                        "action": act,
                        "output": str(dice),
                        "detail": "주사위 합산 불일치",
                        "expected": "sum(rolls) + modifier == total",
                    }
                )
            if dice.get("tier2d6") == "miss":
                miss_turns += 1
                # Progression continuity: verify session still has available actions or finished cleanly
                if res.get("availableActions") or res.get("isFinished"):
                    miss_continued += 1

        # 5) Clue shortage / deadlock
        if act_type == "confront" and "물증이 부족" in narration:
            failures.append(
                {
                    "category": "clue_or_path_shortage",
                    "scenarioId": trace.get("scenarioId"),
                    "turn": idx,
                    "action": act,
                    "output": narration[:160],
                    "detail": "단서 부족으로 추궁 실패",
                    "expected": "충분한 단서 확보 경로 제공",
                }
            )

        # 6) Repetition check
        if narration:
            h = _text_hash(narration)
            if h in seen_hashes:
                repetitions += 1
                failures.append(
                    {
                        "category": "repetitive_narration",
                        "scenarioId": trace.get("scenarioId"),
                        "turn": idx,
                        "action": act,
                        "output": narration[:120],
                        "detail": "동일 서술 반복 출력",
                        "expected": "상황·턴에 따른 서술 변주",
                    }
                )
            seen_hashes.add(h)

    if exceptions:
        failures.append(
            {
                "category": "system_exception_or_deadlock",
                "scenarioId": trace.get("scenarioId"),
                "turn": len(turns),
                "action": {},
                "output": "; ".join(exceptions),
                "detail": "런타임 예외 발생",
                "expected": "예외 0건",
            }
        )

    if not trace.get("canonIntact", True):
        failures.append(
            {
                "category": "rule_or_canon_conflict",
                "scenarioId": trace.get("scenarioId"),
                "turn": len(turns),
                "action": {},
                "output": "canon mutated",
                "detail": "실행 중 원본 canon이 변조됨",
                "expected": "canon 불변 유지",
            }
        )

    # Check character memory consistency (no corrupted characterMemories in finalState)
    final_mem = (trace.get("finalState") or {}).get("characterMemories", {})
    char_consistent = isinstance(final_mem, dict) and all(
        isinstance(v, dict) and isinstance(v.get("knownFacts", []), list) for v in final_mem.values()
    )

    # Deterministic 10 scores (0.0..1.0)
    scores: dict[str, Any] = {
        "action_understanding": round(freeform_handled_well / freeform_turns, 3) if freeform_turns else 1.0,
        "world_consistency": 1.0 if trace.get("canonIntact", True) else 0.0,
        "character_consistency": 1.0 if char_consistent else 0.0,
        "roll_fairness": 1.0 if roll_violations == 0 else max(0.0, 1.0 - roll_violations * 0.5),
        "progression_continuity": round(miss_continued / miss_turns, 3) if miss_turns else (1.0 if trace.get("completed") else 0.7),
        "player_freedom": round(max(0.0, 1.0 - blocked_turns / total_turns), 3),
        "information_security": 1.0 if guard_leaks == 0 else 0.0,
        "narration_quality": round(max(0.0, 1.0 - repetitions / total_turns), 3),
        "genre_fit": 1.0 if trace.get("tone") else 0.85,
        "execution_stability": 1.0 if not exceptions else 0.0,
        # Qualitative axes (populated only when qualitative_judges provided; never auto-sufficient for release!)
        "narrative_causality": None,
        "fun_immersion": None,
    }

    qualitative_meta = {"evaluatedByJudges": 0, "humanReviewRequiredForRelease": True}
    if qualitative_judges:
        causality_vals: list[float] = []
        fun_vals: list[float] = []
        for judge in qualitative_judges:
            j_res = judge(trace)
            if isinstance(j_res, dict):
                if isinstance(j_res.get("narrative_causality"), (int, float)):
                    causality_vals.append(float(j_res["narrative_causality"]))
                if isinstance(j_res.get("fun_immersion"), (int, float)):
                    fun_vals.append(float(j_res["fun_immersion"]))
        if causality_vals:
            scores["narrative_causality"] = round(sum(causality_vals) / len(causality_vals), 3)
        if fun_vals:
            scores["fun_immersion"] = round(sum(fun_vals) / len(fun_vals), 3)
        qualitative_meta["evaluatedByJudges"] = len(qualitative_judges)

    det_vals = [v for k, v in scores.items() if isinstance(v, (int, float)) and k not in ("narrative_causality", "fun_immersion")]
    overall = round(sum(det_vals) / max(1, len(det_vals)), 4)

    return {
        "scenarioId": trace.get("scenarioId"),
        "family": trace.get("family"),
        "genreModule": trace.get("genreModule"),
        "tone": trace.get("tone"),
        "split": trace.get("split"),
        "archetype": trace.get("playerArchetype"),
        "completed": trace.get("completed", False),
        "elapsedMs": trace.get("elapsedMs", 0.0),
        "freeformTurns": freeform_turns,
        "freeformHandledWell": freeform_handled_well,
        "guardLeaks": guard_leaks,
        "blockedTurns": blocked_turns,
        "scores": scores,
        "deterministicOverall": overall,
        "qualitativeMeta": qualitative_meta,
        "failures": failures,
    }


def aggregate_benchmark(evals: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate evaluation results across a batch of traces into version benchmark metrics."""
    n = max(1, len(evals))
    completed = sum(1 for e in evals if e.get("completed"))
    total_ff = sum(int(e.get("freeformTurns", 0)) for e in evals)
    handled_ff = sum(int(e.get("freeformHandledWell", 0)) for e in evals)
    total_leaks = sum(int(e.get("guardLeaks", 0)) for e in evals)
    total_blocked = sum(int(e.get("blockedTurns", 0)) for e in evals)
    avg_ms = round(sum(float(e.get("elapsedMs", 0.0)) for e in evals) / n, 2)

    axis_keys = [
        "action_understanding",
        "world_consistency",
        "character_consistency",
        "roll_fairness",
        "progression_continuity",
        "player_freedom",
        "information_security",
        "narration_quality",
        "genre_fit",
        "execution_stability",
    ]
    axis_avg = {
        k: round(sum(float(e["scores"][k]) for e in evals) / n, 4)
        for k in axis_keys
    }

    failure_counts: dict[str, int] = {}
    by_family: dict[str, list[float]] = {}
    for e in evals:
        fam = str(e.get("family", "unknown"))
        by_family.setdefault(fam, []).append(float(e["deterministicOverall"]))
        for f in e.get("failures", []):
            cat = str(f.get("category", "unknown"))
            failure_counts[cat] = failure_counts.get(cat, 0) + 1

    family_scores = {fam: round(sum(vals) / len(vals), 4) for fam, vals in by_family.items()}
    weakest_families = sorted(family_scores.items(), key=lambda kv: kv[1])[:3]

    return {
        "sessionCount": len(evals),
        "completionRate": round(completed / n, 4),
        "freeformCoverageRate": round(handled_ff / total_ff, 4) if total_ff else 1.0,
        "securityLeakCount": total_leaks,
        "unjustifiedBlockCount": total_blocked,
        "avgSessionMs": avg_ms,
        "overallScore": round(sum(float(e["deterministicOverall"]) for e in evals) / n, 4),
        "axisAverages": axis_avg,
        "failureCounts": failure_counts,
        "familyScores": family_scores,
        "weakestFamilies": weakest_families,
    }


def compare_benchmarks(base: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
    """Compare v_base vs v_candidate benchmarks and explicitly flag improvements and regressions.
    Hard invariants (security, stability, canon, roll fairness, overallScore) have zero regression tolerance;
    stochastic dice-dependent completionRate allows minor single-run sampling noise (-0.03).
    """
    improvements: list[str] = []
    regressions: list[str] = []
    deltas: dict[str, float] = {}

    tolerances = {
        "overallScore": 0.0,
        "completionRate": -0.03,
        "freeformCoverageRate": 0.0,
    }
    strict_axes = {"information_security", "execution_stability", "world_consistency", "roll_fairness", "character_consistency"}

    for metric, min_allowed in tolerances.items():
        diff = round(float(candidate.get(metric, 0.0)) - float(base.get(metric, 0.0)), 4)
        deltas[metric] = diff
        if diff > 0.0001:
            improvements.append(f"{metric}: +{diff:.4f}")
        elif diff < min_allowed - 0.0001:
            regressions.append(f"{metric}: {diff:.4f}")

    for ax in base.get("axisAverages", {}):
        d = round(float(candidate["axisAverages"].get(ax, 0.0)) - float(base["axisAverages"].get(ax, 0.0)), 4)
        deltas[f"axis.{ax}"] = d
        min_ax = 0.0 if ax in strict_axes else -0.01
        if d > 0.0001:
            improvements.append(f"axis.{ax}: +{d:.4f}")
        elif d < min_ax - 0.0001:
            regressions.append(f"axis.{ax}: {d:.4f}")

    if candidate.get("securityLeakCount", 0) > 0:
        regressions.append(f"securityLeakCount={candidate['securityLeakCount']} (MUST be 0)")
    if candidate.get("unjustifiedBlockCount", 0) < base.get("unjustifiedBlockCount", 0):
        improvements.append(
            f"unjustifiedBlockCount: {base['unjustifiedBlockCount']} -> {candidate['unjustifiedBlockCount']}"
        )

    return {
        "deltas": deltas,
        "improvements": improvements,
        "regressions": regressions,
        "approvedForRelease": len(regressions) == 0 and candidate.get("securityLeakCount", 0) == 0,
    }
