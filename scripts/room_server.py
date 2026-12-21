#!/usr/bin/env python3
"""
QwapQwap Scenario Engine — Multi-Device Multiplayer Room Server (v5.0-alpha)
Zero-dependency Python 3 server providing:
  - Multi-room session multiplexing (POST /rooms, GET /rooms, POST /rooms/:id/join)
  - Strict server-side authorization via 192-bit opaque `seatToken` (`token_urlsafe(24)`, `X-Qwap-Token` or `?token=...`)
    (Clients CANNOT escalate to `gm_only` or read another player's `character:<id>` view!)
  - Per-viewer visibility-filtered real-time Server-Sent Events (`GET /rooms/:id/events?token=...`)
  - Optimistic concurrency control (`expectedVersion` -> 409 Conflict on stale writes)
  - Multi-player character sheets + shared world state + live chat/action feed
  - Human playtest feedback capture (`POST /rooms/:id/feedback`) -> QwapLab JSONL (secret-scrubbed)
  - Built-in web client serving (`GET /` serves `demos/submerged4_live.html`) for instant Phone+PC+Tablet play!
"""

from __future__ import annotations

import argparse
import copy
import json
import queue
import re
import secrets
import sys
import threading
import time
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

SCRIPTS_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPTS_DIR.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from learning_engine import contains_sensitive_or_meta
from runtime_engine import MAX_HTTP_BODY_BYTES, ScenarioRuntime
from standalone_runner import StandaloneRunner
from validate_scenario import validate_scenario

_LOG_SECRET_QS_RE = re.compile(r"([?&](?:token|inviteToken|key)=)[^&\s\"']+", re.IGNORECASE)

ALLOWED_ACTION_TYPES: frozenset[str] = frozenset(
    {
        "start",
        "reset",
        "freeform",
        # Game
        "explore",
        "talk_npc",
        "next_chapter",
        "ending",
        # TRPG
        "chargen",
        "choose",
        "resolve_roll",
        "advance_scene",
        # Murder Mystery
        "next_phase",
        "investigate",
        "share_clue",
        "secret_talk",
        "confront",
        "vote",
    }
)


def _redact_log_secrets(text: str) -> str:
    return _LOG_SECRET_QS_RE.sub(r"\1[REDACTED]", text)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class MultiplayerRoom:
    """Thread-safe multiplayer room wrapping one ScenarioRuntime + seat tokens + SSE subscribers."""

    def __init__(
        self,
        room_id: str,
        scenario: dict[str, Any],
        *,
        room_name: str = "",
        knowledge_pkg: dict[str, Any] | None = None,
        state_dir: Path | None = None,
    ) -> None:
        self.room_id = room_id
        self.room_name = room_name or f"{scenario.get('title', '세션')} ({room_id})"
        self.created_at = _utc_now()
        self.last_activity = time.monotonic()
        self.lock = threading.RLock()
        self.runtime = ScenarioRuntime(scenario)
        self.knowledge_pkg = copy.deepcopy(knowledge_pkg) if isinstance(knowledge_pkg, dict) else None
        if self.knowledge_pkg and isinstance(self.knowledge_pkg.get("version"), int):
            self.runtime.pin_rule_version(self.knowledge_pkg["version"])
        self.state_path = (state_dir / f"room_{room_id}.json") if state_dir else None
        self.state_version = 0

        # Seat registry: token -> {seatId, playerId, playerName, role, viewer, joinedAt}
        self.seats_by_token: dict[str, dict[str, Any]] = {}
        # One-time character seat invites issued by GM: inviteToken -> characterId
        self.character_invites: dict[str, str] = {}
        self.public_feed: list[dict[str, Any]] = []
        self.subscribers: dict[str, tuple[dict[str, Any], queue.Queue[dict[str, Any]]]] = {}

        # Always create GM seat on room creation
        self.gm_token = secrets.token_urlsafe(24)
        self.seats_by_token[self.gm_token] = {
            "seatId": "gm",
            "playerId": "gm",
            "playerName": "GM",
            "role": "GM",
            "viewer": "gm_only",
            "joinedAt": self.created_at,
        }

    def touch(self) -> None:
        self.last_activity = time.monotonic()

    def valid_character_ids(self) -> set[str]:
        ids: set[str] = set()
        for ch in self.runtime.scenario.get("characterMemories", []):
            if isinstance(ch, dict) and isinstance(ch.get("characterId"), str) and ch["characterId"].strip():
                ids.add(ch["characterId"].strip())
        trt = self.runtime.scenario.get("talemoaRuntime")
        if isinstance(trt, dict):
            for s in trt.get("suspects", []):
                if isinstance(s, dict) and isinstance(s.get("id"), str) and s["id"].strip():
                    ids.add(s["id"].strip())
        return ids

    def member_list(self) -> list[dict[str, Any]]:
        with self.lock:
            return [
                {"seatId": s["seatId"], "playerName": s["playerName"], "role": s["role"]}
                for s in self.seats_by_token.values()
            ]

    def public_summary(self) -> dict[str, Any]:
        with self.lock:
            return {
                "roomId": self.room_id,
                "roomName": self.room_name,
                "scenarioId": self.runtime.scenario.get("id"),
                "scenarioTitle": self.runtime.scenario.get("title"),
                "genreModule": self.runtime.scenario.get("genreModule"),
                "stateVersion": self.state_version,
                "turnCount": self.runtime.state["turnCount"],
                "pinnedRuleVersion": self.runtime.state.get("pinnedRuleVersion"),
                "memberCount": len(self.seats_by_token),
                "createdAt": self.created_at,
            }

    def create_character_invite(self, seat: dict[str, Any], character_id: str) -> dict[str, Any]:
        if seat["viewer"] != "gm_only":
            raise PermissionError("캐릭터 좌석 초대 토큰은 GM 토큰으로만 발급할 수 있습니다.")
        with self.lock:
            self.touch()
            cid = (character_id or "").strip() if isinstance(character_id, str) else ""
            if not cid or cid not in self.valid_character_ids():
                raise ValueError(f"시나리오에 존재하지 않는 캐릭터 ID입니다: '{cid}'")
            if any(s["viewer"] == f"character:{cid}" for s in self.seats_by_token.values()):
                raise ValueError(f"캐릭터 '{cid}' 좌석은 이미 다른 플레이어가 사용 중입니다.")
            invite_token = secrets.token_urlsafe(24)
            self.character_invites[invite_token] = cid
            return {
                "roomId": self.room_id,
                "characterId": cid,
                "inviteToken": invite_token,
            }

    def join(
        self,
        player_name: str,
        role: str = "PLAYER",
        character_id: str | None = None,
        invite_token: str | None = None,
    ) -> dict[str, Any]:
        with self.lock:
            self.touch()
            clean_name = (player_name or "").strip()[:24] or f"플레이어{len(self.seats_by_token)}"
            if role.upper() == "GM":
                raise PermissionError("GM 권한은 방 생성 시 발급된 gmToken으로만 접근할 수 있습니다.")

            cid = character_id.strip() if isinstance(character_id, str) and character_id.strip() else None
            inv = invite_token.strip() if isinstance(invite_token, str) and invite_token.strip() else None

            # Determine strictly bound viewer & playerId
            if cid is not None or inv is not None:
                # Verify one-time invite token FIRST so unauthenticated callers cannot enumerate valid characterIds (400 vs 403)
                if inv is None or inv not in self.character_invites:
                    raise PermissionError("캐릭터 좌석 참가는 GM이 발급한 1회용 초대 토큰(inviteToken)이 필요합니다.")
                invited_cid = self.character_invites[inv]
                valid_cids = self.valid_character_ids()
                if cid is not None and cid not in valid_cids:
                    raise ValueError(f"시나리오에 존재하지 않는 캐릭터 ID입니다: '{cid}'")
                if cid is not None and cid != invited_cid:
                    raise PermissionError("초대 토큰이 요청한 캐릭터 좌석과 일치하지 않습니다.")
                cid = invited_cid
                if cid not in valid_cids:
                    raise ValueError(f"시나리오에 존재하지 않는 캐릭터 ID입니다: '{cid}'")
                # Prevent two different users from stealing the exact same character seat
                if any(s["viewer"] == f"character:{cid}" for s in self.seats_by_token.values()):
                    raise ValueError(f"캐릭터 '{cid}' 좌석은 이미 다른 플레이어가 사용 중입니다.")
                # Consume one-time invite token
                self.character_invites.pop(inv, None)
                viewer = f"character:{cid}"
                pid = cid
                seat_id = cid
            else:
                p_num = sum(1 for s in self.seats_by_token.values() if s["role"] != "GM") + 1
                pid = f"p{p_num}"
                seat_id = pid
                viewer = "player_public"

            token = secrets.token_urlsafe(24)
            seat = {
                "seatId": seat_id,
                "playerId": pid,
                "playerName": clean_name,
                "role": "PLAYER",
                "viewer": viewer,
                "joinedAt": _utc_now(),
            }
            self.seats_by_token[token] = seat
            self._append_feed(
                {"type": "system", "speaker": "SYSTEM", "text": f"{clean_name}님이 입장했습니다.", "visibility": "player_public"}
            )
            self._broadcast_locked("member_joined", {"seatId": seat_id, "playerName": clean_name})
            return {
                "roomId": self.room_id,
                "token": token,
                "seat": copy.deepcopy(seat),
                "stateVersion": self.state_version,
            }

    def authorize(self, token: str | None, requested_viewer: str | None = None) -> dict[str, Any]:
        """Strictly resolve seat from opaque token; reject any viewer privilege escalation with PermissionError."""
        if not token:
            raise PermissionError("인증 토큰(X-Qwap-Token 또는 token)이 필요합니다.")
        with self.lock:
            seat = self.seats_by_token.get(token)
            if seat is None:
                raise PermissionError("유효하지 않은 방 토큰입니다.")
            bound_viewer = seat["viewer"]
            if requested_viewer and requested_viewer != bound_viewer:
                # GM may inspect player_public or character:<id>, but players can NEVER escalate!
                if bound_viewer != "gm_only":
                    raise PermissionError(
                        f"권한 거부: '{bound_viewer}' 좌석은 '{requested_viewer}' 시점에 접근할 수 없습니다."
                    )
            return copy.deepcopy(seat)

    def _append_feed(self, entry: dict[str, Any]) -> None:
        item = {"id": len(self.public_feed) + 1, "timestamp": _utc_now(), **entry}
        self.public_feed.append(item)
        if len(self.public_feed) > 200:
            del self.public_feed[:-200]

    def get_filtered_feed(self, viewer: str) -> list[dict[str, Any]]:
        with self.lock:
            if viewer == "gm_only":
                return copy.deepcopy(self.public_feed)
            out = []
            for item in self.public_feed:
                vis = item.get("visibility", "player_public")
                if vis == "player_public" or vis == viewer:
                    out.append(copy.deepcopy(item))
            return out

    def get_view_for_seat(self, seat: dict[str, Any], viewer_override: str | None = None) -> dict[str, Any]:
        viewer = viewer_override if (seat["viewer"] == "gm_only" and viewer_override) else seat["viewer"]
        with self.lock:
            self.touch()
            view = self.runtime.get_view(viewer)
            runner = StandaloneRunner(self.runtime, knowledge_pkg=self.knowledge_pkg)
            actions = runner.available_actions(viewer=viewer)
            if self.runtime.scenario.get("genreModule") == "trpg" and seat["role"] != "GM":
                actions = runner._trpg_actions(player_id=seat["playerId"])
            return {
                "roomId": self.room_id,
                "roomName": self.room_name,
                "stateVersion": self.state_version,
                "seat": seat,
                "members": self.member_list(),
                "view": view,
                "actions": actions,
                "feed": self.get_filtered_feed(viewer),
            }

    def step_for_seat(self, seat: dict[str, Any], action: dict[str, Any], expected_version: int | None = None) -> dict[str, Any]:
        with self.lock:
            self.touch()
            if expected_version is not None and int(expected_version) != self.state_version:
                raise RuntimeError(f"VERSION_CONFLICT:{self.state_version}")

            act = copy.deepcopy(action) if isinstance(action, dict) else {"type": "start"}
            raw_type = act.get("type", "start")
            if raw_type is None:
                raw_type = "start"
            if not isinstance(raw_type, str) or raw_type not in ALLOWED_ACTION_TYPES:
                raise ValueError("허용되지 않는 액션 type입니다.")
            act["type"] = raw_type
            if raw_type == "reset" and seat["viewer"] != "gm_only":
                raise PermissionError("방 초기화(reset)는 GM 토큰만 수행할 수 있습니다.")

            act["viewer"] = seat["viewer"]
            if seat["viewer"] == "gm_only":
                act.setdefault("playerId", seat["playerId"])
                act.setdefault("playerName", seat["playerName"])
            else:
                act["playerId"] = seat["playerId"]
                act["playerName"] = seat["playerName"]
                act.pop("seed", None)
                act.pop("diceRoll", None)

            runner = StandaloneRunner(self.runtime, knowledge_pkg=self.knowledge_pkg)
            res = runner.step(act)
            self.state_version += 1

            # Record visibility-appropriate feed entry (private clues/secret talks stay isolated!)
            act_type = act.get("type", "")
            feed_vis = "player_public"
            if act_type in ("investigate", "secret_talk") and not act.get("public", False) and seat["viewer"].startswith("character:"):
                feed_vis = seat["viewer"]

            if res.get("narration"):
                self._append_feed(
                    {
                        "type": act_type or "turn",
                        "speaker": seat["playerName"],
                        "seatId": seat["seatId"],
                        "actionText": act.get("text") or act.get("type"),
                        "text": res["narration"],
                        "diceRoll": res.get("diceRoll"),
                        "visibility": feed_vis,
                    }
                )

            if self.state_path is not None:
                self.runtime.save_state(self.state_path)

            self._broadcast_locked("state_update", {"actor": seat["playerName"], "actionType": act_type})
            res["stateVersion"] = self.state_version
            res["seatId"] = seat["seatId"]
            return res

    def patch_for_gm(self, seat: dict[str, Any], patch: dict[str, Any], expected_version: int | None = None) -> dict[str, Any]:
        if seat["viewer"] != "gm_only":
            raise PermissionError("직접 상태 패치(/patch)는 GM 토큰만 수행할 수 있습니다.")
        with self.lock:
            self.touch()
            if expected_version is not None and int(expected_version) != self.state_version:
                raise RuntimeError(f"VERSION_CONFLICT:{self.state_version}")
            res = self.runtime.apply_patch(patch)
            self.state_version += 1
            if self.state_path is not None:
                self.runtime.save_state(self.state_path)
            self._broadcast_locked("state_update", {"actor": "GM", "actionType": "gm_patch"})
            res["stateVersion"] = self.state_version
            return res

    def subscribe(self, seat: dict[str, Any]) -> tuple[str, queue.Queue[dict[str, Any]]]:
        sub_id = secrets.token_hex(8)
        q: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=32)
        with self.lock:
            self.subscribers[sub_id] = (copy.deepcopy(seat), q)
        return sub_id, q

    def unsubscribe(self, sub_id: str) -> None:
        with self.lock:
            self.subscribers.pop(sub_id, None)

    def _broadcast_locked(self, event_type: str, meta: dict[str, Any]) -> None:
        """Push a PER-CLIENT visibility-filtered snapshot to every connected SSE device!"""
        dead: list[str] = []
        for sub_id, (sub_seat, q) in self.subscribers.items():
            try:
                payload = {
                    "event": event_type,
                    "meta": meta,
                    "snapshot": self.get_view_for_seat(sub_seat),
                }
                q.put_nowait(payload)
            except queue.Full:
                dead.append(sub_id)
        for d in dead:
            self.subscribers.pop(d, None)


class RoomManager:
    """Manages multiple concurrent MultiplayerRooms + secret-scrubbed human playtest feedback log."""

    def __init__(
        self,
        default_scenario: dict[str, Any],
        *,
        knowledge_pkg: dict[str, Any] | None = None,
        state_dir: Path | None = None,
        feedback_path: Path | None = None,
        allow_room_listing: bool = False,
        max_rooms: int = 32,
        idle_ttl_seconds: float = 3600.0,
    ) -> None:
        self.lock = threading.RLock()
        self.default_scenario = copy.deepcopy(default_scenario)
        self.knowledge_pkg = copy.deepcopy(knowledge_pkg) if isinstance(knowledge_pkg, dict) else None
        self.state_dir = state_dir
        self.feedback_path = feedback_path or (ROOT_DIR / "playtest_logs" / "playtest_feedback.jsonl")
        self.allow_room_listing = bool(allow_room_listing)
        self.max_rooms = max(1, int(max_rooms))
        self.idle_ttl_seconds = max(1.0, float(idle_ttl_seconds))
        self.rooms: dict[str, MultiplayerRoom] = {}

    def prune_idle_rooms(self) -> int:
        now = time.monotonic()
        with self.lock:
            expired = [
                code
                for code, rm in self.rooms.items()
                if not rm.subscribers and (now - rm.last_activity) > self.idle_ttl_seconds
            ]
            for code in expired:
                self.rooms.pop(code, None)
            return len(expired)

    def create_room(self, room_name: str = "", scenario_override: dict[str, Any] | None = None) -> dict[str, Any]:
        with self.lock:
            self.prune_idle_rooms()
            if len(self.rooms) >= self.max_rooms:
                raise OverflowError(f"최대 동시 방 수 제한({self.max_rooms})에 도달했습니다.")
            if scenario_override is not None:
                if not isinstance(scenario_override, dict):
                    raise ValueError("scenario는 JSON 객체여야 합니다.")
                errs, _ = validate_scenario(scenario_override)
                if errs:
                    raise ValueError(f"시나리오 검증 실패: {errs[0]}")
                sc = scenario_override
            else:
                sc = self.default_scenario
            code = "TM-" + secrets.token_hex(4).upper()
            while code in self.rooms:
                code = "TM-" + secrets.token_hex(4).upper()
            room = MultiplayerRoom(
                code,
                sc,
                room_name=room_name,
                knowledge_pkg=self.knowledge_pkg,
                state_dir=self.state_dir,
            )
            self.rooms[code] = room
            return {
                "roomId": code,
                "roomName": room.room_name,
                "gmToken": room.gm_token,
                "seat": copy.deepcopy(room.seats_by_token[room.gm_token]),
                "stateVersion": room.state_version,
            }

    def get_room(self, room_id: str) -> MultiplayerRoom:
        with self.lock:
            rm = self.rooms.get(room_id.upper()) or self.rooms.get(room_id)
            if rm is None:
                raise KeyError(f"존재하지 않는 방 코드입니다: '{room_id}'")
            return rm

    def list_rooms(self) -> list[dict[str, Any]]:
        with self.lock:
            self.prune_idle_rooms()
            if not self.allow_room_listing:
                return []
            return [rm.public_summary() for rm in self.rooms.values()]

    def record_feedback(self, room: MultiplayerRoom, seat: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
        """Record human playtest failure/feedback entry (scrubbed of spoilers/secrets) for QwapLab ingestion."""
        category = str(body.get("category", "unnatural")).strip()
        if category not in ("intent_miss", "unnatural", "state_bug", "fun_note", "leak"):
            category = "unnatural"
        player_text = str(body.get("playerText", ""))[:300]
        engine_output = str(body.get("engineOutput", ""))[:400]
        expected_intent = str(body.get("expectedIntent", ""))[:64]
        note = str(body.get("note", ""))[:400]

        # Scrub sensitive secrets before saving to feedback log
        scrubbed_note = "[REDACTED_SECRET]" if contains_sensitive_or_meta(note, room.runtime.scenario) else note
        entry = {
            "feedbackId": f"fb-{secrets.token_hex(4)}",
            "timestamp": _utc_now(),
            "roomId": room.room_id,
            "scenarioId": room.runtime.scenario.get("id"),
            "genreModule": room.runtime.scenario.get("genreModule"),
            "tone": room.runtime.scenario.get("tone"),
            "turnCount": room.runtime.state["turnCount"],
            "pinnedRuleVersion": room.runtime.state.get("pinnedRuleVersion"),
            "seatRole": seat["role"],
            "category": category,
            "playerText": player_text,
            "engineOutput": engine_output,
            "expectedIntent": expected_intent,
            "note": scrubbed_note,
        }
        with self.lock:
            self.feedback_path.parent.mkdir(parents=True, exist_ok=True)
            with self.feedback_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return {"recorded": True, "feedbackId": entry["feedbackId"], "path": str(self.feedback_path)}


def create_room_http_server(
    manager: RoomManager,
    host: str = "127.0.0.1",
    port: int = 8765,
    demo_html_path: Path | None = None,
) -> ThreadingHTTPServer:
    ui_path = demo_html_path or (ROOT_DIR / "demos" / "submerged4_live.html")
    client_js_path = ROOT_DIR / "scripts" / "qwapqwap_client.js"

    class RoomHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def _send_json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
            body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Qwap-Token")
            self.end_headers()
            self.wfile.write(body)

        def _send_file(self, path: Path, content_type: str) -> None:
            if not path.exists():
                self._send_json({"error": f"File not found: {path.name}"}, HTTPStatus.NOT_FOUND)
                return
            data = path.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(data)

        def _read_json(self) -> dict[str, Any]:
            raw_len = self.headers.get("Content-Length", "0")
            length = int(raw_len)
            if length < 0 or length > MAX_HTTP_BODY_BYTES:
                raise ValueError("Invalid Content-Length")
            raw = self.rfile.read(length) if length > 0 else b"{}"
            obj = json.loads(raw.decode("utf-8"))
            if not isinstance(obj, dict):
                raise ValueError("Body must be a JSON object")
            return obj

        def _get_token(self, qs: dict[str, list[str]]) -> str | None:
            return self.headers.get("X-Qwap-Token") or (qs.get("token", [None])[0])

        def do_OPTIONS(self) -> None:  # noqa: N802
            self._send_json({"ok": True})

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            qs = parse_qs(parsed.query)
            parts = [p for p in parsed.path.split("/") if p]
            try:
                if parsed.path in ("/", "/index.html"):
                    self._send_file(ui_path, "text/html; charset=utf-8")
                    return
                if parsed.path == "/qwapqwap_client.js":
                    self._send_file(client_js_path, "application/javascript; charset=utf-8")
                    return
                if parsed.path == "/health":
                    self._send_json(
                        {
                            "ok": True,
                            "server": "qwapqwap-room-server",
                            "version": "5.0-alpha",
                            "scenarioId": manager.default_scenario.get("id"),
                            "scenarioTitle": manager.default_scenario.get("title"),
                            "knowledgePackageVersion": (manager.knowledge_pkg or {}).get("version"),
                            "activeRooms": len(manager.rooms),
                        }
                    )
                    return
                if parsed.path == "/rooms":
                    rooms = manager.list_rooms()
                    self._send_json(
                        {
                            "listingEnabled": manager.allow_room_listing,
                            "activeRooms": len(manager.rooms),
                            "rooms": rooms,
                        }
                    )
                    return

                # /rooms/:roomId/(view|events|endings|goals)
                if len(parts) == 3 and parts[0] == "rooms":
                    room = manager.get_room(parts[1])
                    action = parts[2]
                    token = self._get_token(qs)
                    req_viewer = qs.get("viewer", [None])[0]
                    seat = room.authorize(token, requested_viewer=req_viewer)

                    if action == "view":
                        self._send_json(room.get_view_for_seat(seat, viewer_override=req_viewer))
                        return
                    if action == "endings":
                        self._send_json(room.runtime.evaluate_endings())
                        return
                    if action == "goals":
                        if seat["viewer"] != "gm_only":
                            all_g = room.runtime.evaluate_player_goals()
                            own = all_g.get(seat["playerId"])
                            self._send_json({seat["playerId"]: own} if own else {})
                        else:
                            self._send_json(room.runtime.evaluate_player_goals())
                        return
                    if action == "events":
                        # Server-Sent Events (SSE) real-time push stream!
                        sub_id, q = room.subscribe(seat)
                        self.send_response(HTTPStatus.OK)
                        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                        self.send_header("Cache-Control", "no-cache")
                        self.send_header("Connection", "keep-alive")
                        self.send_header("Access-Control-Allow-Origin", "*")
                        self.end_headers()
                        try:
                            # Send initial state snapshot immediately upon connect
                            init_evt = {"event": "connected", "snapshot": room.get_view_for_seat(seat)}
                            self.wfile.write(f"data: {json.dumps(init_evt, ensure_ascii=False)}\n\n".encode("utf-8"))
                            self.wfile.flush()
                            while True:
                                try:
                                    msg = q.get(timeout=15.0)
                                    self.wfile.write(f"data: {json.dumps(msg, ensure_ascii=False)}\n\n".encode("utf-8"))
                                    self.wfile.flush()
                                except queue.Empty:
                                    self.wfile.write(b": heartbeat\n\n")
                                    self.wfile.flush()
                        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                            pass
                        finally:
                            room.unsubscribe(sub_id)
                        return

                self._send_json({"error": f"Not found: {parsed.path}"}, HTTPStatus.NOT_FOUND)
            except PermissionError as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.FORBIDDEN)
            except KeyError as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.NOT_FOUND)
            except ValueError as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            except Exception as exc:
                sys.stderr.write(f"[qwapqwap-rooms] ERROR (GET): {type(exc).__name__}: {_redact_log_secrets(str(exc))}\n")
                self._send_json({"error": "요청 처리 중 내부 오류가 발생했습니다."}, HTTPStatus.INTERNAL_SERVER_ERROR)

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            qs = parse_qs(parsed.query)
            parts = [p for p in parsed.path.split("/") if p]
            try:
                body = self._read_json()
                if parsed.path == "/rooms":
                    res = manager.create_room(
                        room_name=str(body.get("roomName", "")),
                        scenario_override=body.get("scenario"),
                    )
                    self._send_json(res, HTTPStatus.CREATED)
                    return

                if len(parts) == 3 and parts[0] == "rooms":
                    room = manager.get_room(parts[1])
                    action = parts[2]

                    if action == "join":
                        res = room.join(
                            player_name=str(body.get("playerName", "")),
                            role=str(body.get("role", "PLAYER")),
                            character_id=body.get("characterId"),
                            invite_token=body.get("inviteToken"),
                        )
                        self._send_json(res)
                        return

                    token = self._get_token(qs)
                    req_viewer = body.get("viewer")
                    seat = room.authorize(token, requested_viewer=req_viewer)

                    if action == "invites":
                        res = room.create_character_invite(seat, str(body.get("characterId", "")))
                        self._send_json(res, HTTPStatus.CREATED)
                        return
                    if action == "step":
                        res = room.step_for_seat(seat, body.get("action", body), expected_version=body.get("expectedVersion"))
                        self._send_json(res)
                        return
                    if action == "patch":
                        res = room.patch_for_gm(seat, body.get("patch", body), expected_version=body.get("expectedVersion"))
                        self._send_json(res)
                        return
                    if action == "roll":
                        room.touch()
                        roll_seed = body.get("seed") if seat["viewer"] == "gm_only" else None
                        res = room.runtime.roll_dice(str(body.get("formula", "2d6")), seed=roll_seed)
                        self._send_json(res)
                        return
                    if action == "feedback":
                        res = manager.record_feedback(room, seat, body)
                        self._send_json(res, HTTPStatus.CREATED)
                        return

                self._send_json({"error": f"Not found: {parsed.path}"}, HTTPStatus.NOT_FOUND)
            except PermissionError as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.FORBIDDEN)
            except KeyError as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.NOT_FOUND)
            except OverflowError as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.TOO_MANY_REQUESTS)
            except RuntimeError as exc:
                if str(exc).startswith("VERSION_CONFLICT:"):
                    latest = int(str(exc).split(":", 1)[1])
                    self._send_json({"error": "상태 버전이 변경되었습니다. 최신 상태를 반영 후 다시 시도하세요.", "latestVersion": latest}, HTTPStatus.CONFLICT)
                else:
                    sys.stderr.write(f"[qwapqwap-rooms] ERROR (POST): {type(exc).__name__}: {_redact_log_secrets(str(exc))}\n")
                    self._send_json({"error": "요청 처리 중 내부 오류가 발생했습니다."}, HTTPStatus.INTERNAL_SERVER_ERROR)
            except ValueError as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            except Exception as exc:
                sys.stderr.write(f"[qwapqwap-rooms] ERROR (POST): {type(exc).__name__}: {_redact_log_secrets(str(exc))}\n")
                self._send_json({"error": "요청 처리 중 내부 오류가 발생했습니다."}, HTTPStatus.INTERNAL_SERVER_ERROR)

        def log_message(self, fmt: str, *args: Any) -> None:
            safe_msg = _redact_log_secrets(fmt % args)
            sys.stderr.write(f"[qwapqwap-rooms] {self.address_string()} - {safe_msg}\n")

    return ThreadingHTTPServer((host, port), RoomHandler)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="QwapQwap Multi-Device Room Server (Token Auth + SSE + Live UI)")
    parser.add_argument("scenario", nargs="?", default=str(ROOT_DIR / "examples" / "trpg_submerged4.json"))
    parser.add_argument("--knowledge-package", default=str(ROOT_DIR / "sim_lab" / "releases" / "knowledge_latest.json"))
    parser.add_argument("--state-dir", default=str(ROOT_DIR / "playtest_logs" / "rooms"))
    parser.add_argument("--feedback-log", default=str(ROOT_DIR / "playtest_logs" / "playtest_feedback.jsonl"))
    parser.add_argument("--host", default="127.0.0.1", help="Use 0.0.0.0 for LAN mobile/multi-device playtest")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--allow-room-listing", action="store_true", help="Expose active room summaries on GET /rooms (local LAN dev only)")
    parser.add_argument("--max-rooms", type=int, default=32, help="Maximum concurrent rooms before returning HTTP 429")
    parser.add_argument("--idle-ttl", type=float, default=3600.0, help="Idle room expiration TTL in seconds")
    args = parser.parse_args(argv)

    sc = json.loads(Path(args.scenario).read_text(encoding="utf-8-sig"))
    kpkg = None
    if args.knowledge_package and Path(args.knowledge_package).exists():
        kpkg = json.loads(Path(args.knowledge_package).read_text(encoding="utf-8-sig"))

    mgr = RoomManager(
        sc,
        knowledge_pkg=kpkg,
        state_dir=Path(args.state_dir) if args.state_dir else None,
        feedback_path=Path(args.feedback_log) if args.feedback_log else None,
        allow_room_listing=args.allow_room_listing,
        max_rooms=args.max_rooms,
        idle_ttl_seconds=args.idle_ttl,
    )
    srv = create_room_http_server(mgr, host=args.host, port=args.port)
    sys.stderr.write(
        f"[qwapqwap-rooms] Serving '{sc.get('title')}' (knowledge v{(kpkg or {}).get('version', 0)}) "
        f"on http://{args.host}:{args.port}\n"
    )
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        sys.stderr.write("[qwapqwap-rooms] Shutting down...\n")
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
