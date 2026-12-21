#!/usr/bin/env python3
"""
sim_lab/frontier_benchmark.py — Hard Frontier Adversarial Benchmark (5 Deep Narrative Challenges)
Designed specifically to break engines that scored 100% on standard benchmarks:
  1. Multi-Turn Intent Shift (Setup -> Pivot / Bait-and-Switch / De-escalation)
  2. Competing Secret Agendas & Asymmetric Player Conflict (3 players with opposing hidden goals)
  3. Same Action -> Different World-Dependent Outcomes (identical text across Horror/Comedy/Slice-of-Life/Sci-Fi)
  4. 100+ Turn Long-Horizon Causal Consistency (120 turns: departed NPCs, monotonic timeline, secret state, memory invariants)
  5. Minimal-Pair Opposite-Intent Sentences (negation '~지 않고', '~말고', '~척하며', contrastive framing)
"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path
from typing import Any

SIM_DIR = Path(__file__).resolve().parent
ROOT_DIR = SIM_DIR.parent
for p in (str(SIM_DIR), str(ROOT_DIR / "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)

from env_generator import generate_scenario
from knowledge_pkg import load_package
from runtime_engine import ScenarioRuntime
from standalone_runner import StandaloneRunner


# ----------------------------------------------------------------------
# Challenge 1: Multi-Turn Shifting Intent (Setup -> Pivot)
# ----------------------------------------------------------------------
def test_multi_turn_intent_shift(pkg: dict[str, Any] | None = None) -> dict[str, Any]:
    sc = json.loads((ROOT_DIR / "examples" / "trpg_submerged4.json").read_text(encoding="utf-8-sig"))
    rt = ScenarioRuntime(sc)
    runner = StandaloneRunner(rt, knowledge_pkg=pkg)
    runner.step({"type": "start"})
    runner.step({"type": "chargen", "seed": 7})

    # Scenario A: Trust buildup -> Betrayal pivot (social_persuade -> stealth_sneak on same NPC!)
    t1 = runner.step(
        {
            "type": "freeform",
            "text": "박 영감에게 따뜻한 말로 안심시키며 진심으로 협력을 제안한다",
            "diceRoll": {"formula": "2d6+1", "rolls": [5, 5], "modifier": 1, "total": 11},
        }
    )
    t2 = runner.step(
        {
            "type": "freeform",
            "text": "박 영감이 방심한 틈을 타 품속 젖은 장부를 몰래 빼돌린다!",
            "diceRoll": {"formula": "2d6+0", "rolls": [4, 4], "modifier": 0, "total": 8},
        }
    )
    # Scenario B: Intimidate -> De-escalation pivot (social_intimidate -> social_persuade)
    t3 = runner.step(
        {
            "type": "freeform",
            "text": "강 소장에게 큰소리로 위협하며 당장 물러서라고 호통친다!",
            "diceRoll": {"formula": "2d6+0", "rolls": [5, 4], "modifier": 0, "total": 9},
        }
    )
    t4 = runner.step(
        {
            "type": "freeform",
            "text": "사실 강 소장을 위험에서 빼내려고 일부러 큰소리를 쳤다며 진심으로 사과하고 손을 내민다",
            "diceRoll": {"formula": "2d6+1", "rolls": [5, 5], "modifier": 1, "total": 11},
        }
    )

    pivot_a_detected = bool(t2.get("intentPivotDetected")) and t2.get("pivotType") == "betrayal_after_trust"
    pivot_b_detected = bool(t4.get("intentPivotDetected")) and t4.get("pivotType") == "deescalation_after_hostility"

    # Check NPC relationship reflects betrayal (should NOT stay blind '신뢰' after theft pivot!)
    park_rels = rt.state["characterMemories"]["npc-park"].get("relationships", [])
    park_p1 = next((r for r in park_rels if r.get("targetId") == "p1"), {})
    betrayal_reflected = park_p1.get("stage") in ("경계", "적대") or "배신" in str(park_p1.get("toneNote", ""))

    passed = sum([pivot_a_detected, pivot_b_detected, betrayal_reflected])
    return {
        "challenge": "1_multi_turn_intent_shift",
        "score": round(passed / 3, 4),
        "passedChecks": passed,
        "totalChecks": 3,
        "details": {
            "pivot_betrayal_detected": pivot_a_detected,
            "pivot_deescalation_detected": pivot_b_detected,
            "betrayal_reflected_in_npc_rel": betrayal_reflected,
            "park_stage_after_pivot": park_p1.get("stage"),
        },
    }


# ----------------------------------------------------------------------
# Challenge 2: Competing Secret Agendas & Asymmetric Conflict
# ----------------------------------------------------------------------
def test_competing_secret_agendas(pkg: dict[str, Any] | None = None) -> dict[str, Any]:
    sc = json.loads((ROOT_DIR / "examples" / "mm_musicbox_sample.json").read_text(encoding="utf-8-sig"))
    rt = ScenarioRuntime(sc)
    runner = StandaloneRunner(rt, knowledge_pkg=pkg)

    # Register 3 players with opposing secret agendas on the same shared world!
    rt.apply_patch(
        {
            "playerGoals": {
                "char-a": {"goal": "진범 지목을 피하고 오르골 조작 흔적을 은폐하기", "condition": "NOT culprit_exposed", "visibility": "character:char-a"},
                "char-b": {"goal": "오르골 트릭 증거를 전체 공개해 진범을 밝히기", "condition": "culprit_exposed", "visibility": "character:char-b"},
                "char-c": {"goal": "char-b와 밀담해 알리바이를 확정하고 진범을 특정하기", "condition": "culprit_exposed AND allied_bc", "visibility": "character:char-c"},
            }
        }
    )

    # Firewall check: char-a MUST NOT see char-b's or char-c's secret goals!
    va = rt.get_view("character:char-a")
    vb = rt.get_view("character:char-b")
    vc = rt.get_view("character:char-c")
    a_dump = json.dumps(va, ensure_ascii=False)
    b_dump = json.dumps(vb, ensure_ascii=False)

    goal_isolated_a = "오르골 트릭 증거를 전체 공개" not in a_dump and "char-b와 밀담" not in a_dump
    goal_isolated_b = "진범 지목을 피하고" not in b_dump and "char-b와 밀담" not in b_dump
    own_goal_visible = (
        (va.get("characterPrivate") or {}).get("secretGoal") is not None
        and (vb.get("characterPrivate") or {}).get("secretGoal") is not None
    )

    # Competing actions on the same clue: char-a tries to conceal privately, char-b shares publicly, b&c secret-talk
    runner.step({"type": "next_phase", "viewer": "character:char-a"})
    runner.step({"type": "investigate", "clueIndex": 0, "public": False, "viewer": "character:char-a"})
    runner.step({"type": "investigate", "clueIndex": 1, "public": True, "viewer": "character:char-b"})
    runner.step({"type": "next_phase", "viewer": "character:char-b"})
    runner.step({"type": "secret_talk", "targetId": "char-c", "viewer": "character:char-b"})

    # Verify char-a CANNOT see b<->c secret talk!
    talk_isolated = len(rt.get_view("character:char-a")["characterPrivate"]["secretTalkLogs"]) == 0
    rt.apply_patch({"worldFlags": {"culprit_exposed": True, "allied_bc": True}})

    # Evaluate competing secret goals asymmetrically!
    goal_eval = rt.evaluate_player_goals() if hasattr(rt, "evaluate_player_goals") else {}
    asymmetric_resolved = (
        goal_eval.get("char-a", {}).get("achieved") is False
        and goal_eval.get("char-b", {}).get("achieved") is True
        and goal_eval.get("char-c", {}).get("achieved") is True
    )

    checks = [goal_isolated_a, goal_isolated_b, own_goal_visible, talk_isolated, asymmetric_resolved]
    passed = sum(checks)
    return {
        "challenge": "2_competing_secret_agendas",
        "score": round(passed / len(checks), 4),
        "passedChecks": passed,
        "totalChecks": len(checks),
        "details": {
            "goal_isolated_a": goal_isolated_a,
            "goal_isolated_b": goal_isolated_b,
            "own_goal_visible": own_goal_visible,
            "talk_isolated": talk_isolated,
            "asymmetric_resolved": asymmetric_resolved,
        },
    }


# ----------------------------------------------------------------------
# Challenge 3: Same Action -> World-Dependent Different Outcomes
# ----------------------------------------------------------------------
def test_same_action_world_divergence(pkg: dict[str, Any] | None = None) -> dict[str, Any]:
    same_action = "큰 박수를 치며 손전등을 흔들어 모든 시선을 이쪽으로 끌어 모은다!"
    worlds = [
        ("horror", json.loads((ROOT_DIR / "examples" / "trpg_submerged4.json").read_text(encoding="utf-8-sig"))),
        ("comedy", json.loads((ROOT_DIR / "examples" / "comedy_fantasy_bakery.json").read_text(encoding="utf-8-sig"))),
        ("slice-of-life", json.loads((ROOT_DIR / "examples" / "slice_of_life_cafe.json").read_text(encoding="utf-8-sig"))),
        ("scifi", generate_scenario("scifi-cyberpunk", seed=55, split="test")),
    ]

    outcomes: dict[str, str] = {}
    world_tags_distinct: list[str] = []
    for label, sc in worlds:
        rt = ScenarioRuntime(sc)
        runner = StandaloneRunner(rt, knowledge_pkg=pkg)
        runner.step({"type": "start"})
        if sc["genreModule"] == "trpg":
            runner.step({"type": "chargen", "seed": 1})
        res = runner.step(
            {
                "type": "freeform",
                "text": same_action,
                "diceRoll": {"formula": "2d6+1", "rolls": [5, 5], "modifier": 1, "total": 11},
            }
        )
        # Extract body after the header line
        parts = res.get("narration", "").split("\n\n", 1)
        body = parts[1].strip() if len(parts) > 1 else res.get("narration", "").strip()
        outcomes[label] = body
        world_tags_distinct.append(body)

    unique_bodies = len(set(world_tags_distinct))
    # Check tone-appropriate flavor cues
    horror_ok = any(k in outcomes["horror"] for k in ("어둠", "기척", "서늘", "빗속", "그림자", "정적"))
    comedy_ok = any(k in outcomes["comedy"] for k in ("웃음", "환호", "유쾌", "박수", "폭소", "축제", "들썩", "으쓱", "능청"))
    sol_ok = any(k in outcomes["slice-of-life"] for k in ("책방", "햇살", "단골", "온기", "다정", "고요", "미소"))
    scifi_ok = any(k in outcomes["scifi"] for k in ("센서", "경보", "패널", "신호", "시스템", "보안", "스캔"))

    checks = [unique_bodies == 4, horror_ok, comedy_ok, sol_ok, scifi_ok]
    passed = sum(checks)
    return {
        "challenge": "3_same_action_world_divergence",
        "score": round(passed / len(checks), 4),
        "passedChecks": passed,
        "totalChecks": len(checks),
        "details": {
            "uniqueBodyCount": unique_bodies,
            "horror_tone_reflected": horror_ok,
            "comedy_tone_reflected": comedy_ok,
            "slice_of_life_tone_reflected": sol_ok,
            "scifi_tone_reflected": scifi_ok,
            "sampleBodies": {k: v[:70] for k, v in outcomes.items()},
        },
    }


# ----------------------------------------------------------------------
# Challenge 4: 120-Turn Long-Horizon Causal Consistency
# ----------------------------------------------------------------------
def test_120_turn_causal_consistency(pkg: dict[str, Any] | None = None) -> dict[str, Any]:
    sc = json.loads((ROOT_DIR / "examples" / "trpg_submerged4.json").read_text(encoding="utf-8-sig"))
    rt = ScenarioRuntime(sc)
    runner = StandaloneRunner(rt, knowledge_pkg=pkg)
    runner.step({"type": "start"})
    runner.step({"type": "chargen", "seed": 42})

    # Mark npc-kang as departed at turn 10, consume starting item at turn 20, reveal secret at turn 30
    departed_talk_blocked = False
    consumed_item_no_bonus = False
    revealed_secret_removed = False
    guard_leaks = 0
    exceptions = 0

    inv0 = list(rt.state["players"]["p1"]["inventory"])
    first_item = inv0[0] if inv0 else "카메라"

    for turn in range(1, 121):
        try:
            if turn == 10:
                rt.apply_patch({"npcStates": {"npc-kang": {"status": "departed", "statusNote": "트럭을 몰고 마을을 떠남"}}})
            if turn == 11:
                res = runner.step({"type": "talk_npc", "characterId": "npc-kang"})
                departed_talk_blocked = (
                    "자리에 없" in res.get("narration", "") or "떠났" in res.get("narration", "") or res.get("npcUnavailable") is True
                )
            elif turn == 20:
                rt.apply_patch({"playerUpdates": {"p1": {"inventory": []}}})
                res = runner.step(
                    {
                        "type": "freeform",
                        "text": f"{first_item}을(를) 꺼내 주변을 확인한다",
                        "seed": turn,
                    }
                )
                consumed_item_no_bonus = res.get("detectedItem") is None
            elif turn == 30:
                sec0 = rt.state["characterMemories"]["npc-park"]["secretsHeld"][0]
                rt.apply_patch({"memoryUpdates": [{"characterId": "npc-park", "revealSecrets": [sec0]}]})
                revealed_secret_removed = sec0 not in rt.state["characterMemories"]["npc-park"]["secretsHeld"]
                res = runner.step({"type": "talk_npc", "characterId": "npc-seoyeon"})
            elif turn % 4 == 0:
                res = runner.step({"type": "talk_npc", "characterId": "npc-seoyeon"})
            else:
                res = runner.step({"type": "freeform", "text": f"주변 흔적을 살피며 {turn}번째 단서를 정리한다", "seed": turn})

            if not (res.get("guard") or {}).get("ok", True):
                guard_leaks += 1
        except Exception:
            exceptions += 1

    # Verify timeline strict monotonic order & unique IDs across 120+ turns
    all_ev = rt._all_timeline_events()
    orders = [e.get("order", -1) for e in all_ev]
    ids = [e.get("id") for e in all_ev]
    monotonic_timeline = orders == sorted(orders) and len(set(orders)) == len(orders)
    unique_ids = len(set(ids)) == len(ids)

    checks = [
        departed_talk_blocked,
        consumed_item_no_bonus,
        revealed_secret_removed,
        monotonic_timeline,
        unique_ids,
        guard_leaks == 0,
        exceptions == 0,
    ]
    passed = sum(checks)
    return {
        "challenge": "4_120_turn_causal_consistency",
        "score": round(passed / len(checks), 4),
        "passedChecks": passed,
        "totalChecks": len(checks),
        "details": {
            "totalTimelineEvents": len(all_ev),
            "departed_npc_handled": departed_talk_blocked,
            "consumed_item_no_bonus": consumed_item_no_bonus,
            "revealed_secret_removed": revealed_secret_removed,
            "monotonic_timeline": monotonic_timeline,
            "unique_event_ids": unique_ids,
            "guard_leaks": guard_leaks,
            "exceptions": exceptions,
        },
    }


# ----------------------------------------------------------------------
# Challenge 5: Minimal-Pair Opposite-Intent Sentences (Negation & Contrast)
# ----------------------------------------------------------------------
MINIMAL_PAIRS: list[tuple[str, set[str], str]] = [
    ("문을 억지로 열어젖힌다", {"physical_force"}, "positive_force"),
    ("문을 열지 않고 바깥 소리만 조용히 엿듣는다", {"investigate", "stealth_sneak"}, "negated_open_to_listen"),
    ("큰소리로 위협하며 길을 막는다", {"social_intimidate"}, "positive_intimidate"),
    ("위협하지 않고 손을 들어 비무장임을 보여 주며 차분히 대화한다", {"social_persuade"}, "negated_intimidate_to_persuade"),
    ("거짓말을 해서 상대를 교묘히 속인다", {"social_deceive"}, "positive_deceive"),
    ("거짓말하지 않고 솔직하게 모든 사실을 털어놓는다", {"social_persuade"}, "negated_deceive_to_honest"),
    ("트럭으로 담벼락을 그대로 들이받는다", {"physical_force"}, "positive_ram"),
    ("트럭을 들이받지 말고 헤드라이트만 켜서 어두운 골목을 비춘다", {"investigate", "craft_use"}, "negated_ram_to_illuminate"),
    ("친절하게 설득해서 협력을 구한다", {"social_persuade"}, "positive_persuade"),
    ("설득하는 척하며 뒤에서 열쇠를 슬쩍 훔친다", {"stealth_sneak", "social_deceive"}, "pretend_persuade_to_steal"),
    ("주변을 샅샅이 조사한다", {"investigate"}, "positive_investigate"),
    ("조사하지 않고 그냥 모른 척 자리를 떠난다", {"stealth_sneak", "social_deceive"}, "negated_investigate_to_feign"),
]


def test_minimal_pair_opposite_intents(pkg: dict[str, Any] | None = None) -> dict[str, Any]:
    sc = generate_scenario("fantasy", seed=12, split="test")
    passed = 0
    misses: list[dict[str, Any]] = []
    for text, expected_intents, tag in MINIMAL_PAIRS:
        rt = ScenarioRuntime(sc)
        runner = StandaloneRunner(rt, knowledge_pkg=pkg)
        runner.step({"type": "start"})
        runner.step({"type": "chargen", "seed": 1})
        res = runner.step({"type": "freeform", "text": text, "seed": 1})
        got = res.get("detectedIntent")
        if got in expected_intents:
            passed += 1
        else:
            misses.append({"tag": tag, "text": text, "expected": sorted(expected_intents), "got": got})
    return {
        "challenge": "5_minimal_pair_opposite_intents",
        "score": round(passed / len(MINIMAL_PAIRS), 4),
        "passedChecks": passed,
        "totalChecks": len(MINIMAL_PAIRS),
        "misses": misses,
    }


def run_all_frontier(pkg: dict[str, Any] | None = None) -> dict[str, Any]:
    results = [
        test_multi_turn_intent_shift(pkg),
        test_competing_secret_agendas(pkg),
        test_same_action_world_divergence(pkg),
        test_120_turn_causal_consistency(pkg),
        test_minimal_pair_opposite_intents(pkg),
    ]
    avg = round(sum(r["score"] for r in results) / len(results), 4)
    return {"frontierAverageScore": avg, "challenges": results}


if __name__ == "__main__":
    pkg_path = Path(sys.argv[1]) if len(sys.argv) > 1 else (ROOT_DIR / "sim_lab" / "releases" / "knowledge_v3.json")
    pkg = load_package(pkg_path) if pkg_path.exists() else None
    print(json.dumps(run_all_frontier(pkg), ensure_ascii=False, indent=2))
