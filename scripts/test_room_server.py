#!/usr/bin/env python3
"""Comprehensive Multi-Device Multiplayer QA for scripts/room_server.py & sim_lab/feedback_ingestor.py:
1. Server-side opaque seatToken enforcement: blocks 403 privilege escalation (gm_only, other character:<id>, /patch)
2. Per-viewer visibility-filtered real-time SSE streaming across concurrent devices (GM + Player A + Player B)
3. Multi-player TRPG independent character sheets (p1 & p2 in 수몰지 4번지) + 409 optimistic version conflict
4. Human playtest feedback -> secret scrubbing -> QwapLab regression_human ingestion
"""

import io
import json
import sys
import tempfile
import threading
import time
from contextlib import redirect_stderr
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

SCRIPTS_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPTS_DIR.parent
for p in (str(SCRIPTS_DIR), str(ROOT_DIR / "sim_lab")):
    if p not in sys.path:
        sys.path.insert(0, p)

from feedback_ingestor import ingest_feedback_log
from knowledge_pkg import load_package
from room_server import RoomManager, create_room_http_server


def _req(url: str, method: str = "GET", body: dict | None = None, token: str | None = None) -> tuple[int, dict]:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["X-Qwap-Token"] = token
    data = json.dumps(body).encode("utf-8") if body is not None else None
    r = Request(url, data=data, headers=headers, method=method)
    try:
        with urlopen(r, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


def test_mm_token_security_and_per_viewer_sse_isolation():
    mm_sc = json.loads((ROOT_DIR / "examples" / "mm_musicbox_sample.json").read_text(encoding="utf-8-sig"))
    kpkg = load_package(ROOT_DIR / "sim_lab" / "releases" / "knowledge_v4.json")

    with tempfile.TemporaryDirectory() as tmp:
        mgr = RoomManager(mm_sc, knowledge_pkg=kpkg, state_dir=Path(tmp), feedback_path=Path(tmp) / "fb.jsonl")
        srv = create_room_http_server(mgr, host="127.0.0.1", port=0)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        base = f"http://127.0.0.1:{port}"

        try:
            st, created = _req(f"{base}/rooms", "POST", {"roomName": "오르골 보안 테스트"})
            assert st == 201 and created["gmToken"]
            rid = created["roomId"]
            gm_tok = created["gmToken"]

            # Character seat invite enforcement & anti-enumeration check:
            # 1) Joining a character seat without a GM invite token MUST ALWAYS return 403
            #    for BOTH valid and non-existent characterIds (prevents 400 vs 403 ID enumeration oracle!)
            st_no_inv_real, _ = _req(f"{base}/rooms/{rid}/join", "POST", {"playerName": "침입자", "characterId": "char-b"})
            st_no_inv_fake, _ = _req(f"{base}/rooms/{rid}/join", "POST", {"playerName": "침입자", "characterId": "char-unknown"})
            assert st_no_inv_real == 403, f"Expected 403 without invite token, got {st_no_inv_real}"
            assert st_no_inv_fake == 403, f"Expected 403 (not 400) without invite token to prevent ID enumeration, got {st_no_inv_fake}"

            # 2) Authenticated GM inviting an unknown characterId MUST return 400
            st_bad_inv, _ = _req(f"{base}/rooms/{rid}/invites", "POST", {"characterId": "char-unknown"}, token=gm_tok)
            assert st_bad_inv == 400

            # 3) GM issues one-time invites for char-b and char-c
            st_ib, inv_b = _req(f"{base}/rooms/{rid}/invites", "POST", {"characterId": "char-b"}, token=gm_tok)
            st_ic, inv_c = _req(f"{base}/rooms/{rid}/invites", "POST", {"characterId": "char-c"}, token=gm_tok)
            assert st_ib == 201 and st_ic == 201

            # With a valid invite token, supplying an unknown characterId returns 400 (invite remains unconsumed)
            st_bad_cid_with_inv, _ = _req(
                f"{base}/rooms/{rid}/join",
                "POST",
                {"playerName": "유저B", "characterId": "char-unknown", "inviteToken": inv_b["inviteToken"]},
            )
            assert st_bad_cid_with_inv == 400, f"Expected 400 for unknown characterId with valid invite, got {st_bad_cid_with_inv}"

            # Join Player B and Player C using their one-time character invite tokens
            st_b, jb = _req(
                f"{base}/rooms/{rid}/join",
                "POST",
                {"playerName": "유저B", "characterId": "char-b", "inviteToken": inv_b["inviteToken"]},
            )
            st_c, jc = _req(
                f"{base}/rooms/{rid}/join",
                "POST",
                {"playerName": "유저C", "characterId": "char-c", "inviteToken": inv_c["inviteToken"]},
            )
            assert st_b == 200 and st_c == 200
            tok_b, tok_c = jb["token"], jc["token"]

            # 4) Reusing a consumed invite token MUST return 403
            st_reuse, _ = _req(
                f"{base}/rooms/{rid}/join",
                "POST",
                {"playerName": "침입자", "characterId": "char-b", "inviteToken": inv_b["inviteToken"]},
            )
            assert st_reuse == 403, f"Expected 403 on reused invite token, got {st_reuse}"

            # 5) Non-GM cannot mint character invites (403); GM cannot invite already-taken seat (400)
            st_p_inv, _ = _req(f"{base}/rooms/{rid}/invites", "POST", {"characterId": "char-a"}, token=tok_b)
            assert st_p_inv == 403
            st_dup_inv, _ = _req(f"{base}/rooms/{rid}/invites", "POST", {"characterId": "char-b"}, token=gm_tok)
            assert st_dup_inv == 400

            # Privilege escalation attacks MUST return 403 Forbidden!
            st_no_tok, _ = _req(f"{base}/rooms/{rid}/view", "GET")
            assert st_no_tok == 403
            st_esc_gm, _ = _req(f"{base}/rooms/{rid}/view?viewer=gm_only", "GET", token=tok_b)
            assert st_esc_gm == 403, f"Expected 403 on gm_only escalation, got {st_esc_gm}"
            st_esc_other, _ = _req(f"{base}/rooms/{rid}/view?viewer=character:char-c", "GET", token=tok_b)
            assert st_esc_other == 403, f"Expected 403 on other-seat escalation, got {st_esc_other}"
            st_patch_p, _ = _req(f"{base}/rooms/{rid}/patch", "POST", {"patch": {"unlockTruth": True}}, token=tok_b)
            assert st_patch_p == 403

            # Live SSE per-viewer isolation test: subscribe Player B in background thread
            sse_events: list[dict] = []

            def sse_reader():
                with urlopen(f"{base}/rooms/{rid}/events?token={tok_b}", timeout=5) as stream:
                    for raw in stream:
                        line = raw.decode("utf-8").strip()
                        if line.startswith("data: "):
                            sse_events.append(json.loads(line[6:]))
                            if len(sse_events) >= 2:
                                break

            sse_t = threading.Thread(target=sse_reader, daemon=True)
            sse_t.start()
            time.sleep(0.15)

            # Player C picks up a PRIVATE clue -> triggers SSE broadcast!
            _req(f"{base}/rooms/{rid}/step", "POST", {"action": {"type": "next_phase"}}, token=gm_tok)
            _req(f"{base}/rooms/{rid}/step", "POST", {"action": {"type": "investigate", "clueIndex": 0, "public": False}}, token=tok_c)
            sse_t.join(timeout=3.0)

            assert len(sse_events) >= 2, f"Expected live SSE push events, got {len(sse_events)}"
            # Player B's SSE payload MUST NOT contain GM truth, isCulprit of others, rngSeed, or C's private clue!
            b_sse_dump = json.dumps(sse_events[-1], ensure_ascii=False)
            assert "태엽 나사" not in b_sse_dump
            assert "rngSeed" not in b_sse_dump and "rngCounter" not in b_sse_dump
            assert "isCulprit" not in json.dumps(sse_events[-1]["snapshot"]["view"]["murderMystery"]["suspects"])
            assert len(sse_events[-1]["snapshot"]["view"]["characterPrivate"]["privateClues"]) == 0
        finally:
            srv.shutdown()
            srv.server_close()


def test_submerged4_multiplayer_sheets_concurrency_and_feedback_ingestor():
    sc = json.loads((ROOT_DIR / "examples" / "trpg_submerged4.json").read_text(encoding="utf-8-sig"))
    kpkg = load_package(ROOT_DIR / "sim_lab" / "releases" / "knowledge_v4.json")

    with tempfile.TemporaryDirectory() as tmp:
        fb_path = Path(tmp) / "playtest_feedback.jsonl"
        reg_out = Path(tmp) / "human_cases.json"
        exp_out = Path(tmp) / "exp.json"
        mgr = RoomManager(sc, knowledge_pkg=kpkg, state_dir=Path(tmp), feedback_path=fb_path)
        srv = create_room_http_server(mgr, host="127.0.0.1", port=0)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        base = f"http://127.0.0.1:{port}"

        try:
            # Verify live web UI serves cleanly at GET /
            with urlopen(f"{base}/") as r:
                html = r.read().decode("utf-8")
            assert "수몰지 4번지" in html and "/qwapqwap_client.js" in html

            _, created = _req(f"{base}/rooms", "POST", {"roomName": "수몰지 4번지 실플레이"})
            rid = created["roomId"]

            _, p1 = _req(f"{base}/rooms/{rid}/join", "POST", {"playerName": "민수"})
            _, p2 = _req(f"{base}/rooms/{rid}/join", "POST", {"playerName": "지연"})
            tok1, tok2 = p1["token"], p2["token"]

            # Both players independently run chargen -> two separate sheets in shared room!
            st1, _ = _req(f"{base}/rooms/{rid}/step", "POST", {"action": {"type": "chargen", "seed": 1}}, token=tok1)
            st2, _ = _req(f"{base}/rooms/{rid}/step", "POST", {"action": {"type": "chargen", "seed": 2}}, token=tok2)
            assert st1 == 200 and st2 == 200

            _, view1 = _req(f"{base}/rooms/{rid}/view", "GET", token=tok1)
            players = view1["view"]["trpg"]["players"]
            assert "p1" in players and "p2" in players, players

            # Optimistic concurrency lock: stale expectedVersion=0 MUST return 409 Conflict!
            st_conf, conf_body = _req(
                f"{base}/rooms/{rid}/step",
                "POST",
                {"action": {"type": "freeform", "text": "확성기를 크게 튼다!"}, "expectedVersion": 0},
                token=tok1,
            )
            assert st_conf == 409 and conf_body["latestVersion"] == 2

            # Valid versioned freeform turn succeeds
            st_ok, step_res = _req(
                f"{base}/rooms/{rid}/step",
                "POST",
                {"action": {"type": "freeform", "text": "트럭은 건드리지 말고 서연에게 눈짓해 조용히 대화한다"}, "expectedVersion": 2},
                token=tok1,
            )
            assert st_ok == 200 and step_res["guard"]["ok"]

            # Submit human playtest feedback -> ingest into QwapLab regression_human & ExperienceStore!
            st_fb, fb_res = _req(
                f"{base}/rooms/{rid}/feedback",
                "POST",
                {
                    "category": "intent_miss",
                    "playerText": "서연한테 눈짓으로만 신호를 보냈다",
                    "engineOutput": step_res["narration"],
                    "expectedIntent": "social_persuade",
                    "note": "눈짓 신호도 자연스럽게 대화/신호로 잡혔으면 좋겠음",
                },
                token=tok1,
            )
            assert st_fb == 201 and fb_res["recorded"]

            ing = ingest_feedback_log(fb_path, regression_out=reg_out, experience_store_path=exp_out)
            assert ing["ingested"] == 1 and ing["totalRegressionCases"] == 1
            assert reg_out.exists() and exp_out.exists()
        finally:
            srv.shutdown()
            srv.server_close()


def test_player_cannot_impersonate_or_choose_dice_seed():
    sc = json.loads((ROOT_DIR / "examples" / "trpg_submerged4.json").read_text(encoding="utf-8-sig"))
    kpkg = load_package(ROOT_DIR / "sim_lab" / "releases" / "knowledge_v4.json")

    with tempfile.TemporaryDirectory() as tmp:
        mgr = RoomManager(sc, knowledge_pkg=kpkg, state_dir=Path(tmp), feedback_path=Path(tmp) / "fb.jsonl")
        srv = create_room_http_server(mgr, host="127.0.0.1", port=0)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        base = f"http://127.0.0.1:{port}"

        try:
            # 1) Player cannot impersonate another seat via playerId/playerName
            _, created = _req(f"{base}/rooms", "POST", {"roomName": "사칭 차단 테스트"})
            rid = created["roomId"]
            gm_tok = created["gmToken"]
            _, alice = _req(f"{base}/rooms/{rid}/join", "POST", {"playerName": "Alice"})
            tok_alice = alice["token"]

            st_imp, _ = _req(
                f"{base}/rooms/{rid}/step",
                "POST",
                {"action": {"type": "chargen", "playerId": "bob", "playerName": "Bob", "seed": 7}},
                token=tok_alice,
            )
            assert st_imp == 200
            _, view_a = _req(f"{base}/rooms/{rid}/view", "GET", token=tok_alice)
            players = view_a["view"]["trpg"]["players"]
            assert "bob" not in players, f"Impersonated seat 'bob' should not exist: {players}"
            assert "p1" in players and players["p1"]["name"] == "Alice", players

            # 2) Player-supplied seed=7 in chargen MUST be ignored -> outcomes vary across rooms
            chargen_outcomes: set[tuple[str, tuple[str, ...]]] = set()
            for idx in range(10):
                _, c = _req(f"{base}/rooms", "POST", {"roomName": f"시드 테스트 {idx}"})
                _, p = _req(f"{base}/rooms/{c['roomId']}/join", "POST", {"playerName": "Alice"})
                st_cg, _ = _req(
                    f"{base}/rooms/{c['roomId']}/step",
                    "POST",
                    {"action": {"type": "chargen", "seed": 7}},
                    token=p["token"],
                )
                assert st_cg == 200
                _, v = _req(f"{base}/rooms/{c['roomId']}/view", "GET", token=p["token"])
                sheet = v["view"]["trpg"]["players"]["p1"]
                chargen_outcomes.add((sheet.get("role", ""), tuple(sheet.get("inventory", []))))
            assert len(chargen_outcomes) >= 2, f"Player seed=7 should not fix chargen: {chargen_outcomes}"

            # 3) /roll ignores player seed, while GM may still specify seed
            player_rolls = set()
            for _ in range(10):
                st_r, r_body = _req(f"{base}/rooms/{rid}/roll", "POST", {"formula": "1d100", "seed": 7}, token=tok_alice)
                assert st_r == 200
                player_rolls.add(r_body["total"])
            assert len(player_rolls) >= 2, f"Player seed=7 should not fix /roll: {player_rolls}"

            gm_rolls = set()
            for _ in range(3):
                st_g, g_body = _req(f"{base}/rooms/{rid}/roll", "POST", {"formula": "1d100", "seed": 7}, token=gm_tok)
                assert st_g == 200
                gm_rolls.add(g_body["total"])
            assert len(gm_rolls) == 1, f"GM seed=7 should remain deterministic: {gm_rolls}"

            # 4) Server-side action type whitelist blocks HTML/BBCode payloads before feed storage
            for bad_type in ("<img src=x onerror=alert(1)>", "[url=javascript:alert(1)]click[/url]", "unknown_action"):
                st_bad_act, _ = _req(
                    f"{base}/rooms/{rid}/step",
                    "POST",
                    {"action": {"type": bad_type, "text": "probe"}},
                    token=tok_alice,
                )
                assert st_bad_act == 400, f"Expected 400 for disallowed action type {bad_type!r}, got {st_bad_act}"
            st_reset_p, _ = _req(f"{base}/rooms/{rid}/step", "POST", {"action": {"type": "reset"}}, token=tok_alice)
            assert st_reset_p == 403, f"Non-GM reset must be 403, got {st_reset_p}"
            _, view_after = _req(f"{base}/rooms/{rid}/view", "GET", token=tok_alice)
            feed_dump = json.dumps(view_after["feed"], ensure_ascii=False)
            assert "<img" not in feed_dump and "[url=" not in feed_dump

            # 5) XSS regression guard: no raw innerHTML interpolation in bridge or demo UI
            bridge_src = (ROOT_DIR / "adapters" / "talemoa_bridge.js").read_text(encoding="utf-8")
            assert "innerHTML" not in bridge_src, "talemoa_bridge.js must not use innerHTML"
            demo_src = (ROOT_DIR / "demos" / "submerged4_live.html").read_text(encoding="utf-8")
            assert "function esc(" in demo_src and "${esc(mine.name)}" in demo_src and "${esc(m.playerName)}" in demo_src
        finally:
            srv.shutdown()
            srv.server_close()


def test_p1_room_hardening_listing_limits_validation_and_log_redaction():
    sc = json.loads((ROOT_DIR / "examples" / "trpg_submerged4.json").read_text(encoding="utf-8-sig"))
    kpkg = load_package(ROOT_DIR / "sim_lab" / "releases" / "knowledge_v4.json")

    with tempfile.TemporaryDirectory() as tmp:
        # 1) Default room listing is hidden; room codes have 32-bit hex entropy (TM-XXXXXXXX)
        mgr = RoomManager(
            sc,
            knowledge_pkg=kpkg,
            state_dir=Path(tmp),
            feedback_path=Path(tmp) / "fb.jsonl",
            allow_room_listing=False,
            max_rooms=2,
            idle_ttl_seconds=1.0,
        )
        srv = create_room_http_server(mgr, host="127.0.0.1", port=0)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        base = f"http://127.0.0.1:{port}"

        stderr_buf = io.StringIO()
        try:
            with redirect_stderr(stderr_buf):
                st1, r1 = _req(f"{base}/rooms", "POST", {"roomName": "방1"})
                assert st1 == 201 and r1["roomId"].startswith("TM-") and len(r1["roomId"]) == 11

                # Default GET /rooms hides room codes & member names
                st_list, list_body = _req(f"{base}/rooms", "GET")
                assert st_list == 200 and list_body["listingEnabled"] is False
                assert list_body["rooms"] == [] and list_body["activeRooms"] == 1

                # Invalid scenario_override MUST return 400
                st_bad_sc, _ = _req(f"{base}/rooms", "POST", {"roomName": "잘못된 방", "scenario": {"id": "broken"}})
                assert st_bad_sc == 400

                # Creating up to max_rooms succeeds, exceeding max_rooms returns 429
                st2, r2 = _req(f"{base}/rooms", "POST", {"roomName": "방2"})
                assert st2 == 201
                st3, _ = _req(f"{base}/rooms", "POST", {"roomName": "방3"})
                assert st3 == 429

                # Idle room cleanup frees capacity
                mgr.rooms[r2["roomId"]].last_activity -= 10.0
                st3_after, _ = _req(f"{base}/rooms", "POST", {"roomName": "방3-정리후"})
                assert st3_after == 201

                # SSE request with ?token=... MUST redact the secret token from server logs
                _, joined = _req(f"{base}/rooms/{r1['roomId']}/join", "POST", {"playerName": "민수"})
                secret_tok = joined["token"]
                with urlopen(f"{base}/rooms/{r1['roomId']}/events?token={secret_tok}", timeout=5) as stream:
                    first_line = stream.readline().decode("utf-8")
                    assert first_line.startswith("data: ")
                    assert "rngSeed" not in first_line

            logged = stderr_buf.getvalue()
            assert secret_tok not in logged, f"Secret token leaked into server log!\n{logged}"
            assert "token=[REDACTED]" in logged, f"Expected redacted token marker in log:\n{logged}"

            # 2) Even with allow_room_listing=True, /rooms exposes memberCount ONLY (never member names)
            mgr.allow_room_listing = True
            st_l2, l2 = _req(f"{base}/rooms", "GET")
            assert st_l2 == 200 and l2["listingEnabled"] is True and len(l2["rooms"]) >= 1
            for rm in l2["rooms"]:
                assert "members" not in rm and "memberCount" in rm
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    test_mm_token_security_and_per_viewer_sse_isolation()
    test_submerged4_multiplayer_sheets_concurrency_and_feedback_ingestor()
    test_player_cannot_impersonate_or_choose_dice_seed()
    test_p1_room_hardening_listing_limits_validation_and_log_redaction()
    print("ALL MULTI-DEVICE ROOM SERVER, SSE & QWAPLAB FEEDBACK QA TESTS PASSED (4/4)")
