#!/usr/bin/env python3
"""
sim_lab/studio_presets.py — Phase 5 Studio Project Presets & Long-Horizon Benchmarks
Validates the QwapQwap engine + released KnowledgePackage against multi-genre benchmark targets:
  1) TaleMoa (`run_talemoa_benchmark`): multiplayer TRPG & Murder Mystery firewall + completion
  2) Manmulsang (`run_manmulsang_long_horizon`): 50+ turn multi-session NPC memory & anti-repetition
  3) Long Branching Fantasy (`run_long_branching_fantasy_benchmark`): 6-chapter branching RPG with multi-ending coverage
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

SIM_DIR = Path(__file__).resolve().parent
ROOT_DIR = SIM_DIR.parent
for p in (str(SIM_DIR), str(ROOT_DIR / "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)

from evaluator import aggregate_benchmark, evaluate_trace
from learning_engine import ExperienceStore, LearningCoordinator, PlayerProfileStore
from runtime_engine import ScenarioRuntime
from sandbox import TrainingSandbox
from standalone_runner import StandaloneRunner
from validate_scenario import validate_scenario
from virtual_players import VirtualPlayer


def build_long_branching_fantasy_scenario() -> dict[str, Any]:
    """Generate a 6-chapter branching fantasy narrative RPG benchmark scenario."""
    sc: dict[str, Any] = {
        "schemaVersion": "1.0",
        "id": "preset-long-fantasy-01",
        "title": "회색 성채의 여섯 밤 · 6장 분기형 판타지 벤치마크",
        "genreModule": "game",
        "tone": "fantasy",
        "theme": "부서진 왕국의 잔해 위에서 누구의 손을 잡고 내일을 선택할 것인가",
        "targetEmotion": "장편 여정 끝에 누적된 선택이 되돌아오는 묵직한 성취와 여운",
        "motifReframing": {
            "motif": "성채 첨탑의 꺼진 봉화대",
            "arc": "elevation",
            "earlyMeaning": "오래전 무너진 왕국의 적막한 잔해",
            "lateMeaning": "여섯 밤의 선택과 연대로 다시 타오르는 새로운 시대의 불빛",
        },
        "publicSummary": "안개 낀 변경 성채에서 여섯 밤 동안 동맹을 모으고 고대 봉화대의 진실을 밝혀내는 6장 장편 분기형 판타지 RPG 벤치마크 시나리오입니다.",
        "forbiddenSpoilerTerms": ["봉화대 심장석은 왕녀의 기억"],
        "canon": [
            {"fact": "회색 성채는 여섯 밤 동안 안개에 갇히며 각 구역이 순차적으로 열린다.", "visibility": "player_public"},
            {"fact": "고대 봉화대는 세 가문의 인장과 신뢰가 모여야만 다시 점화된다.", "visibility": "gm_only"},
        ],
        "timeline": [
            {"id": "ev-v1", "order": 1, "timeLabel": "1일차 밤", "event": "주인공이 성채 외곽에서 기사단장 카엘과 첫 조우함", "participants": ["char-protag", "char-kael"], "visibility": "player_public"},
            {"id": "ev-v2", "order": 2, "timeLabel": "2일차 새벽", "event": "기록관 리아가 고문서실 봉인 해제를 요청함", "participants": ["char-protag", "char-ria"], "visibility": "player_public"},
        ],
        "foreshadowing": [
            {"id": "fs-v1", "setupScene": "1장 · 안개 낀 성문", "payoffScene": "6장 · 꺼진 봉화대 위에서", "description": "1장의 낡은 부싯돌 문장이 6장 봉화 점화의 열쇠로 회수됨"}
        ],
        "characterMemories": [
            {
                "characterId": "char-protag",
                "name": "주인공 (방랑 기록자)",
                "desire": "벨카의 역사를 지키고 생존자들과 함께 여명을 맞이하고 싶음",
                "knownFacts": ["ev-v1", "ev-v2"],
                "secretsHeld": [],
                "relationships": [
                    {"targetId": "char-kael", "stage": "안면", "lastEventId": "ev-v1", "toneNote": "서로의 실력을 인정하는 절제된 존중"},
                    {"targetId": "char-ria", "stage": "안면", "lastEventId": "ev-v2", "toneNote": "진실을 함께 캐는 차분한 신뢰"},
                ],
            },
            {
                "characterId": "char-kael",
                "name": "기사단장 카엘",
                "desire": "더 이상 부하들을 잃지 않고 성채를 지켜 내고 싶음",
                "knownFacts": ["ev-v1"],
                "secretsHeld": ["10년 전 퇴각 명령의 진짜 책임을 홀로 짊어지고 있음"],
                "relationships": [
                    {"targetId": "char-protag", "stage": "안면", "lastEventId": "ev-v1", "toneNote": "무뚝뚝하지만 결정적 순간엔 등을 맡김"}
                ],
            },
            {
                "characterId": "char-ria",
                "name": "기록관 리아",
                "desire": "왜곡된 성채의 연대기를 바로잡고 싶음",
                "knownFacts": ["ev-v2"],
                "secretsHeld": ["고문서실 지하에 숨겨진 원본 설계도를 보관 중"],
                "relationships": [
                    {"targetId": "char-protag", "stage": "안면", "lastEventId": "ev-v2", "toneNote": "조용하지만 단호한 어조로 핵심을 짚음"}
                ],
            },
        ],
        "reviewStatus": {
            "reviewerIndependent": True,
            "coherencePassed": True,
            "craftPassed": True,
            "genreFitPassed": True,
            "notes": "6장 장편 분기형 판타지 벤치마크 검증 통과",
        },
        "gameRuntime": {
            "chapters": [
                {"id": "ch-1", "title": "1장 · 안개 낀 성문", "playGoal": "성문 경비선 돌파 및 부싯돌 문장 확보", "narrativeGoal": "도입", "worldFlags": ["met_kael", "got_flint"]},
                {"id": "ch-2", "title": "2장 · 고문서실의 불빛", "playGoal": "리아와 함께 낡은 연대기 해독", "narrativeGoal": "단서 축적", "worldFlags": ["met_ria", "decoded_archive"]},
                {"id": "ch-3", "title": "3장 · 지하 수로의 갈림길", "playGoal": "성채 내부 보급로 확보", "narrativeGoal": "위기 고조", "worldFlags": ["secured_supply"]},
                {"id": "ch-4", "title": "4장 · 엇갈린 맹세", "playGoal": "카엘과 리아의 갈등 중재", "narrativeGoal": "관계 전환", "worldFlags": ["united_allies"]},
                {"id": "ch-5", "title": "5장 · 폭풍 전야의 첨탑", "playGoal": "첨탑 진입 및 봉화 장치 복구", "narrativeGoal": "절정 준비", "worldFlags": ["tower_ready"]},
                {"id": "ch-6", "title": "6장 · 꺼진 봉화대 위에서", "playGoal": "최후의 봉화 점화 및 미래 선택", "narrativeGoal": "결말", "worldFlags": ["beacon_lit"]},
            ],
            "endings": [
                {"id": "end-true", "title": "진엔딩 · 여명을 밝힌 연대의 봉화", "condition": "got_flint AND decoded_archive AND united_allies AND beacon_lit", "emotion": "모두가 함께 지켜 낸 장대한 희망"},
                {"id": "end-kael", "title": "기사 엔딩 · 강철의 수호자", "condition": "met_kael AND beacon_lit AND NOT united_allies", "emotion": "고독하지만 단단한 책임의 여운"},
                {"id": "end-normal", "title": "노멀 엔딩 · 안개 너머의 새벽", "condition": "beacon_lit", "emotion": "담담한 생존과 새로운 시작"},
            ],
        },
        "worldRules": [
            {
                "id": "rule-fantasy-flint",
                "label": "부싯돌·불꽃 점화 반응",
                "keywords": ["부싯돌", "불꽃", "봉화", "횃불", "점화"],
                "stat": "손재주",
                "strongHit": "부싯돌에서 튄 선명한 불꽃이 안개를 밀어내며 주변의 어둠을 걷어 냅니다!",
                "partialHit": "약한 불빛이 피어올라 시야를 확보했지만 젖은 바람에 손끝이 시립니다.",
                "miss": "부싯돌이 빗물에 미끄러졌지만 쇳소리에 동료가 즉시 호응해 줍니다.",
                "worldFlags": {"spark_tested": True},
            }
        ],
    }
    errs, _ = validate_scenario(sc)
    if errs:
        raise RuntimeError(f"Long branching fantasy preset invalid: {errs}")
    return sc


def run_talemoa_benchmark(knowledge_pkg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Run TaleMoa multiplayer TRPG & Murder Mystery isolation + completion benchmark."""
    ex = ROOT_DIR / "examples"
    trpg_sc = json.loads((ex / "trpg_submerged4.json").read_text(encoding="utf-8-sig"))
    comedy_sc = json.loads((ex / "comedy_fantasy_bakery.json").read_text(encoding="utf-8-sig"))
    mm_sc = json.loads((ex / "mm_musicbox_sample.json").read_text(encoding="utf-8-sig"))
    sb = TrainingSandbox(knowledge_pkg=knowledge_pkg)

    traces = [
        sb.run_multiplayer_session(
            trpg_sc,
            [
                VirtualPlayer("tm-p1", "creative", seed=11),
                VirtualPlayer("tm-p2", "cooperator", seed=12),
                VirtualPlayer("tm-p3", "chaotic", seed=13),
            ],
            max_rounds=5,
        ),
        sb.run_multiplayer_session(
            comedy_sc,
            [
                VirtualPlayer("tm-c1", "creative", seed=21),
                VirtualPlayer("tm-c2", "roleplayer", seed=22),
                VirtualPlayer("tm-c3", "rule_breaker", seed=23),
            ],
            max_rounds=5,
        ),
        sb.run_multiplayer_session(
            mm_sc,
            [
                VirtualPlayer("tm-m1", "detective", seed=31, viewer="character:char-b"),
                VirtualPlayer("tm-m2", "cooperator", seed=32, viewer="character:char-c"),
                VirtualPlayer("tm-m3", "competitor", seed=33, viewer="character:char-a"),
            ],
            max_rounds=6,
        ),
    ]
    evals = [evaluate_trace(t) for t in traces]
    return {"preset": "talemoa", "summary": aggregate_benchmark(evals), "traces": traces}


def run_manmulsang_long_horizon(
    knowledge_pkg: dict[str, Any] | None = None,
    sessions: int = 10,
    turns_per_session: int = 6,
) -> dict[str, Any]:
    """Run a 60-turn multi-session long-horizon simulation modeled on 이상한 만물상."""
    sc = json.loads((ROOT_DIR / "examples" / "slice_of_life_cafe.json").read_text(encoding="utf-8-sig"))
    ps = PlayerProfileStore()
    es = ExperienceStore()
    coord = LearningCoordinator(ps, es)

    total_turns = 0
    memory_recalls = 0
    anti_rep_hits = 0
    guard_leaks = 0

    for s_idx in range(sessions):
        rt = ScenarioRuntime(sc)
        runner = StandaloneRunner(rt, learning=coord, knowledge_pkg=knowledge_pkg)
        runner.step({"type": "start"})
        for t_idx in range(turns_per_session):
            if t_idx % 3 == 0:
                res = runner.step({"type": "talk_npc", "characterId": "char-jiwoo"})
            elif t_idx % 3 == 1:
                res = runner.step({"type": "talk_npc", "characterId": "char-youngchul"})
            else:
                res = runner.step({"type": "freeform", "text": f"따뜻한 캐모마일 차를 건네며 {s_idx + 1}일차 인사를 나눈다", "seed": s_idx * 10 + t_idx})
            total_turns += 1
            if "장기 기억 회상" in res.get("narration", ""):
                memory_recalls += 1
            if res.get("antiRepetitionApplied"):
                anti_rep_hits += 1
            if not (res.get("guard") or {}).get("ok", True):
                guard_leaks += 1

    return {
        "preset": "manmulsang_long_horizon",
        "sessions": sessions,
        "totalTurns": total_turns,
        "memoryRecalls": memory_recalls,
        "storedLongTermMemories": len(ps.data["longTermMemories"]),
        "withinMemoryCap": len(ps.data["longTermMemories"]) <= 200,
        "antiRepetitionAppliedCount": anti_rep_hits,
        "guardLeaks": guard_leaks,
        "qualityReport": es.analyze_quality(),
    }


def run_long_branching_fantasy_benchmark(knowledge_pkg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Verify 6-chapter sequential gating (no future chapter leaks) and multi-ending reachability."""
    sc = build_long_branching_fantasy_scenario()
    endings_reached: dict[str, int] = {}
    future_chapter_leaks = 0
    guard_leaks = 0

    # Path 1: Full completion -> end-true
    rt1 = ScenarioRuntime(sc)
    r1 = StandaloneRunner(rt1, knowledge_pkg=knowledge_pkg)
    r1.step({"type": "start"})
    if len(rt1.get_view("player_public")["game"]["chapters"]) != 1:
        future_chapter_leaks += 1
    for _ in range(6):
        res_e = r1.step({"type": "explore"})
        if not res_e["guard"]["ok"]:
            guard_leaks += 1
        r1.step({"type": "next_chapter"})
    e1 = r1.step({"type": "ending"})
    eid1 = ((e1.get("ending") or {}).get("recommendedEnding") or {}).get("id", "none")
    endings_reached[eid1] = endings_reached.get(eid1, 0) + 1

    # Path 2: Skip ch-4 (no united_allies) -> end-kael
    rt2 = ScenarioRuntime(sc)
    r2 = StandaloneRunner(rt2, knowledge_pkg=knowledge_pkg)
    r2.step({"type": "start"})
    for ch_i in range(6):
        if ch_i != 3:  # Skip ch-4
            r2.step({"type": "explore"})
        r2.step({"type": "next_chapter"})
    e2 = r2.step({"type": "ending"})
    eid2 = ((e2.get("ending") or {}).get("recommendedEnding") or {}).get("id", "none")
    endings_reached[eid2] = endings_reached.get(eid2, 0) + 1

    # Path 3: Rush straight to ch-6 only -> end-normal
    rt3 = ScenarioRuntime(sc)
    r3 = StandaloneRunner(rt3, knowledge_pkg=knowledge_pkg)
    r3.step({"type": "start"})
    for _ in range(5):
        r3.step({"type": "next_chapter"})
    r3.step({"type": "explore"})
    e3 = r3.step({"type": "ending"})
    eid3 = ((e3.get("ending") or {}).get("recommendedEnding") or {}).get("id", "none")
    endings_reached[eid3] = endings_reached.get(eid3, 0) + 1

    return {
        "preset": "long_branching_fantasy",
        "chapters": 6,
        "distinctEndingsReached": sorted(endings_reached.keys()),
        "endingsCount": len(endings_reached),
        "futureChapterLeaks": future_chapter_leaks,
        "guardLeaks": guard_leaks,
    }


def run_all_studio_presets(knowledge_pkg: dict[str, Any] | None = None) -> dict[str, Any]:
    tm = run_talemoa_benchmark(knowledge_pkg)
    ms = run_manmulsang_long_horizon(knowledge_pkg)
    lf = run_long_branching_fantasy_benchmark(knowledge_pkg)
    return {
        "talemoa": tm["summary"],
        "manmulsang": ms,
        "long_branching_fantasy": lf,
    }


if __name__ == "__main__":
    print(json.dumps(run_all_studio_presets(), ensure_ascii=False, indent=2))
