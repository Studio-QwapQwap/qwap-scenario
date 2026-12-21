#!/usr/bin/env python3
"""Comprehensive Multi-Device Multiplayer QA for scripts/room_server.py & sim_lab/feedback_ingestor.py:
1. Server-side opaque seatToken enforcement: blocks 403 privilege escalation (gm_only, other character:<id>, /patch)
2. Per-viewer visibility-filtered real-time SSE streaming across concurrent devices (GM + Player A + Player B)
3. Multi-player TRPG independent character sheets (p1 & p2 in 수몰지 4번지) + 409 optimistic version conflict
4. Human playtest feedback -> secret scrubbing -> QwapLab regression_human ingestion
"""

import json
import sys
import tempfile
import threading
import time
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

            # Join Player B and Player C on separate seats
            st_b, jb = _req(f"{base}/rooms/{rid}/join", "POST", {"playerName": "유저B", "characterId": "char-b"})
            st_c, jc = _req(f"{base}/rooms/{rid}/join", "POST", {"playerName": "유저C", "characterId": "char-c"})
            assert st_b == 200 and st_c == 200
            tok_b, tok_c = jb["token"], jc["token"]

            # Duplicate character seat claim MUST fail (400)
            st_dup, _ = _req(f"{base}/rooms/{rid}/join", "POST", {"playerName": "침입자", "characterId": "char-b"})
            assert st_dup == 400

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
            # Player B's SSE payload MUST NOT contain GM truth, isCulprit of others, or C's private clue!
            b_sse_dump = json.dumps(sse_events[-1], ensure_ascii=False)
            assert "태엽 나사" not in b_sse_dump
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
            gm_tok = created["gmToken"]

            _, p1 = _req(f"{base}/rooms/{rid}/join", "POST", {"playerName": "민수"})
            _, p2 = _req(f"{base}/rooms/{rid}/join", "POST", {"playerName": "지연"})
            tok1, tok2 = p1["token"], p2["token"]

            # Both players independently run chargen -> two separate sheets in shared room!
            st1, r1 = _req(f"{base}/rooms/{rid}/step", "POST", {"action": {"type": "chargen", "seed": 1}}, token=tok1)
            st2, r2 = _req(f"{base}/rooms/{rid}/step", "POST", {"action": {"type": "chargen", "seed": 2}}, token=tok2)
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


if __name__ == "__main__":
    test_mm_token_security_and_per_viewer_sse_isolation()
    test_submerged4_multiplayer_sheets_concurrency_and_feedback_ingestor()
    print("ALL MULTI-DEVICE ROOM SERVER, SSE & QWAPLAB FEEDBACK QA TESTS PASSED (2/2)")
