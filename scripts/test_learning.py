#!/usr/bin/env python3
"""Comprehensive QA tests for scripts/learning_engine.py covering all 5 Phases:
1. 4-Layer separation: Canon immutability, Session isolation, Spoiler/Secret scrubbing
2. Zero-LLM continual learning loop: Play -> Mine -> Validate -> Approve -> Zero-LLM Reuse -> Rollback
3. LLM-hybrid proposal safety gate: unvalidated/spoiler/meta proposals blocked; valid proposals reusable offline
4. Long-term multi-session NPC memory (만물상-style), anti-repetition, explicit vs inferred, opt-out & reset
5. Dice fairness (learning never alters dice odds or thresholds) + Quality Diagnostics
6. Live HTTP /learning/* endpoints E2E
"""

import copy
import json
import sys
import tempfile
import threading
from pathlib import Path
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).parent))
from learning_engine import ExperienceStore, LearningCoordinator, PlayerProfileStore
from runtime_engine import ScenarioRuntime, create_http_server, roll_dice
from standalone_runner import StandaloneRunner

EXAMPLES = Path(__file__).parent.parent / "examples"


def test_zero_llm_mine_validate_approve_reuse_and_rollback():
    with tempfile.TemporaryDirectory() as tmpdir:
        p_path = Path(tmpdir) / "player.json"
        e_path = Path(tmpdir) / "exp.json"
        ps = PlayerProfileStore.from_file(p_path)
        es = ExperienceStore.from_file(e_path)
        coord = LearningCoordinator(ps, es)

        rt = ScenarioRuntime.from_file(EXAMPLES / "comedy_fantasy_bakery.json")
        canon_before = copy.deepcopy(rt.scenario["canon"])
        runner = StandaloneRunner(rt, learning=coord)

        runner.step({"type": "chargen", "seed": 1})

        # Unscripted creative action repeated across turns -> falls to intent_parser
        r1 = runner.step({"type": "freeform", "text": "종이비행기를 접어 하늘로 날린다!", "seed": 10})
        r2 = runner.step({"type": "freeform", "text": "종이비행기를 다시 던져 시선을 끈다!", "seed": 11})
        assert r1["resolutionSource"] == "intent_parser"
        assert r2["resolutionSource"] == "intent_parser"

        # Zero-LLM pattern mining drafts a generalized candidate
        mined = es.mine_candidates(min_count=2)
        assert any("종이비행기" in c["rule"]["keywords"] for c in mined), mined
        cand_id = next(c["candidateId"] for c in mined if "종이비행기" in c["rule"]["keywords"])

        # Before approval, candidate MUST NOT be active!
        assert es.search_approved_rules("종이비행기를 날린다", tone="comedy") is None

        # Validate -> Approve -> Version increments to 1
        v_cand = es.validate_candidate(cand_id, scenario=rt.scenario)
        assert v_cand["status"] == "validated" and v_cand["validationReport"]["ok"]
        approved = es.approve_candidate(cand_id, reviewer="creator")
        assert approved["version"] == 1

        # Fresh Session (100% Zero-LLM offline, reloaded from disk!) immediately reuses learned rule!
        es_reloaded = ExperienceStore.from_file(e_path)
        coord2 = LearningCoordinator(PlayerProfileStore.from_file(p_path), es_reloaded)
        rt2 = ScenarioRuntime.from_file(EXAMPLES / "comedy_fantasy_bakery.json")
        runner2 = StandaloneRunner(rt2, learning=coord2)
        runner2.step({"type": "chargen", "seed": 2})

        r3 = runner2.step({"type": "freeform", "text": "종이비행기를 다리 위로 날려 보낸다!", "seed": 12})
        assert r3["resolutionSource"] == "learned_rule", r3
        assert r3["hybridHint"]["canEscalateToLlm"] is False

        # Rollback to version 0 cleanly deactivates learned rule and records audit log
        rb = es_reloaded.rollback(0, reason="QA rollback test")
        assert rb["toVersion"] == 0 and len(rb["deactivatedRuleIds"]) == 1
        assert es_reloaded.search_approved_rules("종이비행기를 날린다", tone="comedy") is None

        # Layer A immutability: Canon was NEVER mutated!
        assert rt.scenario["canon"] == canon_before


def test_llm_hybrid_safety_gate_and_secret_scrubbing():
    es = ExperienceStore()
    ps = PlayerProfileStore()
    game_sc = json.loads((EXAMPLES / "game_sample.json").read_text(encoding="utf-8-sig"))

    # Spoiler / Secret scrubbing in PlayerProfileStore
    assert ps.add_long_term_memory("game-sample-01", "사실 이곳은 관측 수조였다", npc_id="char-hamin", scenario=game_sc) is False
    assert ps.add_long_term_memory("game-sample-01", "괴이 법칙을 실험했다", npc_id="char-hamin", scenario=game_sc) is False
    assert ps.add_long_term_memory("game-sample-01", "하민과 망원경 렌즈를 함께 닦았다", npc_id="char-hamin", scenario=game_sc) is True
    # Deduplication check
    assert ps.add_long_term_memory("game-sample-01", "하민과 망원경 렌즈를 함께 닦았다", npc_id="char-hamin", scenario=game_sc) is False
    assert len(ps.data["longTermMemories"]) == 1

    # LLM proposes unsafe rule leaking spoiler -> MUST be rejected & unapprovable!
    bad_cand = es.propose_candidate(
        {
            "id": "llm-bad-rule",
            "label": "불안전 제안",
            "keywords": ["망원경"],
            "stat": "관찰",
            "strongHit": "관측 수조의 비밀이 드러납니다!",
        },
        source="llm_hybrid_proposal",
    )
    v_bad = es.validate_candidate(bad_cand["candidateId"], scenario=game_sc)
    assert v_bad["status"] == "rejected" and not v_bad["validationReport"]["ok"]
    try:
        es.approve_candidate(bad_cand["candidateId"])
        raise AssertionError("Rejected candidate must not be approvable!")
    except ValueError:
        pass

    # Clean LLM proposal -> validated -> approved -> works offline in Zero-LLM!
    good_cand = es.propose_candidate(
        {
            "id": "llm-telescope-polish",
            "label": "렌즈 세밀 점검",
            "keywords": ["렌즈", "망원경"],
            "stat": "관찰",
            "strongHit": "깨끗이 닦은 렌즈 너머로 평소에 놓쳤던 미세한 빛의 궤적이 선명하게 잡힙니다.",
        },
        source="llm_hybrid_proposal",
        tone="drama",
    )
    assert es.validate_candidate(good_cand["candidateId"], scenario=game_sc)["status"] == "validated"
    es.approve_candidate(good_cand["candidateId"])
    assert es.search_approved_rules("망원경 렌즈를 살펴본다", tone="drama") is not None


def test_long_term_memory_anti_repetition_opt_out_and_dice_fairness():
    ps = PlayerProfileStore()
    es = ExperienceStore()
    coord = LearningCoordinator(ps, es)

    # Session 1 in Slice-of-Life Cafe (만물상-style long-term relationship memory)
    rt1 = ScenarioRuntime.from_file(EXAMPLES / "slice_of_life_cafe.json")
    runner1 = StandaloneRunner(rt1, learning=coord)
    runner1.step({"type": "start"})
    runner1.step({"type": "talk_npc", "characterId": "char-jiwoo"})
    assert len(ps.recall_memories(scenario_id="game-slice-of-life-cafe-01", npc_id="char-jiwoo")) == 1

    # Session 2 recalls long-term memory with char-jiwoo!
    rt2 = ScenarioRuntime.from_file(EXAMPLES / "slice_of_life_cafe.json")
    runner2 = StandaloneRunner(rt2, learning=coord)
    r_recall = runner2.step({"type": "talk_npc", "characterId": "char-jiwoo"})
    assert "장기 기억 회상" in r_recall["narration"], r_recall["narration"]

    # Anti-repetition check when exact same turn repeats
    r_rep = runner2.step({"type": "talk_npc", "characterId": "char-jiwoo"})
    assert r_rep.get("antiRepetitionApplied") is True

    # Opt-out disable learning: turns no longer recorded
    ps.update_explicit({"enabled": False})
    turns_before = ps.data["inferred"]["totalTurns"]
    runner2.step({"type": "explore"})
    assert ps.data["inferred"]["totalTurns"] == turns_before

    # Explicit preference vs reset
    ps.update_explicit({"enabled": True, "preferredDensity": "novel"})
    assert runner2.density == "novel"
    ps.reset(keep_explicit=True)
    assert ps.data["inferred"]["totalTurns"] == 0 and ps.data["explicit"]["preferredDensity"] == "novel"

    # Dice fairness: 10 recorded misses NEVER alter deterministic roll_dice output!
    baseline_roll = roll_dice("2d6+1", seed=99)
    for _ in range(10):
        es.record_turn_telemetry(genre="trpg", tone="horror", dice_tier="miss")
    after_roll = roll_dice("2d6+1", seed=99)
    assert baseline_roll == after_roll
    qual = es.analyze_quality()
    assert qual["missRate"] > 0.55 and any("실패율" in rec for rec in qual["recommendations"])


def test_http_learning_endpoints():
    with tempfile.TemporaryDirectory() as tmpdir:
        ps = PlayerProfileStore.from_file(Path(tmpdir) / "player.json")
        es = ExperienceStore.from_file(Path(tmpdir) / "exp.json")
        coord = LearningCoordinator(ps, es)
        rt = ScenarioRuntime.from_file(EXAMPLES / "comedy_fantasy_bakery.json")
        server = create_http_server(rt, host="127.0.0.1", port=0, learning=coord)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{port}"

        def post(path: str, payload: dict) -> dict:
            req = Request(
                f"{base}{path}",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(req) as r:
                return json.loads(r.read().decode("utf-8"))

        try:
            post("/step", {"type": "chargen", "seed": 1})
            post("/step", {"type": "freeform", "text": "비눗방울을 불어 드래곤을 웃긴다!", "seed": 1})
            post("/step", {"type": "freeform", "text": "비눗방울을 크게 불어 날린다!", "seed": 2})

            with urlopen(f"{base}/learning/profile") as r:
                prof = json.loads(r.read().decode("utf-8"))
            assert prof["inferred"]["totalTurns"] == 3

            mined = post("/learning/mine", {"minCount": 2})
            assert mined["minedCount"] >= 1
            cid = mined["candidates"][0]["candidateId"]

            val = post("/learning/validate", {"candidateId": cid})
            assert val["status"] == "validated"

            app = post("/learning/approve", {"candidateId": cid, "reviewer": "qa"})
            assert app["version"] == 1

            step_learned = post("/step", {"type": "freeform", "text": "비눗방울을 또 불어 본다!", "seed": 3})
            assert step_learned["resolutionSource"] == "learned_rule"

            with urlopen(f"{base}/learning/experience") as r:
                exp_view = json.loads(r.read().decode("utf-8"))
            assert exp_view["qualityReport"]["activeApprovedRules"] == 1

            rb = post("/learning/rollback", {"targetVersion": 0, "reason": "http rollback test"})
            assert rb["toVersion"] == 0
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    test_zero_llm_mine_validate_approve_reuse_and_rollback()
    test_llm_hybrid_safety_gate_and_secret_scrubbing()
    test_long_term_memory_anti_repetition_opt_out_and_dice_fairness()
    test_http_learning_endpoints()
    print("ALL CONTINUAL LEARNING & SAFETY QA TESTS PASSED (4/4)")
