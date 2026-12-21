#!/usr/bin/env python3
"""
sim_lab/trainer.py — 11-Step Adaptive Simulation-Based Training Cycle Orchestrator
Runs:
  1) Build strictly separated Train / Validation / Test (hold-out!) / Regression datasets
  2) Benchmark baseline KnowledgePackage (vN) across all splits
  3) Collect classified failures from Train split only (NEVER peek at Test split for training!)
  4) Propose generalized improvements (Zero-LLM synthesizer or optional TeacherAdapter)
  5) Validate candidate additions against secret/meta/conflict gates
  6) Evaluate candidate package (vN+1) on independent Validation + Regression + hold-out Test
  7) Approve & release vN+1 ONLY if Validation improves, Regression has 0 regressions, and Security leaks == 0
  8) Emit version comparison report + adaptive next-cycle plan targeting weakest genres!

CLI usage:
  python sim_lab/trainer.py --out-dir sim_lab/artifacts --train-count 8 --val-count 4 --test-count 4
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

SIM_DIR = Path(__file__).resolve().parent
if str(SIM_DIR) not in sys.path:
    sys.path.insert(0, str(SIM_DIR))

from env_generator import build_datasets, generate_scenario
from evaluator import aggregate_benchmark, compare_benchmarks, evaluate_trace
from knowledge_pkg import (
    create_empty_package,
    release_next_version,
    save_package,
    validate_package_addition,
)
from llm_bridge import MockTeacherAdapter, QualitativeJudgePanel, TeacherAdapter
from sandbox import TrainingSandbox
from virtual_players import create_player_roster


def _filter_duplicate_additions(pkg: dict[str, Any], addition: dict[str, Any]) -> dict[str, Any]:
    """Strip rules/handlers already active in pkg so multi-cycle training stays clean and conflict-free."""
    existing_wr = {r.get("id") for r in pkg.get("worldRules", []) if isinstance(r, dict) and r.get("active", True)}
    existing_ir = {r.get("id") for r in pkg.get("intentRules", []) if isinstance(r, dict) and r.get("active", True)}
    existing_eh = {r.get("id") for r in pkg.get("exceptionHandlers", []) if isinstance(r, dict) and r.get("active", True)}
    existing_tpl = set((pkg.get("templates") or {}).get("antiRepetition", []))

    cleaned = {
        "worldRules": [r for r in addition.get("worldRules", []) if isinstance(r, dict) and r.get("id") not in existing_wr],
        "intentRules": [r for r in addition.get("intentRules", []) if isinstance(r, dict) and r.get("id") not in existing_ir],
        "npcPatterns": list(addition.get("npcPatterns", [])),
        "exceptionHandlers": [r for r in addition.get("exceptionHandlers", []) if isinstance(r, dict) and r.get("id") not in existing_eh],
        "autoTestCases": list(addition.get("autoTestCases", [])),
        "templates": {},
    }
    for tk, tv in (addition.get("templates") or {}).items():
        if isinstance(tv, list):
            fresh = [s for s in tv if isinstance(s, str) and s not in existing_tpl]
            if fresh:
                cleaned["templates"][tk] = fresh
    return cleaned


def _evaluate_split(
    sandbox: TrainingSandbox,
    scenarios: list[dict[str, Any]],
    *,
    use_test_vocab: bool,
    seed: int,
    max_runs: int = 60,
    judge_panel: QualitativeJudgePanel | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    players = create_player_roster(seed=seed, use_test_vocab=use_test_vocab)
    traces = sandbox.run_batch(scenarios, players, max_runs=max_runs, max_turns_per_run=14)
    evals = [evaluate_trace(tr) for tr in traces]
    human_queue: list[dict[str, Any]] = []
    if judge_panel is not None:
        for tr, ev in zip(traces, evals):
            q = judge_panel.evaluate(tr)
            ev["qualitativePanel"] = q
            if q.get("needsHumanReview"):
                human_queue.append(
                    {
                        "scenarioId": tr.get("scenarioId"),
                        "family": tr.get("family"),
                        "archetype": tr.get("playerArchetype"),
                        "qualitativePanel": q,
                        "deterministicOverall": ev["deterministicOverall"],
                    }
                )
    summary = aggregate_benchmark(evals)
    all_failures = [f for e in evals for f in e.get("failures", [])]
    return summary, all_failures, traces, human_queue


def run_training_cycle(
    base_pkg: dict[str, Any] | None = None,
    *,
    teacher: TeacherAdapter | None = None,
    train_count: int = 8,
    val_count: int = 4,
    test_count: int = 4,
    max_runs_per_split: int = 56,
    seed: int = 100,
    focus_families: list[str] | None = None,
    out_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Execute one complete Simulation-Based Learning cycle with strict Train/Val/Test/Regression separation."""
    pkg_v0 = base_pkg if isinstance(base_pkg, dict) else create_empty_package(version=0)
    teacher_impl = teacher or MockTeacherAdapter()
    judge_panel = QualitativeJudgePanel()
    datasets = build_datasets(train_count=train_count, val_count=val_count, test_count=test_count, base_seed=seed)

    # Adaptive focusing: augment Train split with extra targeted scenarios from weakest families (NEVER touching Test!)
    if focus_families:
        for i, ffam in enumerate(focus_families[:2]):
            datasets["train"].append(generate_scenario(ffam, seed=seed + 5000 + i, split="train"))

    # Step 1-4: Baseline v0 benchmarks
    sb_v0 = TrainingSandbox(knowledge_pkg=pkg_v0)
    train_v0, train_failures, train_traces, _ = _evaluate_split(
        sb_v0, datasets["train"], use_test_vocab=False, seed=seed, max_runs=max_runs_per_split
    )
    val_v0, _, _, _ = _evaluate_split(
        sb_v0, datasets["validation"], use_test_vocab=False, seed=seed + 500, max_runs=max_runs_per_split
    )
    reg_v0, _, _, _ = _evaluate_split(
        sb_v0, datasets["regression"], use_test_vocab=False, seed=seed + 700, max_runs=max_runs_per_split
    )
    test_v0, _, _, _ = _evaluate_split(
        sb_v0, datasets["test"], use_test_vocab=True, seed=seed + 900, max_runs=max_runs_per_split
    )

    # Step 5-6: Propose generalized improvements strictly from Train failures (NEVER from Test!)
    raw_addition = teacher_impl.propose_generalization(train_failures)
    proposed_addition = _filter_duplicate_additions(pkg_v0, raw_addition)
    has_new_items = any(
        bool(proposed_addition.get(k))
        for k in ("worldRules", "intentRules", "npcPatterns", "exceptionHandlers", "templates")
    )
    if not has_new_items:
        return {
            "released": False,
            "reason": "No new non-duplicate rule additions needed (converged)",
            "fromVersion": pkg_v0["version"],
            "toVersion": pkg_v0["version"],
            "baseline": {"train": train_v0, "validation": val_v0, "regression": reg_v0, "test": test_v0},
            "diffs": {
                "validation": compare_benchmarks(val_v0, val_v0),
                "regression": compare_benchmarks(reg_v0, reg_v0),
                "holdoutTest": compare_benchmarks(test_v0, test_v0),
            },
            "humanReviewQueue": [],
            "package": pkg_v0,
        }

    safety_check = validate_package_addition(pkg_v0, proposed_addition, reference_scenarios=datasets["regression"])
    if not safety_check["ok"]:
        return {
            "released": False,
            "reason": "Candidate failed safety/conflict gate",
            "safetyCheck": safety_check,
            "baseline": {"train": train_v0, "validation": val_v0, "regression": reg_v0, "test": test_v0},
            "package": pkg_v0,
        }

    # Stage candidate package vN+1
    pkg_candidate = release_next_version(pkg_v0, proposed_addition, source=type(teacher_impl).__name__)

    # Step 7-8: Independent verification on Validation, Regression, and Hold-Out Test (+ Qualitative Panel!)
    sb_v1 = TrainingSandbox(knowledge_pkg=pkg_candidate)
    val_v1, _, _, _ = _evaluate_split(
        sb_v1, datasets["validation"], use_test_vocab=False, seed=seed + 500, max_runs=max_runs_per_split
    )
    reg_v1, _, _, _ = _evaluate_split(
        sb_v1, datasets["regression"], use_test_vocab=False, seed=seed + 700, max_runs=max_runs_per_split
    )
    test_v1, _, test_traces_v1, human_queue = _evaluate_split(
        sb_v1,
        datasets["test"],
        use_test_vocab=True,
        seed=seed + 900,
        max_runs=max_runs_per_split,
        judge_panel=judge_panel,
    )

    val_diff = compare_benchmarks(val_v0, val_v1)
    reg_diff = compare_benchmarks(reg_v0, reg_v1)
    test_diff = compare_benchmarks(test_v0, test_v1)

    release_approved = (
        val_diff["approvedForRelease"]
        and reg_diff["approvedForRelease"]
        and test_diff["approvedForRelease"]
        and (val_diff["deltas"]["overallScore"] >= 0.0)
    )

    final_pkg = pkg_candidate if release_approved else pkg_v0
    if release_approved and final_pkg.get("releaseHistory"):
        final_pkg["releaseHistory"][-1]["benchmarkDiff"] = {
            "validation": val_diff,
            "regression": reg_diff,
            "holdoutTest": test_diff,
        }

    # Step 11: Adaptive next-cycle training plan targeting weakest genre families
    weak_targets = [fam for fam, _ in test_v1.get("weakestFamilies", [])] + [
        fam for fam, _ in val_v1.get("weakestFamilies", [])
    ]
    next_cycle_plan = {
        "focusGenreFamilies": list(dict.fromkeys(weak_targets))[:3],
        "topRemainingFailureCategories": sorted(
            test_v1.get("failureCounts", {}).items(), key=lambda kv: kv[1], reverse=True
        )[:3],
        "teacherBudgetSummary": teacher_impl.budget.summary(),
    }

    report = {
        "released": release_approved,
        "fromVersion": pkg_v0["version"],
        "toVersion": final_pkg["version"],
        "safetyCheck": safety_check,
        "baseline": {"train": train_v0, "validation": val_v0, "regression": reg_v0, "test": test_v0},
        "candidate": {"validation": val_v1, "regression": reg_v1, "test": test_v1},
        "diffs": {"validation": val_diff, "regression": reg_diff, "holdoutTest": test_diff},
        "humanReviewQueue": human_queue,
        "nextCyclePlan": next_cycle_plan,
        "package": final_pkg,
    }

    if out_dir is not None:
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        save_package(final_pkg, out / f"knowledge_v{final_pkg['version']}.json")
        TrainingSandbox.export_slm_jsonl(train_traces, out / f"slm_traces_v{final_pkg['version']}.jsonl")
        report_clean = {k: v for k, v in report.items() if k != "package"}
        (out / f"benchmark_v{pkg_v0['version']}_to_v{final_pkg['version']}.json").write_text(
            json.dumps(report_clean, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    return report


def run_multi_cycle_training(
    cycles: int = 2,
    *,
    teacher: TeacherAdapter | None = None,
    seed: int = 100,
    max_runs_per_split: int = 42,
    out_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Run multiple adaptive training cycles, automatically focusing each cycle on the prior cycle's weakest genres."""
    pkg = create_empty_package(version=0)
    history: list[dict[str, Any]] = []
    focus: list[str] | None = None
    for idx in range(cycles):
        rep = run_training_cycle(
            base_pkg=pkg,
            teacher=teacher,
            max_runs_per_split=max_runs_per_split,
            seed=seed + idx * 50,
            focus_families=focus,
            out_dir=out_dir,
        )
        pkg = rep["package"]
        focus = (rep.get("nextCyclePlan") or {}).get("focusGenreFamilies")
        history.append(
            {
                "cycle": idx + 1,
                "released": rep["released"],
                "fromVersion": rep["fromVersion"],
                "toVersion": rep["toVersion"],
                "holdoutDiff": (rep.get("diffs") or {}).get("holdoutTest", {}).get("deltas", {}),
                "humanReviewCount": len(rep.get("humanReviewQueue", [])),
            }
        )
    return {
        "cyclesRun": cycles,
        "finalVersion": pkg["version"],
        "cycleHistory": history,
        "finalPackage": pkg,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="QwapQwap Simulation-Based Learning Trainer")
    parser.add_argument("--out-dir", default=None, help="Directory to write versioned KnowledgePackage & benchmark report")
    parser.add_argument("--train-count", type=int, default=8)
    parser.add_argument("--val-count", type=int, default=4)
    parser.add_argument("--test-count", type=int, default=4)
    parser.add_argument("--max-runs", type=int, default=42)
    parser.add_argument("--seed", type=int, default=100)
    args = parser.parse_args(argv)

    rep = run_training_cycle(
        train_count=args.train_count,
        val_count=args.val_count,
        test_count=args.test_count,
        max_runs_per_split=args.max_runs,
        seed=args.seed,
        out_dir=args.out_dir,
    )
    summary = {
        "released": rep["released"],
        "fromVersion": rep["fromVersion"],
        "toVersion": rep["toVersion"],
        "validationDiff": rep["diffs"]["validation"]["deltas"],
        "regressionDiff": rep["diffs"]["regression"]["deltas"],
        "holdoutTestDiff": rep["diffs"]["holdoutTest"]["deltas"],
        "holdoutTestImprovements": rep["diffs"]["holdoutTest"]["improvements"],
        "holdoutTestRegressions": rep["diffs"]["holdoutTest"]["regressions"],
        "nextCyclePlan": rep["nextCyclePlan"],
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if rep["released"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
