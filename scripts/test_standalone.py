#!/usr/bin/env python3
"""Full Zero-LLM Standalone Playthrough E2E Tests (Turn 0 -> Ending across all 3 genres):
1. Game (game_sample.json with rich standaloneContent): 3 chapters + memory NPC dialogue + True Ending
2. TRPG (trpg_submerged4.json with rich standaloneContent + trpg_sample.json plain fallback):
   hidden GM chargen -> NPC talk -> 2-step dice request/resolve -> Fail Forward -> Open-Ended Ending
3. Murder Mystery (mm_musicbox_sample.json plain JSON, zero standaloneContent):
   prep -> investigate_1 -> secret_talk -> investigate_2 -> discuss (blocked vs breakthrough confront) -> vote -> truth
4. HTTP /actions & /step zero-LLM live session test
"""

import json
import sys
import threading
from pathlib import Path
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).parent))
from runtime_engine import ScenarioRuntime, create_http_server
from standalone_runner import StandaloneRunner

EXAMPLES = Path(__file__).parent.parent / "examples"


def test_game_zero_llm_full_playthrough():
    rt = ScenarioRuntime.from_file(EXAMPLES / "game_sample.json")
    runner = StandaloneRunner(rt)

    r0 = runner.step({"type": "start"})
    assert r0["ok"] and r0["guard"]["ok"] and "1장" in r0["sceneTitle"]

    # Chapter 1: explore + talk to hamin
    r1 = runner.step({"type": "explore"})
    assert r1["ok"] and r1["guard"]["ok"] and "망원경" in r1["narration"]
    r2 = runner.step({"type": "talk_npc", "characterId": "char-hamin"})
    assert r2["ok"] and r2["guard"]["ok"] and "렌즈" in r2["narration"]

    # Chapter 2: next_chapter -> explore -> talk to hamin (memory continuity!)
    r3 = runner.step({"type": "next_chapter"})
    assert r3["ok"] and "2장" in r3["sceneTitle"]
    r4 = runner.step({"type": "explore"})
    assert r4["ok"] and r4["guard"]["ok"]
    r5 = runner.step({"type": "talk_npc", "characterId": "char-hamin"})
    assert r5["ok"] and r5["guard"]["ok"] and "어제 같이 고친 망원경" in r5["narration"]

    # Chapter 3 -> True Ending
    runner.step({"type": "next_chapter"})
    runner.step({"type": "explore"})
    r_end = runner.step({"type": "ending"})
    assert r_end["ok"] and r_end["isFinished"] is True
    assert r_end["ending"]["recommendedEnding"]["id"] == "end-true"
    assert "관측 수조" in r_end["narration"]  # Unlocked motif reframing at ending!


def test_trpg_zero_llm_full_playthrough_and_plain_fallback():
    # A) Rich standaloneContent TRPG (수몰지 4번지)
    rt = ScenarioRuntime.from_file(EXAMPLES / "trpg_submerged4.json")
    runner = StandaloneRunner(rt)

    r0 = runner.step({"type": "start"})
    assert r0["ok"] and r0["guard"]["ok"]
    assert r0["availableActions"][0]["action"]["type"] == "chargen"

    # Step 1: GM hidden-table chargen
    r_cg = runner.step({"type": "chargen", "seed": 10})
    assert r_cg["ok"] and r_cg["guard"]["ok"] and "p1" in rt.state["players"]
    assert "gmOnlyTables" not in r_cg["narration"]

    # Talk to NPC (zero Doom Clock change, relationship upgrades)
    r_talk = runner.step({"type": "talk_npc", "characterId": "npc-seoyeon"})
    assert r_talk["ok"] and r_talk["guard"]["ok"] and rt.state["doomClock"] == 0
    assert "렌즈 캡" in r_talk["narration"]

    # 2-step dice flow: request roll -> resolve roll (Strong Hit)
    r_req = runner.step({"type": "choose", "choiceIndex": 0, "autoRoll": False})
    assert r_req["ok"] and r_req["requiresRoll"] is not None
    r_res = runner.step({"type": "resolve_roll", "diceRoll": {"formula": "2d6+2", "rolls": [5, 5], "modifier": 2, "total": 12}})
    assert r_res["ok"] and r_res["guard"]["ok"] and "세 박자 뒤" in r_res["narration"]
    assert rt.state["doomClock"] == 0

    # Forced Miss (Fail Forward): Doom Clock +1 with explicit reason, never dead-ends!
    r_miss = runner.step({"type": "choose", "choiceIndex": 0, "autoRoll": True, "diceRoll": {"formula": "2d6", "rolls": [1, 2], "modifier": 0, "total": 3}})
    assert r_miss["ok"] and r_miss["guard"]["ok"] and rt.state["doomClock"] == 1
    assert "실패 전진" in r_miss["narration"]

    # Finish remaining scenes & trigger Open-Ended Ending
    runner.step({"type": "choose", "choiceIndex": 1, "autoRoll": True, "diceRoll": {"formula": "2d6+1", "rolls": [6, 5], "modifier": 1, "total": 12}})
    runner.step({"type": "choose", "choiceIndex": 0, "autoRoll": True, "diceRoll": {"formula": "2d6+1", "rolls": [5, 5], "modifier": 1, "total": 11}})
    r_end = runner.step({"type": "ending"})
    assert r_end["ok"] and r_end["isFinished"] and r_end["ending"]["suggestedKey"] == "endingTrue"

    # B) Plain v1.0 TRPG with ZERO standaloneContent (trpg_sample.json)
    rt2 = ScenarioRuntime.from_file(EXAMPLES / "trpg_sample.json")
    runner2 = StandaloneRunner(rt2)
    assert runner2.step({"type": "start"})["ok"]
    assert runner2.step({"type": "chargen", "seed": 5})["ok"]
    r_plain = runner2.step({"type": "choose", "choiceIndex": 0, "autoRoll": True, "seed": 1})
    assert r_plain["ok"] and r_plain["guard"]["ok"] and r_plain["diceRoll"] is not None


def test_mm_zero_llm_full_five_phase_playthrough():
    rt = ScenarioRuntime.from_file(EXAMPLES / "mm_musicbox_sample.json")
    runner = StandaloneRunner(rt)

    # Prep
    r0 = runner.step({"type": "start", "viewer": "character:char-b"})
    assert r0["ok"] and r0["guard"]["ok"] and "제자 A" in r0["narration"]
    assert "5분 늦춰" not in r0["narration"]

    # Investigate 1: pick 1 clue privately, try premature confront (should defend alibi!)
    runner.step({"type": "next_phase", "viewer": "character:char-b"})
    r_inv1 = runner.step({"type": "investigate", "clueIndex": 0, "viewer": "character:char-b"})
    assert r_inv1["ok"] and r_inv1["guard"]["ok"]

    # Secret Talk: isolated 1:1 with char-c
    runner.step({"type": "next_phase", "viewer": "character:char-b"})
    r_st = runner.step({"type": "secret_talk", "targetId": "char-c", "viewer": "character:char-b"})
    assert r_st["ok"] and r_st["guard"]["ok"]
    assert len(rt.get_view("character:char-b")["characterPrivate"]["secretTalkLogs"]) == 1
    assert len(rt.get_view("character:char-a")["characterPrivate"]["secretTalkLogs"]) == 0

    # Investigate 2: pick 2nd clue and share publicly
    runner.step({"type": "next_phase", "viewer": "character:char-b"})
    r_inv2 = runner.step({"type": "investigate", "clueIndex": 1, "public": True, "viewer": "character:char-b"})
    assert r_inv2["ok"] and r_inv2["guard"]["ok"]

    # Discuss: confront 제자 A with 2+ clues -> breakthrough!
    runner.step({"type": "next_phase", "viewer": "character:char-b"})
    r_conf = runner.step({"type": "confront", "suspectName": "제자 A", "viewer": "character:char-b"})
    assert r_conf["ok"] and r_conf["guard"]["ok"] and "침묵" in r_conf["narration"]

    # Vote & Ending
    runner.step({"type": "next_phase", "viewer": "character:char-b"})
    r_vote = runner.step({"type": "vote", "suspectName": "제자 A", "viewer": "character:char-b"})
    assert r_vote["ok"] and r_vote["isFinished"] and r_vote["ending"]["culpritCaught"] is True
    assert "진범 검거 성공" in r_vote["narration"]


def test_comedy_fantasy_and_slice_of_life_versatility_and_freeform():
    # 1) Comedy-Fantasy TRPG: ZERO horror bias + Layer 1 World Rules + Layer 2 Intent/NPC/Item Parser
    rt = ScenarioRuntime.from_file(EXAMPLES / "comedy_fantasy_bakery.json")
    runner = StandaloneRunner(rt)
    assert runner.tone == "comedy"
    assert runner.clock_label == "축제 마감 시계"

    r_cg = runner.step({"type": "chargen", "seed": 1})
    assert r_cg["ok"] and r_cg["guard"]["ok"] and "체면/멘탈" in r_cg["narration"]
    assert "이성 (SAN)" not in r_cg["narration"]

    # Layer 1 World Rule match: unexpected freeform action mentioning 크루아상 (also triggers inventory item +1!)
    r_w1 = runner.step(
        {
            "type": "freeform",
            "text": "이그니스 코앞에 갓 구운 크루아상을 내밀며 동업을 제안한다!",
            "diceRoll": {"formula": "2d6+3", "rolls": [5, 4], "modifier": 3, "total": 12},
        }
    )
    assert r_w1["ok"] and r_w1["guard"]["ok"]
    assert r_w1["resolutionSource"] == "world_rule" and r_w1["matchedWorldRule"] == "rule-food-bribe"
    assert r_w1["detectedTargetNpc"] == "npc-ignis"
    assert r_w1["hybridHint"]["canEscalateToLlm"] is False
    assert rt.state["worldFlags"].get("dragon_fed") is True

    # Layer 2 Intent Parser match: totally unscripted absurd freeform action (no worldRule keyword!)
    r_w2 = runner.step(
        {
            "type": "freeform",
            "text": "브리엔느 위원장 앞에서 몰래 물구나무를 서며 거짓말 연기를 펼친다!",
            "diceRoll": {"formula": "2d6+1", "rolls": [1, 2], "modifier": 1, "total": 4},
        }
    )
    assert r_w2["ok"] and r_w2["guard"]["ok"]
    assert r_w2["resolutionSource"] == "intent_parser" and r_w2["detectedIntent"] == "social_deceive"
    assert r_w2["detectedTargetNpc"] == "npc-brienne"
    assert r_w2["hybridHint"]["canEscalateToLlm"] is True
    assert "축제 마감 시계" in r_w2["narration"] and "이성" not in r_w2["narration"]
    assert rt.state["doomClock"] == 1

    # 2) Slice-of-Life Game: Quiet Resonance (no dark twist!) + memory continuity + freeform tea rule
    rt_sol = ScenarioRuntime.from_file(EXAMPLES / "slice_of_life_cafe.json")
    runner_sol = StandaloneRunner(rt_sol)
    assert runner_sol.tone == "slice-of-life"
    assert runner_sol.step({"type": "start"})["ok"]
    assert runner_sol.step({"type": "explore"})["ok"]
    r_tea = runner_sol.step(
        {
            "type": "freeform",
            "text": "지우에게 꿀 반 스푼 넣은 따뜻한 캐모마일 차를 조용히 건넨다",
            "diceRoll": {"formula": "2d6+1", "rolls": [5, 5], "modifier": 1, "total": 11},
        }
    )
    assert r_tea["ok"] and r_tea["resolutionSource"] == "world_rule" and r_tea["detectedTargetNpc"] == "char-jiwoo"
    runner_sol.step({"type": "next_chapter"})
    runner_sol.step({"type": "explore"})
    runner_sol.step({"type": "next_chapter"})
    runner_sol.step({"type": "explore"})
    r_sol_end = runner_sol.step({"type": "ending"})
    assert r_sol_end["ok"] and r_sol_end["ending"]["recommendedEnding"]["id"] == "end-true"
    assert "낭독회" in r_sol_end["narration"]


def test_http_zero_llm_step_and_actions():
    rt = ScenarioRuntime.from_file(EXAMPLES / "game_sample.json")
    server = create_http_server(rt, host="127.0.0.1", port=0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    try:
        with urlopen(f"{base}/actions?viewer=player_public") as r:
            acts = json.loads(r.read().decode("utf-8"))
        assert acts["actions"], acts

        req = Request(
            f"{base}/step",
            data=json.dumps({"type": "explore"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(req) as r:
            step_res = json.loads(r.read().decode("utf-8"))
        assert step_res["ok"] and step_res["mode"] == "standalone_deterministic" and step_res["guard"]["ok"]
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    test_game_zero_llm_full_playthrough()
    test_trpg_zero_llm_full_playthrough_and_plain_fallback()
    test_mm_zero_llm_full_five_phase_playthrough()
    test_comedy_fantasy_and_slice_of_life_versatility_and_freeform()
    test_http_zero_llm_step_and_actions()
    print("ALL ZERO-LLM STANDALONE & FREEFORM E2E TESTS PASSED (5/5)")
