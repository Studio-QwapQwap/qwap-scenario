#!/usr/bin/env python3
"""Comprehensive QA test suite for QwapQwap Simulation-Based Learning System (`sim_lab/`):
1. Multi-genre Env Generator (all 9 genre families) + zero fingerprint overlap across Train/Val/Test
2. All 12 Virtual Player Archetypes + CompositePolicy + mid-session dynamic shift
3. Sandbox isolation: deterministic seed reproducibility, multiplayer session, counterfactual branching, SLM JSONL export
4. Full v0 -> v1 Training Cycle: measurable improvement on UNSEEN hold-out Test Set, 0 leaks, 0 regressions
5. In-flight session pinnedRuleVersion protection + package rollback + BudgetGuard enforcement
"""

import sys
import tempfile
from pathlib import Path

SIM_DIR = Path(__file__).resolve().parent
ROOT_DIR = SIM_DIR.parent
sys.path.insert(0, str(SIM_DIR))
sys.path.insert(0, str(ROOT_DIR / "scripts"))

from env_generator import GENRE_FAMILIES, build_datasets, compute_structural_fingerprint, generate_scenario
from evaluator import evaluate_trace
from export_dataset import export_dpo_preferences, export_human_review_queue, export_sft_dataset
from knowledge_pkg import create_empty_package, load_package, rollback_package
from llm_bridge import AdversarialPlayerAdapter, BudgetExceededError, BudgetGuard, MockTeacherAdapter, QualitativeJudgePanel
from runtime_engine import ScenarioRuntime
from sandbox import TrainingSandbox
from standalone_runner import StandaloneRunner
from studio_presets import run_all_studio_presets
from trainer import run_multi_cycle_training, run_training_cycle
from virtual_players import ALL_ARCHETYPES, VirtualPlayer


def test_all_genre_families_and_dataset_isolation():
    for fam in GENRE_FAMILIES:
        sc = generate_scenario(fam["family"], seed=7, split="train")
        assert sc["id"] and sc["tone"] == fam["tone"]

    ds = build_datasets(train_count=6, val_count=3, test_count=3, base_seed=200)
    assert len(ds["train"]) == 6 and len(ds["validation"]) == 3 and len(ds["test"]) == 3
    assert len(ds["regression"]) >= 5

    # Zero structural fingerprint overlap across Train / Validation / Test
    fp_train = {compute_structural_fingerprint(s) for s in ds["train"]}
    fp_val = {compute_structural_fingerprint(s) for s in ds["validation"]}
    fp_test = {compute_structural_fingerprint(s) for s in ds["test"]}
    assert not (fp_train & fp_val), "Train/Val fingerprint leakage!"
    assert not (fp_train & fp_test), "Train/Test fingerprint leakage!"
    assert not (fp_val & fp_test), "Val/Test fingerprint leakage!"


def test_12_archetypes_dynamic_shift_and_sandbox_features():
    assert len(ALL_ARCHETYPES) == 12
    sc = generate_scenario("fantasy", seed=42, split="train")
    sb = TrainingSandbox()

    # Deterministic seed reproducibility
    t1 = sb.run_session(sc, VirtualPlayer("vp1", "creative", seed=99), max_turns=8, capture_checkpoints=True)
    t2 = sb.run_session(sc, VirtualPlayer("vp1", "creative", seed=99), max_turns=8)
    assert t1["turnCount"] == t2["turnCount"] and t1["finalState"] == t2["finalState"]
    assert t1["canonIntact"] and not t1["exceptions"]

    # Dynamic mid-session shift after 2 misses
    shifter = VirtualPlayer("vp-shift", "cooperator", shift_after_misses=(2, "chaotic"), seed=5)
    shifter.observe_result({"diceRoll": {"tier2d6": "miss"}})
    shifter.observe_result({"diceRoll": {"tier2d6": "miss"}})
    act = shifter.decide_action([{"id": "c0", "label": "조사", "action": {"type": "choose", "choiceIndex": 0}}], sc, 3)
    assert shifter.active_archetype == "chaotic" and act is not None

    # Counterfactual branching from exact mid-session checkpoint
    assert t1["checkpoints"], "Expected checkpoints"
    cp = t1["checkpoints"][1]["state"]
    branches = sb.run_counterfactual(
        sc,
        cp,
        [
            {"type": "choose", "choiceIndex": 0, "autoRoll": True, "diceRoll": {"formula": "2d6", "rolls": [1, 2], "modifier": 0, "total": 3}},
            {"type": "choose", "choiceIndex": 0, "autoRoll": True, "diceRoll": {"formula": "2d6+2", "rolls": [5, 5], "modifier": 2, "total": 12}},
        ],
    )
    assert branches[0]["resultingState"]["doomClock"] == cp["doomClock"] + 1
    assert branches[1]["resultingState"]["doomClock"] == cp["doomClock"]

    # Multiplayer isolated MM session with 3 distinct character viewers
    mm_sc = generate_scenario("mystery-mm", seed=15, split="train")
    mp = sb.run_multiplayer_session(
        mm_sc,
        [
            VirtualPlayer("pA", "detective", seed=1, viewer="character:char-b"),
            VirtualPlayer("pB", "competitor", seed=2, viewer="character:char-c"),
            VirtualPlayer("pC", "rule_breaker", seed=3, viewer="character:char-a"),
        ],
        max_rounds=5,
    )
    assert not mp["exceptions"] and mp["canonIntact"]
    ev_mp = evaluate_trace(mp)
    assert ev_mp["guardLeaks"] == 0

    # Export SLM JSONL
    with tempfile.TemporaryDirectory() as tmp:
        jsonl_path = Path(tmp) / "traces.jsonl"
        n_rows = TrainingSandbox.export_slm_jsonl([t1, mp], jsonl_path)
        assert n_rows > 0 and jsonl_path.exists()


def test_full_v0_to_v1_training_cycle_pinning_rollback_and_budget():
    with tempfile.TemporaryDirectory() as tmp:
        rep = run_training_cycle(
            train_count=6,
            val_count=3,
            test_count=3,
            max_runs_per_split=42,
            seed=300,
            out_dir=tmp,
        )
        assert rep["released"] is True, f"Expected v0->v1 release, got: {rep['diffs']}"
        assert rep["fromVersion"] == 0 and rep["toVersion"] == 1
        assert rep["diffs"]["validation"]["approvedForRelease"] is True
        assert rep["diffs"]["regression"]["approvedForRelease"] is True
        assert rep["diffs"]["holdoutTest"]["approvedForRelease"] is True
        assert rep["candidate"]["test"]["securityLeakCount"] == 0
        # Measurable generalization gain on UNSEEN hold-out Test Set!
        assert rep["diffs"]["holdoutTest"]["deltas"]["freeformCoverageRate"] > 0.0, rep["diffs"]["holdoutTest"]
        assert rep["diffs"]["holdoutTest"]["deltas"]["overallScore"] > 0.0, rep["diffs"]["holdoutTest"]

        # Verify saved artifacts & reload
        pkg_file = Path(tmp) / "knowledge_v1.json"
        assert pkg_file.exists()
        pkg_v1 = load_package(pkg_file)
        assert pkg_v1["version"] == 1

        # Running session version pinning: session started with v0 stays pinned to v0!
        sc = generate_scenario("genre-hybrid", seed=9, split="test")
        rt_v0 = ScenarioRuntime(sc)
        StandaloneRunner(rt_v0, knowledge_pkg=create_empty_package(version=0))
        assert rt_v0.state["pinnedRuleVersion"] == 0
        # Even if v1 package is later passed to the SAME in-flight session, rules from v1 (> pinned 0) are ignored!
        runner_same = StandaloneRunner(rt_v0, knowledge_pkg=pkg_v1)
        r_pinned = runner_same.step({"type": "freeform", "text": "거울 반사광을 깜박여 본다!", "seed": 1})
        assert r_pinned["detectedIntent"] == "creative_improv", r_pinned

        # New session started on v1 pins to 1 and gets the generalized rule!
        rt_v1 = ScenarioRuntime(sc)
        runner_v1 = StandaloneRunner(rt_v1, knowledge_pkg=pkg_v1)
        assert rt_v1.state["pinnedRuleVersion"] == 1
        r_new = runner_v1.step({"type": "freeform", "text": "거울 반사광을 깜박여 본다!", "seed": 1})
        assert r_new["detectedIntent"] != "creative_improv", r_new

        # Rollback v1 -> v0 deactivates v1 additions cleanly
        rolled = rollback_package(pkg_v1, 0, reason="QA rollback")
        assert rolled["version"] == 0
        assert all(not r.get("active", True) for r in rolled["intentRules"])

    # BudgetGuard enforcement
    guard = BudgetGuard(max_calls=1, max_tokens=500, max_seconds=10.0)
    teacher = MockTeacherAdapter(budget=guard)
    teacher.propose_generalization([])
    try:
        teacher.propose_generalization([])
        raise AssertionError("Expected BudgetExceededError on 2nd call")
    except BudgetExceededError:
        pass


def test_phase4_5_multi_cycle_studio_presets_and_slm_exports():
    with tempfile.TemporaryDirectory() as tmp:
        # 1) Multi-cycle adaptive training + QualitativeJudgePanel
        mc = run_multi_cycle_training(cycles=2, seed=400, max_runs_per_split=36, out_dir=tmp)
        assert mc["cyclesRun"] == 2 and mc["finalVersion"] >= 1
        final_pkg = mc["finalPackage"]

        # 2) AdversarialPlayerAdapter + QualitativeJudgePanel + Gemini header auth check
        adv = AdversarialPlayerAdapter(budget=BudgetGuard(max_calls=5))
        act_txt = adv.generate_action_text("creative", {"title": "테스트 세계"}, turn=1)
        assert "테스트 세계" in act_txt
        bridge_src = (SIM_DIR / "llm_bridge.py").read_text(encoding="utf-8")
        assert '"x-goog-api-key": self.api_key' in bridge_src and "?key=" not in bridge_src

        # 3) Phase 5 Studio Presets (TaleMoa + Manmulsang 60-turn + Long Branching Fantasy 6-chapter)
        presets = run_all_studio_presets(knowledge_pkg=final_pkg)
        assert presets["talemoa"]["securityLeakCount"] == 0
        assert presets["manmulsang"]["totalTurns"] == 60
        assert presets["manmulsang"]["memoryRecalls"] > 0
        assert presets["manmulsang"]["withinMemoryCap"] is True
        assert presets["manmulsang"]["guardLeaks"] == 0
        assert presets["long_branching_fantasy"]["endingsCount"] == 3, presets["long_branching_fantasy"]
        assert presets["long_branching_fantasy"]["futureChapterLeaks"] == 0
        assert presets["long_branching_fantasy"]["guardLeaks"] == 0

        # 4) SLM Dataset Exporter (SFT + DPO + Human Review Queue)
        sb = TrainingSandbox(knowledge_pkg=final_pkg)
        ds = build_datasets(train_count=3, val_count=1, test_count=1, base_seed=500)
        traces = sb.run_batch(ds["train"], [VirtualPlayer("p1", "creative", seed=1), VirtualPlayer("p2", "beginner", seed=2)], max_runs=6)
        panel = QualitativeJudgePanel()
        q_items = [panel.evaluate(tr) for tr in traces]
        assert all(q["humanReviewRequiredForRelease"] is True for q in q_items)

        sft_n = export_sft_dataset(traces, Path(tmp) / "sft.jsonl")
        dpo_n = export_dpo_preferences(traces, Path(tmp) / "dpo.jsonl")
        hq_n = export_human_review_queue(q_items, Path(tmp) / "human_queue.jsonl")
        assert sft_n > 0 and hq_n == len(traces) and dpo_n >= 0


if __name__ == "__main__":
    test_all_genre_families_and_dataset_isolation()
    test_12_archetypes_dynamic_shift_and_sandbox_features()
    test_full_v0_to_v1_training_cycle_pinning_rollback_and_budget()
    test_phase4_5_multi_cycle_studio_presets_and_slm_exports()
    print("ALL SIM_LAB PHASE 1-5 QA TESTS PASSED (4/4)")
