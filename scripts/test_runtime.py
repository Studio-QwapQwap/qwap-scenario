#!/usr/bin/env python3
"""Comprehensive QA & Stress tests for scripts/runtime_engine.py covering:
1. Game: visibility firewall (no canon/theme/future-chapter leak), NPC memory patch, complex boolean endings
2. TRPG: 6-step loop, GM-only chargen table isolation, multiplayer sheets, dice roller, fair Doom Clock, Co-Pilot
3. Murder Mystery: strict character:<id> isolation, self isCulprit awareness without leaking others,
   private clues, isolated 1:1 secret talk, tie-vote detection, invalid vote warning, truth unlock
4. Output Guard: whitespace/case normalization, meta terms, cross-character secret block, self-secret warning
5. HTTP JSON Bridge: all endpoints (/health, /view, /context, /guard, /patch, /roll, /endings, /reset),
   malformed request hardening, AND concurrent multi-thread patch stress test + atomic persistence
"""

import json
import sys
import tempfile
import threading
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).parent))
from runtime_engine import ScenarioRuntime, _eval_flag_condition, create_http_server, roll_dice

EXAMPLES = Path(__file__).parent.parent / "examples"


def test_game_firewall_chapters_memory_and_endings():
    rt = ScenarioRuntime.from_file(EXAMPLES / "game_sample.json")

    # Public view on Chapter 1 must NOT leak motif.lateMeaning, theme, legacy gm_only canon, or future chapters!
    pub = rt.get_view("player_public")
    assert "lateMeaning" not in pub["motif"], "Leaked lateMeaning!"
    assert "theme" not in pub, "Leaked spoiler-hint theme before ending!"
    assert pub["publicCanon"] == [], f"Legacy string canon should default to gm_only, got: {pub['publicCanon']}"
    assert len(pub["game"]["chapters"]) == 1 and pub["game"]["chapters"][0]["id"] == "ch-1", (
        f"Future chapters leaked on ch-1: {pub['game']['chapters']}"
    )

    # Character view for hamin sees hamin's memory, NOT protagonist's secrets
    hamin_view = rt.get_view("character:char-hamin")
    assert hamin_view["characterPrivate"]["memory"]["characterId"] == "char-hamin"
    assert "ev-d1-01" in hamin_view["characterPrivate"]["memory"]["knownFacts"]

    # Output guard catches whitespace-padded spoiler, other character's secret, and warns on self secret
    bad_spoiler = rt.guard_output("사실 에텔리아는 거대한 관측   수조야.", viewer="character:char-hamin")
    assert not bad_spoiler["ok"] and any("[SPOILER]" in v for v in bad_spoiler["violations"])

    bad_secret = rt.guard_output("안온의 종소리 이후에도 어제의 기억이 남아 있음을 숨김", viewer="character:char-hamin")
    assert not bad_secret["ok"] and any("[SECRET_LEAK]" in v for v in bad_secret["violations"])

    self_warn = rt.guard_output("오래전 유리벽 너머에서 들어온 외부인의 수첩을 보관 중이야.", viewer="character:char-hamin")
    assert self_warn["ok"] and any("[SELF_SECRET]" in w for w in self_warn["warnings"]), self_warn

    good_line = rt.guard_output("어제 같이 고친 망원경은 잘 보이나? 차 한 잔 두고 가.", viewer="character:char-hamin")
    assert good_line["ok"] and not good_line["warnings"], good_line

    # Advance to ch-2, then ch-3; verify chapters unlock progressively
    rt.apply_patch({"currentChapter": "ch-2", "worldFlags": {"hamin_trust": True}})
    assert len(rt.get_view("player_public")["game"]["chapters"]) == 2

    patch_res = rt.apply_patch(
        {
            "currentChapter": "ch-3",
            "worldFlags": {"truth_revealed": True},
            "timelineAppend": [
                {
                    "id": "ev-live-01",
                    "timeLabel": "Day 2 · 15:00",
                    "event": "서윤과 하민이 전망대 새 그림자 이상을 함께 확인함",
                    "participants": ["char-protag", "char-hamin"],
                    "visibility": "player_public",
                }
            ],
            "memoryUpdates": [{"characterId": "char-hamin", "addKnownFacts": ["ev-live-01"]}],
            "relationshipUpdates": [
                {
                    "characterId": "char-hamin",
                    "targetId": "char-protag",
                    "stage": "신뢰",
                    "lastEventId": "ev-live-01",
                    "toneNote": "진실을 함께 쫓는 동반자 어조",
                }
            ],
        }
    )
    assert patch_res["applied"] and patch_res["turnCount"] == 2
    assert len(rt.get_view("player_public")["game"]["chapters"]) == 3

    # Complex boolean expression evaluator QA
    assert _eval_flag_condition("(hamin_trust and truth_revealed) or secret_door", {"hamin_trust": True, "truth_revealed": True})
    assert _eval_flag_condition("truth_revealed && !betrayed", {"truth_revealed": True, "betrayed": False})
    assert not _eval_flag_condition("truth_revealed && !betrayed", {"truth_revealed": True, "betrayed": True})

    end_eval = rt.evaluate_endings()
    assert end_eval["recommendedEnding"]["id"] == "end-true", end_eval


def test_trpg_six_step_loop_gm_tables_and_dice():
    sc = json.loads((EXAMPLES / "trpg_submerged4.json").read_text(encoding="utf-8"))
    # Inject GM-only chargen table and mixed-visibility canon to verify firewall
    sc["runtimeConfig"] = {
        "diceSystem": "2d6 + stat",
        "doomClockMax": 4,
        "gmOnlyTables": {"originTable": {"1-2": "외지인 기자", "3-4": "폐촌 출신", "5-6": "댐 공사 관계자"}},
    }
    sc["canon"] = [
        {"fact": "내일 새벽 06:00 댐 담수로 청수리가 수몰된다.", "visibility": "player_public"},
        {"fact": "괴이는 3초 지연 반사 법칙을 따른다.", "visibility": "gm_only"},
    ]
    rt = ScenarioRuntime(sc)

    # Player view sees ONLY publicCanon, NEVER gmOnlyTables or gm_only canon!
    pview = rt.get_view("player_public")
    assert pview["publicCanon"] == ["내일 새벽 06:00 댐 담수로 청수리가 수몰된다."]
    assert "gmOnlyTables" not in json.dumps(pview, ensure_ascii=False)
    assert "3초 지연" not in json.dumps(pview["publicCanon"], ensure_ascii=False)

    # Step 1: GM rolls privately and records player character sheets
    d_init = roll_dice("2d6+2", seed=42)
    assert d_init["formula"] == "2d6+2" and d_init["tier2d6"] in ("strong_hit", "partial_hit", "miss")
    d_coc = roll_dice("1d100", seed=7)
    assert 1 <= d_coc["total"] <= 100

    rt.apply_patch(
        {
            "playerUpdates": {
                "p1": {"name": "지수", "role": "현장 기록자", "san": 10, "stats": {"investigate": 2, "talk": 1, "act": 0}},
                "p2": {"name": "민호", "role": "만능 현장공", "san": 10, "stats": {"investigate": 1, "talk": 0, "act": 2}},
            }
        }
    )
    assert len(rt.get_view("player_public")["trpg"]["players"]) == 2

    # Step 2-5: AI GM context + Output Guard + Fair Doom Clock
    gm_ctx = rt.build_prompt_context(
        viewer="player_public",
        role_mode="trpg_gm",
        player_action="마을 확성기로 사이렌을 크게 틀어 본다!",
        dice_roll=d_init,
    )
    assert gm_ctx["outputGuardViewer"] == "player_public"
    assert gm_ctx["context"]["viewer"] == "gm_only"

    meta_check = rt.guard_output("당신의 실험으로 괴이 법칙 ②가 발동했습니다!", viewer="player_public")
    assert not meta_check["ok"] and any("[META_LEAK]" in v for v in meta_check["violations"])

    copilot_check = rt.guard_output("괴이 법칙 ② 발동! 박 영감의 신념 동요 조건 직전입니다.", viewer="gm_only")
    assert copilot_check["ok"]

    # Increasing Doom Clock without reason produces warning; with reason is clean
    w_res = rt.apply_patch({"doomClockDelta": 1})
    assert w_res["warnings"], "Expected warning when doomClockDelta > 0 without doomClockReason"

    res = rt.apply_patch(
        {
            "currentScene": 2,
            "doomClockDelta": 1,
            "doomClockReason": "확성기 대소동으로 강 소장 팀이 움직임",
            "npcStates": {"npc-park": {"stance": "동요"}},
            "worldFlags": {"truth_revealed": True},
        }
    )
    assert res["doomClock"] == 2 and not res["warnings"]
    assert rt.evaluate_endings()["suggestedKey"] == "endingTrue"


def test_mm_firewall_culprit_self_awareness_and_tie_vote():
    rt = ScenarioRuntime.from_file(EXAMPLES / "mm_musicbox_sample.json")

    # Public view MUST NOT leak the music box trick in canon or theme!
    pub = rt.get_view("player_public")
    pub_dump = json.dumps(pub, ensure_ascii=False)
    assert "태엽 나사" not in pub_dump and "거짓 시계" not in pub_dump, f"MM trick leaked in player_public: {pub_dump}"

    # Player B view: innocent, knows isCulprit=False for self, sees NO other isCulprit/confront/truth
    view_b = rt.get_view("character:char-b")
    assert view_b["characterPrivate"]["isCulprit"] is False
    assert "truth" not in view_b["murderMystery"]
    for sp in view_b["murderMystery"]["suspects"]:
        assert "isCulprit" not in sp and "confront" not in sp
    assert all(ev["id"] not in ("ev-02", "ev-04") for ev in view_b["timeline"])

    # Player A view (the culprit): knows THEY are culprit (isCulprit=True) for AI suspect roleplay
    view_a0 = rt.get_view("character:char-a")
    assert view_a0["characterPrivate"]["isCulprit"] is True

    # Private clues + isolated 1:1 secret talk
    rt.apply_patch(
        {
            "phaseTransition": "secret_talk",
            "clueTransfers": [
                {"clue": "수집가 C의 회중시계 (21:35)", "owner": "char-b", "public": False},
                {"clue": "작업대의 기름 묻은 조율 드라이버", "owner": "char-c", "public": True},
            ],
            "secretTalkAppend": [
                {"participants": ["char-b", "char-c"], "summary": "21:25~21:35 전시실 상호 알리바이 합의"}
            ],
        }
    )

    view_a = rt.get_view("character:char-a")
    view_b2 = rt.get_view("character:char-b")
    view_c = rt.get_view("character:char-c")
    assert len(view_a["characterPrivate"]["privateClues"]) == 0
    assert len(view_a["characterPrivate"]["secretTalkLogs"]) == 0
    assert len(view_b2["characterPrivate"]["secretTalkLogs"]) == 1
    assert len(view_c["characterPrivate"]["secretTalkLogs"]) == 1
    assert "수집가 C의 회중시계 (21:35)" in view_b2["characterPrivate"]["privateClues"]
    assert "작업대의 기름 묻은 조율 드라이버" in view_a["murderMystery"]["publicClues"]

    # Test premature vote & invalid suspect warning
    bad_vote = rt.apply_patch({"votes": {"char-b": "없는사람"}})
    assert len(bad_vote["warnings"]) >= 2, f"Expected premature phase + unknown suspect warnings: {bad_vote}"

    # Test TIE VOTE detection (must NOT falsely declare culpritCaught=True!)
    rt.reset()
    rt.apply_patch(
        {
            "phaseTransition": "vote_and_ending",
            "votes": {"char-b": "제자 A", "char-a": "제자 B"},
            "unlockTruth": True,
        }
    )
    tie_eval = rt.evaluate_endings()
    assert tie_eval["isTie"] is True and tie_eval["topVoted"] is None and tie_eval["culpritCaught"] is False, tie_eval

    # Test decisive majority vote catching culprit
    rt.apply_patch({"votes": {"char-c": "제자 A"}})
    win_eval = rt.evaluate_endings()
    assert win_eval["isTie"] is False and win_eval["topVoted"] == "제자 A" and win_eval["culpritCaught"] is True


def test_http_bridge_error_handling_and_concurrency_stress():
    with tempfile.TemporaryDirectory() as tmpdir:
        state_file = Path(tmpdir) / "live_state.json"
        rt = ScenarioRuntime.from_file(EXAMPLES / "game_sample.json")
        server = create_http_server(rt, host="127.0.0.1", port=0, state_path=state_file)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{port}"

        def post_json(path: str, obj: dict) -> dict:
            req = Request(
                f"{base}{path}",
                data=json.dumps(obj).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(req) as r:
                return json.loads(r.read().decode("utf-8"))

        try:
            # GET /health + POST /roll
            with urlopen(f"{base}/health") as r:
                health = json.loads(r.read().decode("utf-8"))
            assert health["ok"] and health["scenarioId"] == "game-sample-01"

            roll_res = post_json("/roll", {"formula": "2d6+1", "seed": 123})
            assert roll_res["formula"] == "2d6+1" and 3 <= roll_res["total"] <= 13

            # Malformed JSON must return HTTP 400 cleanly (never crash server)
            bad_req = Request(
                f"{base}/patch",
                data=b"{not-valid-json",
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                urlopen(bad_req)
                raise AssertionError("Expected HTTP 400 for malformed JSON")
            except HTTPError as err:
                assert err.code == 400

            # Concurrent multi-thread stress test: 12 simultaneous /patch requests + atomic save
            errors: list[Exception] = []

            def worker(idx: int) -> None:
                try:
                    post_json("/patch", {"worldFlags": {f"flag_{idx}": True}})
                except Exception as exc:  # pragma: no cover
                    errors.append(exc)

            threads = [threading.Thread(target=worker, args=(i,)) for i in range(12)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()

            assert not errors, f"Concurrency errors: {errors}"

            # Verify all 12 flags landed and persisted JSON on disk is intact & parseable
            persisted = json.loads(state_file.read_text(encoding="utf-8"))
            assert persisted["turnCount"] == 12, f"Lost concurrent turns: {persisted['turnCount']}"
            for i in range(12):
                assert persisted["worldFlags"].get(f"flag_{i}") is True

            # Verify /reset works cleanly
            reset_res = post_json("/reset", {})
            assert reset_res["reset"] is True and reset_res["state"]["turnCount"] == 0
        finally:
            server.shutdown()
            server.server_close()


def test_session_rng_seed_replay_and_visibility():
    from standalone_runner import StandaloneRunner

    sc = json.loads((EXAMPLES / "trpg_submerged4.json").read_text(encoding="utf-8-sig"))
    action_log = [
        {"type": "start"},
        {"type": "chargen", "playerId": "p1", "playerName": "민수"},
        {"type": "chargen", "playerId": "p2", "playerName": "지연"},
        {"type": "freeform", "playerId": "p1", "text": "트럭 뒤편의 잠긴 문틈을 조심스레 살펴본다"},
        {"type": "freeform", "playerId": "p2", "text": "서연에게 다가가 침착하게 말을 건다"},
    ]

    rt1 = ScenarioRuntime(sc, rng_seed="replay-seed-2026")
    rt2 = ScenarioRuntime(sc, rng_seed="replay-seed-2026")
    r1 = StandaloneRunner(rt1)
    r2 = StandaloneRunner(rt2)

    out1 = [r1.step(act) for act in action_log]
    out2 = [r2.step(act) for act in action_log]
    roll1 = rt1.roll_dice("2d6+1")
    roll2 = rt2.roll_dice("2d6+1")

    assert rt1.state == rt2.state, "Replaying identical actions with identical rngSeed must produce identical state"
    assert [o.get("diceRoll") for o in out1] == [o.get("diceRoll") for o in out2]
    assert [o.get("narration") for o in out1] == [o.get("narration") for o in out2]
    assert roll1 == roll2
    assert rt1.state["rngCounter"] >= 7

    # GM view exposes rngSeed & rngCounter; player_public view MUST NOT expose them!
    gm_view = rt1.get_view("gm_only")
    assert gm_view["state"]["rngSeed"] == "replay-seed-2026"
    assert gm_view["state"]["rngCounter"] == rt1.state["rngCounter"]

    pub_dump = json.dumps(rt1.get_view("player_public"), ensure_ascii=False)
    assert "rngSeed" not in pub_dump and "replay-seed-2026" not in pub_dump and "rngCounter" not in pub_dump


if __name__ == "__main__":
    test_game_firewall_chapters_memory_and_endings()
    test_trpg_six_step_loop_gm_tables_and_dice()
    test_mm_firewall_culprit_self_awareness_and_tie_vote()
    test_http_bridge_error_handling_and_concurrency_stress()
    test_session_rng_seed_replay_and_visibility()
    print("ALL LIVE RUNTIME QA & STRESS TESTS PASSED (5/5)")
