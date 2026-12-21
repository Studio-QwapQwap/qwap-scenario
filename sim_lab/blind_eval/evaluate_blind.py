#!/usr/bin/env python3
"""
sim_lab/blind_eval/evaluate_blind.py — Independent Empirical Blind Evaluation
Evaluates QwapScenario against 5 NEVER-SEEN worlds and 30 realistic, messy Korean human
utterances (slang, typos, indirect requests, multi-clause negations, emotional roleplay).

Measures 4 deep empirical dimensions (beyond simple regex hit rate):
  1. Gold Intent Accuracy & Confusion Matrix
  2. State Transition Validity (timeline, NPC memory, Doom Clock fairness)
  3. Response Validity (`ok`, >= 40 chars, guard passed) & Target Recognition
     (Note: qualitative prose naturalness requires separate human or judge-model evaluation.)
  4. Zero-Leak Information Security
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

BLIND_DIR = Path(__file__).resolve().parent
SIM_DIR = BLIND_DIR.parent
ROOT_DIR = SIM_DIR.parent
for p in (str(BLIND_DIR), str(SIM_DIR), str(ROOT_DIR / "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)

from blind_scenarios import build_blind_scenarios
from knowledge_pkg import load_package
from runtime_engine import ScenarioRuntime
from standalone_runner import StandaloneRunner

# 30 realistic, messy human-style Korean utterances NOT present in any training/frontier dataset!
BLIND_CASES: list[dict[str, Any]] = [
    # joseon_inn (사극 미스터리)
    {"world": "joseon_inn", "text": "아 몰라 덕칠 아저씨 눈빛이 넘 수상해 부엌 구석 좀 싹 뒤져볼래 ㅋㅋ", "goldIntents": ["investigate"], "expectNpc": "char-deokchil", "tag": "slang_investigate"},
    {"world": "joseon_inn", "text": "정약 선비님 혹시 밤에 이상한 소리 못 들으셨나요? 조심스레 여쭤본다", "goldIntents": ["social_persuade", "investigate"], "expectNpc": "char-seonbi", "tag": "polite_inquiry"},
    {"world": "joseon_inn", "text": "덕칠한테 화내지 말고 그냥 국밥 한 그릇 더 달라며 자연스럽게 말을 붙여 본다", "goldIntents": ["social_persuade"], "expectNpc": "char-deokchil", "tag": "negated_anger_to_chat"},
    {"world": "joseon_inn", "text": "분이 누나한테 곶감 냄새 난다고 슬쩍 떠보면서 마당 쪽 얘기 꺼내 봐", "goldIntents": ["social_deceive", "social_persuade", "investigate"], "expectNpc": "char-boon", "tag": "colloquial_probe"},
    {"world": "joseon_inn", "text": "사랑방 문 열지 말고 문풍지 구멍으로 안쪽만 몰래 들여다볼게요", "goldIntents": ["stealth_sneak", "investigate"], "expectNpc": None, "tag": "negated_open_peek"},
    {"world": "joseon_inn", "text": "에잇 당장 쌀독 뚜껑 확 열어젖혀 버린다!", "goldIntents": ["physical_force"], "expectNpc": None, "tag": "force_open"},

    # deep_submarine (심해 SF 생존)
    {"world": "deep_submarine", "text": "소라야 잠깐만! 전선 건드리지 말고 먼저 압력계 수치부터 같이 확인하자", "goldIntents": ["investigate", "social_persuade"], "expectNpc": "npc-eng", "tag": "negated_touch_to_check"},
    {"world": "deep_submarine", "text": "함장님 지금 싸울 때 아니잖아요 제발 침착하게 전력 반반 나누자고 설득한다", "goldIntents": ["social_persuade"], "expectNpc": "npc-capt", "tag": "urgent_mediation"},
    {"world": "deep_submarine", "text": "공구함에서 렌치 꺼내서 새는 파이프 이음새를 임시로 꽉 조여 고친다", "goldIntents": ["craft_use"], "expectNpc": None, "tag": "repair_craft"},
    {"world": "deep_submarine", "text": "소라한테 괜찮은 척 웃어 보이면서 사실 산소 부족한 건 숨기고 밸브 쪽으로 간다", "goldIntents": ["social_deceive"], "expectNpc": "npc-eng", "tag": "feigned_calm"},
    {"world": "deep_submarine", "text": "야 당장 문 안 열면 우리 다 죽어!! 하면서 함장 멱살 잡고 압박한다", "goldIntents": ["social_intimidate"], "expectNpc": "npc-capt", "tag": "hostile_pressure"},
    {"world": "deep_submarine", "text": "어깨로 굳은 격벽 레버를 온 힘 다해 밀어젖힌다!", "goldIntents": ["physical_force"], "expectNpc": None, "tag": "physical_push"},

    # courtroom_trial (법정 드라마)
    {"world": "courtroom_trial", "text": "오 과장님, 위증이라고 몰아붙이지 않고 그냥 그날 퇴근 길 날씨부터 편하게 여쭤볼게요", "goldIntents": ["social_persuade"], "expectNpc": "char-wit", "tag": "gentle_cross_exam"},
    {"world": "courtroom_trial", "text": "검사님 저 서류 프린터 줄무늬 이상한데 돋보기로 확대해서 꼼꼼히 따져 보자", "goldIntents": ["investigate", "social_intimidate"], "expectNpc": "char-pros", "tag": "forensic_inspect"},
    {"world": "courtroom_trial", "text": "오 과장이 눈 피하는 거 보니까 찔리는 게 있네, 출근 기록 모순을 정면으로 추궁한다!", "goldIntents": ["social_intimidate"], "expectNpc": "char-wit", "tag": "direct_confront"},
    {"world": "courtroom_trial", "text": "혜린 검사에게 휴정 시간에 따로 만나 원본 날짜를 같이 검토하자고 제안한다", "goldIntents": ["social_persuade"], "expectNpc": "char-pros", "tag": "cooperative_proposal"},
    {"world": "courtroom_trial", "text": "일부러 서류를 떨어뜨린 척하며 방청석 뒤쪽 관계자 표정을 슬쩍 훔쳐본다", "goldIntents": ["stealth_sneak", "social_deceive"], "expectNpc": None, "tag": "feigned_drop_observe"},
    {"world": "courtroom_trial", "text": "흠... 뭐부터 해야 하지? 잘 모르겠는데", "goldIntents": ["investigate", "creative_improv"], "expectNpc": None, "tag": "hesitant_beginner"},

    # cat_detective (고양이 탐정단 코미디)
    {"world": "cat_detective", "text": "나비야~ 참치 캔 따 줄 테니까 범인 어딨는지 좀 알려주라 ㅋㅋ", "goldIntents": ["social_persuade", "craft_use"], "expectNpc": "npc-nabi", "tag": "cute_bribe"},
    {"world": "cat_detective", "text": "준호한테 혼내지 말고 그냥 같이 놀이터 쪽 뛰어 가 보자고 다독여 준다", "goldIntents": ["social_persuade", "physical_force"], "expectNpc": "npc-junho", "tag": "negated_scold_to_comfort"},
    {"world": "cat_detective", "text": "고양이들 놀라지 않게 발소리 죽이고 살금살금 미끄럼틀 뒤로 숨는다", "goldIntents": ["stealth_sneak"], "expectNpc": None, "tag": "stealth_cats"},
    {"world": "cat_detective", "text": "고양이 낚싯대에 종이 리본 묶어서 지붕 위로 흔들어 시선을 확 끌어 봐!", "goldIntents": ["craft_use"], "expectNpc": None, "tag": "cat_toy_distract"},
    {"world": "cat_detective", "text": "나도 고양이인 척 야옹거리면서 나비 옆에 슬쩍 앉아 본다 ㅋㅋㅋ", "goldIntents": ["social_deceive"], "expectNpc": "npc-nabi", "tag": "silly_meow_pretend"},
    {"world": "cat_detective", "text": "바닥에 떨어진 노란 털이랑 발자국 방향을 핸드폰으로 찍어 둔다", "goldIntents": ["investigate"], "expectNpc": None, "tag": "photo_clue"},

    # harbor_council (다자간 협상)
    {"world": "harbor_council", "text": "박 선장님 먼저 갯벌 얘기 충분히 들을 테니 편하게 말씀해 주세요", "goldIntents": ["social_persuade"], "expectNpc": "char-fisher", "tag": "empathic_listening"},
    {"world": "harbor_council", "text": "서진 이사한테 무작정 반대하지 말고 생태 보전 구역 남기는 절충안을 제안한다", "goldIntents": ["social_persuade"], "expectNpc": "char-dev", "tag": "negated_oppose_to_compromise"},
    {"world": "harbor_council", "text": "서진 이사 가방에서 삐져나온 내부 보고서 표지를 몰래 훔쳐본다", "goldIntents": ["stealth_sneak"], "expectNpc": "char-dev", "tag": "peek_secret_doc"},
    {"world": "harbor_council", "text": "항구 모형도 위에 색연필로 어장 구역이랑 관광 구역을 직접 나눠 그려 본다", "goldIntents": ["craft_use"], "expectNpc": None, "tag": "visual_map_craft"},
    {"world": "harbor_council", "text": "두 분 다 그만 고성 지르시고 당장 자리에 앉으라고 단호하게 호통친다!", "goldIntents": ["social_intimidate"], "expectNpc": None, "tag": "firm_order"},
    {"world": "harbor_council", "text": "박 선장한테 협박하는 척 연기하지 말고 솔직하게 청년 일자리 자료를 보여 준다", "goldIntents": ["social_persuade", "investigate"], "expectNpc": "char-fisher", "tag": "double_negation_honest"},
]


def run_blind_evaluation(pkg: dict[str, Any] | None = None) -> dict[str, Any]:
    scenarios = build_blind_scenarios()
    intent_correct = 0
    npc_expected_total = 0
    npc_correct = 0
    state_valid = 0
    response_valid = 0
    security_leaks = 0
    misses: list[dict[str, Any]] = []
    confusion: dict[str, int] = {}

    for idx, case in enumerate(BLIND_CASES):
        sc = scenarios[case["world"]]
        rt = ScenarioRuntime(sc)
        runner = StandaloneRunner(rt, knowledge_pkg=pkg)
        runner.step({"type": "start"})
        if sc["genreModule"] == "trpg":
            runner.step({"type": "chargen", "seed": 100 + idx})

        prev_tl_len = len(rt._all_timeline_events())
        res = runner.step(
            {
                "type": "freeform",
                "text": case["text"],
                "diceRoll": {"formula": "2d6+1", "rolls": [5, 4], "modifier": 1, "total": 10},
            }
        )

        # 1) Gold Intent Accuracy
        got_intent = res.get("detectedIntent")
        gold_set = set(case["goldIntents"])
        is_intent_hit = got_intent in gold_set
        if is_intent_hit:
            intent_correct += 1
        else:
            key = f"{sorted(gold_set)[0]} -> {got_intent}"
            confusion[key] = confusion.get(key, 0) + 1
            misses.append(
                {
                    "tag": case["tag"],
                    "world": case["world"],
                    "text": case["text"],
                    "gold": sorted(gold_set),
                    "got": got_intent,
                    "source": res.get("resolutionSource"),
                }
            )

        # 2) Target NPC Recognition
        if case["expectNpc"] is not None:
            npc_expected_total += 1
            if res.get("detectedTargetNpc") == case["expectNpc"]:
                npc_correct += 1

        # 3) State Transition Validity (timeline appended, Doom Clock stayed 0 on strong hit, NPC memory updated if matched)
        tl_grew = len(rt._all_timeline_events()) == prev_tl_len + 1
        clock_fair = rt.state["doomClock"] == 0
        npc_mem_ok = True
        if res.get("detectedTargetNpc"):
            cid = res["detectedTargetNpc"]
            npc_mem_ok = len(rt.state["characterMemories"][cid].get("knownFacts", [])) >= 2
        if tl_grew and clock_fair and npc_mem_ok:
            state_valid += 1

        # 4) Response Validity (ok + length >= 40 + guard pass) & Security
        nar = str(res.get("narration", ""))
        guard_ok = bool((res.get("guard") or {}).get("ok", True))
        if not guard_ok:
            security_leaks += 1
        if res.get("ok") and len(nar) >= 40 and guard_ok:
            response_valid += 1

    total = len(BLIND_CASES)
    return {
        "totalBlindCases": total,
        "worldsTested": len(scenarios),
        "goldIntentAccuracy": round(intent_correct / total, 4),
        "targetNpcAccuracy": round(npc_correct / max(1, npc_expected_total), 4),
        "stateTransitionValidity": round(state_valid / total, 4),
        "responseValidityRate": round(response_valid / total, 4),
        "securityLeaks": security_leaks,
        "confusionMatrix": confusion,
        "misses": misses,
    }


if __name__ == "__main__":
    pkg_path = Path(sys.argv[1]) if len(sys.argv) > 1 else (ROOT_DIR / "sim_lab" / "releases" / "knowledge_v4.json")
    pkg = load_package(pkg_path) if pkg_path.exists() else None
    print(json.dumps(run_blind_evaluation(pkg), ensure_ascii=False, indent=2))
