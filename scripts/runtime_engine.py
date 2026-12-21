#!/usr/bin/env python3
"""
QwapQwap Scenario Skill — Live Runtime Engine (v3.1 Hardened)
Zero-dependency Python 3 runtime for attaching validated scenarios directly to:
  - Games (real-time NPC dialogue, memory ledger patch, worldFlags, chapter gating, ending evaluation)
  - TRPG (6-step AI GM loop, GM-only chargen tables, multiplayer sheets, dice roller, fair Doom Clock, Co-Pilot)
  - Murder Mystery (5-phase state machine, strict character:<id> visibility firewall,
                    private clues, isolated 1:1 secret talk logs, tie-safe voting, AI suspect guard)

Interfaces:
  1) Python library: from runtime_engine import ScenarioRuntime, roll_dice
  2) CLI / JSON pipe: init | view | context | guard | patch | roll | endings
  3) Local HTTP JSON bridge: serve <scenario.json> --port 8765 (127.0.0.1, thread-safe, atomic saves)
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import random
import re
import secrets
import sys
import tempfile
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

# Reuse shared constants from validate_scenario when available
try:
    from validate_scenario import META_LEAK_TERMS, VALID_REL_STAGES, VALID_VISIBILITY
except ImportError:
    sys.path.insert(0, str(Path(__file__).parent))
    from validate_scenario import META_LEAK_TERMS, VALID_REL_STAGES, VALID_VISIBILITY

VALID_MM_PHASES = [
    "prep",
    "investigate_1",
    "secret_talk",
    "investigate_2",
    "discuss",
    "vote_and_ending",
]

VALID_ROLE_MODES = {
    "game_npc",
    "game_director",
    "trpg_gm",
    "trpg_copilot",
    "mm_host",
    "mm_suspect",
}

MAX_HTTP_BODY_BYTES = 1_048_576  # 1 MiB safety limit

_DICE_RE = re.compile(r"^\s*(\d{1,3})[dD](\d{1,4})\s*([+-]\s*\d{1,4})?\s*$")


def _normalize_match_text(text: str) -> str:
    """Normalize whitespace and case for spoiler/meta term matching."""
    return re.sub(r"\s+", " ", text).strip().casefold()


def _is_valid_viewer(viewer: str) -> bool:
    if viewer in ("player_public", "gm_only"):
        return True
    return isinstance(viewer, str) and viewer.startswith("character:") and len(viewer) > len("character:")


def _is_valid_visibility(vis: str) -> bool:
    if vis in VALID_VISIBILITY:
        return True
    return isinstance(vis, str) and vis.startswith("character:") and len(vis) > len("character:")


def _derive_session_seed(rng_seed: str | int, counter: int) -> int:
    """Deterministically derive an integer RNG seed from (rngSeed, rngCounter)."""
    digest = hashlib.sha256(f"{rng_seed}:{counter}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big")


def roll_dice(formula: str, seed: int | None = None) -> dict[str, Any]:
    """Deterministic-optional dice roller supporting NdM, NdM+K, NdM-K (e.g., 2d6+2, 1d100, 1d20-1)."""
    if not isinstance(formula, str):
        raise ValueError("Dice formula must be a string (e.g., '2d6+1', '1d100').")
    m = _DICE_RE.match(formula)
    if not m:
        raise ValueError(f"Unsupported dice formula '{formula}'. Expected NdM[+/-K], e.g. '2d6+2' or '1d100'.")
    count = int(m.group(1))
    sides = int(m.group(2))
    mod = int(m.group(3).replace(" ", "")) if m.group(3) else 0
    if count < 1 or count > 100 or sides < 2 or sides > 1000:
        raise ValueError(f"Dice bounds out of range: count={count} (1..100), sides={sides} (2..1000).")
    rng = random.Random(seed) if seed is not None else random.SystemRandom()
    rolls = [rng.randint(1, sides) for _ in range(count)]
    total = sum(rolls) + mod
    result: dict[str, Any] = {
        "formula": f"{count}d{sides}{f'{mod:+d}' if mod else ''}",
        "rolls": rolls,
        "modifier": mod,
        "total": total,
    }
    # Convenience tier hint for standard 2d6 PbtA-style systems
    if count == 2 and sides == 6:
        if total >= 10:
            result["tier2d6"] = "strong_hit"
        elif total >= 7:
            result["tier2d6"] = "partial_hit"
        else:
            result["tier2d6"] = "miss"
    return result


def _eval_flag_condition(expr: str, flags: dict[str, Any]) -> bool:
    """Safe recursive-descent boolean evaluator for flag expressions.
    Supports case-insensitive AND/OR/NOT, &&/||/!, parentheses, and flag identifiers.
    """
    if not isinstance(expr, str) or not expr.strip():
        return False

    raw_tokens = re.findall(r"\(|\)|&&|\|\||!|[A-Za-z0-9_\-]+", expr)
    if not raw_tokens:
        return False

    tokens: list[str] = []
    for tok in raw_tokens:
        up = tok.upper()
        if tok == "&&" or up == "AND":
            tokens.append("AND")
        elif tok == "||" or up == "OR":
            tokens.append("OR")
        elif tok == "!" or up == "NOT":
            tokens.append("NOT")
        else:
            tokens.append(tok)

    pos = 0

    def peek() -> str | None:
        return tokens[pos] if pos < len(tokens) else None

    def consume() -> str:
        nonlocal pos
        tok = tokens[pos]
        pos += 1
        return tok

    def parse_or() -> bool:
        val = parse_and()
        while peek() == "OR":
            consume()
            right = parse_and()
            val = val or right
        return val

    def parse_and() -> bool:
        val = parse_not()
        while peek() == "AND":
            consume()
            right = parse_not()
            val = val and right
        return val

    def parse_not() -> bool:
        if peek() == "NOT":
            consume()
            return not parse_not()
        return parse_primary()

    def parse_primary() -> bool:
        tok = peek()
        if tok is None or tok in (")", "AND", "OR"):
            return False
        if tok == "(":
            consume()
            val = parse_or()
            if peek() == ")":
                consume()
            return val
        consume()
        return bool(flags.get(tok, False))

    return parse_or()


class ScenarioRuntime:
    """Thread-safe deterministic live narrative engine backed by an immutable scenario JSON + mutable SessionState."""

    def __init__(
        self,
        scenario: dict[str, Any],
        state: dict[str, Any] | None = None,
        *,
        rng_seed: str | int | None = None,
    ) -> None:
        if not isinstance(scenario, dict):
            raise ValueError("Scenario data must be a JSON object (dict).")
        self._lock = threading.RLock()
        self.scenario: dict[str, Any] = copy.deepcopy(scenario)
        if state is not None:
            self.state: dict[str, Any] = copy.deepcopy(state)
            self.state.setdefault("rngSeed", str(rng_seed) if rng_seed is not None else secrets.token_hex(16))
            self.state.setdefault("rngCounter", 0)
        else:
            self.state = self._init_state(rng_seed=rng_seed)

    @classmethod
    def from_file(cls, scenario_path: str | Path, state_path: str | Path | None = None) -> "ScenarioRuntime":
        sc_data = json.loads(Path(scenario_path).read_text(encoding="utf-8-sig"))
        st_data = None
        if state_path is not None and Path(state_path).exists():
            st_data = json.loads(Path(state_path).read_text(encoding="utf-8-sig"))
        return cls(sc_data, st_data)

    def _init_state(self, *, rng_seed: str | int | None = None) -> dict[str, Any]:
        genre = self.scenario.get("genreModule", "game")
        rt_cfg = self.scenario.get("runtimeConfig") if isinstance(self.scenario.get("runtimeConfig"), dict) else {}
        grt = self.scenario.get("gameRuntime") if isinstance(self.scenario.get("gameRuntime"), dict) else {}
        trt = self.scenario.get("talemoaRuntime") if isinstance(self.scenario.get("talemoaRuntime"), dict) else {}

        chapters = grt.get("chapters") if isinstance(grt.get("chapters"), list) else []
        first_chapter = chapters[0].get("id") if chapters and isinstance(chapters[0], dict) else None

        doom_max = rt_cfg.get("doomClockMax", 4)
        if not isinstance(doom_max, int) or isinstance(doom_max, bool) or doom_max < 1:
            doom_max = 4

        phases = rt_cfg.get("phases")
        if not isinstance(phases, list) or not phases:
            phases = list(VALID_MM_PHASES)

        live_memories: dict[str, dict[str, Any]] = {}
        for ch in self.scenario.get("characterMemories", []):
            if isinstance(ch, dict) and isinstance(ch.get("characterId"), str):
                live_memories[ch["characterId"]] = copy.deepcopy(ch)

        return {
            "runtimeVersion": "3.5",
            "pinnedRuleVersion": None,
            "scenarioId": self.scenario.get("id", "unknown"),
            "genreModule": genre,
            "rngSeed": str(rng_seed) if rng_seed is not None else secrets.token_hex(16),
            "rngCounter": 0,
            "turnCount": 0,
            "worldFlags": {},
            "currentChapter": first_chapter,
            "visitedChapters": [first_chapter] if first_chapter else [],
            "currentScene": 0,
            "doomClock": 0,
            "doomClockMax": doom_max,
            "doomClockHistory": [],
            "pendingRoll": None,
            "players": {},
            "playerGoals": {},
            "npcStates": {},
            "recentIntentHistory": [],
            "phase": phases[0] if genre == "murder-mystery" else None,
            "phases": phases if genre == "murder-mystery" else [],
            "truthUnlocked": False,
            "publicClues": [],
            "playerClues": {},
            "secretTalkLogs": [],
            "votes": {},
            "liveTimeline": [],
            "characterMemories": live_memories,
            "eventLog": [],
            "talemoaMode": trt.get("mode"),
        }

    def pin_rule_version(self, version: int | None) -> None:
        """Pin this session to a specific KnowledgePackage version so live releases never mutate in-flight sessions."""
        with self._lock:
            if self.state.get("pinnedRuleVersion") is None and version is not None:
                self.state["pinnedRuleVersion"] = int(version)

    def roll_dice(self, formula: str, seed: int | None = None) -> dict[str, Any]:
        """Session-aware dice roller: derives reproducible seeds from (rngSeed, rngCounter) when seed is omitted."""
        with self._lock:
            if seed is not None:
                return roll_dice(formula, seed=seed)
            rng_seed = self.state.get("rngSeed")
            if rng_seed is None:
                rng_seed = secrets.token_hex(16)
                self.state["rngSeed"] = rng_seed
            counter = int(self.state.get("rngCounter", 0))
            derived = _derive_session_seed(rng_seed, counter)
            self.state["rngCounter"] = counter + 1
            return roll_dice(formula, seed=derived)

    def reset(self) -> dict[str, Any]:
        with self._lock:
            self.state = self._init_state()
            return self.export_state()

    def export_state(self) -> dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self.state)

    def save_state(self, path: str | Path) -> None:
        """Atomically persist SessionState JSON so concurrent writes or crashes never corrupt saves."""
        with self._lock:
            out = Path(path)
            out.parent.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(self.state, ensure_ascii=False, indent=2)
            fd, tmp_name = tempfile.mkstemp(prefix=".qwap_state_", suffix=".tmp", dir=str(out.parent))
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    fh.write(payload)
                os.replace(tmp_name, out)
            except Exception:
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
                raise

    def _all_timeline_events(self) -> list[dict[str, Any]]:
        base = [e for e in self.scenario.get("timeline", []) if isinstance(e, dict)]
        live = [e for e in self.state.get("liveTimeline", []) if isinstance(e, dict)]
        return base + live

    def _forbidden_terms(self) -> list[str]:
        terms: list[str] = []
        for t in self.scenario.get("forbiddenSpoilerTerms", []):
            if isinstance(t, str) and t.strip():
                terms.append(t.strip())
        rt_cfg = self.scenario.get("runtimeConfig")
        if isinstance(rt_cfg, dict):
            for t in rt_cfg.get("extraForbiddenTerms", []):
                if isinstance(t, str) and t.strip():
                    terms.append(t.strip())
        return terms

    def _filter_canon(self, viewer: str) -> list[str]:
        """Safe-by-default canon filtering:
        - Legacy plain strings in `canon` are treated as `gm_only` so hidden world laws/tricks NEVER leak to players!
        - Structured entries `{ "fact": "...", "visibility": "player_public" | "character:<id>" | "gm_only" }`
          are exposed strictly to matching viewers.
        """
        raw_canon = self.scenario.get("canon", [])
        if not isinstance(raw_canon, list):
            return []
        visible: list[str] = []
        for item in raw_canon:
            if isinstance(item, str):
                if viewer == "gm_only":
                    visible.append(item)
            elif isinstance(item, dict) and isinstance(item.get("fact"), str):
                vis = item.get("visibility", "gm_only")
                if viewer == "gm_only" or vis == "player_public" or vis == viewer:
                    visible.append(item["fact"])
        return visible

    def _is_event_time_unlocked(self, ev: dict[str, Any]) -> bool:
        """Check optional runtime gating fields (`unlockChapter`, `unlockPhase`, `unlockFlag`) on timeline events."""
        unlock_flag = ev.get("unlockFlag")
        if isinstance(unlock_flag, str) and unlock_flag.strip():
            if not _eval_flag_condition(unlock_flag, self.state.get("worldFlags", {})):
                return False

        unlock_ch = ev.get("unlockChapter")
        if isinstance(unlock_ch, str) and unlock_ch.strip():
            visited = self.state.get("visitedChapters", [])
            if unlock_ch != self.state.get("currentChapter") and unlock_ch not in visited:
                return False

        unlock_phase = ev.get("unlockPhase")
        if isinstance(unlock_phase, str) and unlock_phase.strip():
            phases = self.state.get("phases") or VALID_MM_PHASES
            cur_phase = self.state.get("phase")
            if unlock_phase in phases and cur_phase in phases:
                if phases.index(cur_phase) < phases.index(unlock_phase):
                    return False
        return True

    def _visible_game_chapters(self, grt: dict[str, Any]) -> list[dict[str, Any]]:
        """Expose only chapters up to currentChapter (and already-visited chapters) so future twists don't leak."""
        chapters = grt.get("chapters", [])
        if not isinstance(chapters, list):
            return []
        cur_id = self.state.get("currentChapter")
        visited = set(self.state.get("visitedChapters", []))
        cur_idx = next(
            (i for i, ch in enumerate(chapters) if isinstance(ch, dict) and ch.get("id") == cur_id),
            0,
        )
        out = []
        for i, ch in enumerate(chapters):
            if not isinstance(ch, dict):
                continue
            cid = ch.get("id")
            if i <= cur_idx or cid in visited:
                out.append(
                    {
                        "id": cid,
                        "title": ch.get("title"),
                        "playGoal": ch.get("playGoal"),
                    }
                )
        return out

    # ------------------------------------------------------------------
    # 1. Visibility Firewall
    # ------------------------------------------------------------------
    def get_view(self, viewer: str = "player_public") -> dict[str, Any]:
        """Return a strictly visibility-filtered snapshot of the scenario and live session."""
        if not _is_valid_viewer(viewer):
            raise ValueError(f"Invalid viewer '{viewer}'. Use 'player_public', 'gm_only', or 'character:<id>'.")

        with self._lock:
            genre = self.scenario.get("genreModule", "game")
            all_events = self._all_timeline_events()

            if viewer == "gm_only":
                return {
                    "viewer": "gm_only",
                    "scenario": copy.deepcopy(self.scenario),
                    "state": copy.deepcopy(self.state),
                    "timeline": all_events,
                }

            char_id: str | None = viewer.split(":", 1)[1] if viewer.startswith("character:") else None
            char_mem: dict[str, Any] | None = None
            char_known_ids: set[str] = set()
            if char_id is not None:
                raw_mem = self.state["characterMemories"].get(char_id)
                if raw_mem is not None:
                    char_mem = copy.deepcopy(raw_mem)
                    char_known_ids = set(char_mem.get("knownFacts", []))

            # Filter timeline strictly by visibility + time-gate + character's own knownFacts
            visible_timeline: list[dict[str, Any]] = []
            for ev in all_events:
                if not self._is_event_time_unlocked(ev):
                    continue
                vis = ev.get("visibility")
                eid = ev.get("id")
                if vis == "player_public":
                    visible_timeline.append(copy.deepcopy(ev))
                elif char_id is not None and (vis == viewer or eid in char_known_ids):
                    visible_timeline.append(copy.deepcopy(ev))

            # Never leak lateMeaning of motifReframing or spoiler-heavy `theme` before truth unlock
            motif = self.scenario.get("motifReframing")
            public_motif = None
            if isinstance(motif, dict):
                public_motif = {
                    "motif": motif.get("motif"),
                    "earlyMeaning": motif.get("earlyMeaning"),
                }
                if self.state.get("truthUnlocked"):
                    public_motif["lateMeaning"] = motif.get("lateMeaning")

            view: dict[str, Any] = {
                "viewer": viewer,
                "id": self.scenario.get("id"),
                "title": self.scenario.get("title"),
                "genreModule": genre,
                "publicSummary": self.scenario.get("publicSummary"),
                "motif": public_motif,
                "publicCanon": self._filter_canon(viewer),
                "turnCount": self.state["turnCount"],
                "worldFlags": copy.deepcopy(self.state["worldFlags"]),
                "timeline": visible_timeline,
            }
            if self.state.get("truthUnlocked"):
                view["theme"] = self.scenario.get("theme")

            # Genre-specific public surfaces (carefully scrubbed of hidden truths & future twists)
            grt = self.scenario.get("gameRuntime")
            if genre == "game" and isinstance(grt, dict):
                view["game"] = {
                    "currentChapter": self.state.get("currentChapter"),
                    "chapters": self._visible_game_chapters(grt),
                }

            trt = self.scenario.get("talemoaRuntime")
            if isinstance(trt, dict):
                mode = trt.get("mode")
                if mode == "TRPG":
                    scenes = trt.get("scenes", [])
                    idx = self.state.get("currentScene", 0)
                    cur_scene = None
                    if isinstance(scenes, list) and 0 <= idx < len(scenes) and isinstance(scenes[idx], dict):
                        sc = scenes[idx]
                        cur_scene = {
                            "index": idx,
                            "name": sc.get("name"),
                            "desc": sc.get("desc"),
                            "choices": copy.deepcopy(sc.get("choices", [])),
                        }
                    # Note: GM-only chargen tables (`runtimeConfig.gmOnlyTables`) are NEVER included here!
                    view["trpg"] = {
                        "vitalName": trt.get("vitalName"),
                        "intro": trt.get("intro"),
                        "roles": copy.deepcopy(trt.get("roles", [])),
                        "players": copy.deepcopy(self.state.get("players", {})),
                        "currentScene": cur_scene,
                        "doomClock": self.state["doomClock"],
                        "doomClockMax": self.state["doomClockMax"],
                        "pendingRoll": copy.deepcopy(self.state["pendingRoll"]),
                    }
                elif mode == "MM":
                    suspects_public = []
                    self_is_culprit: bool | None = None
                    char_name = char_mem.get("name", "") if isinstance(char_mem, dict) else ""
                    for sp in trt.get("suspects", []):
                        if isinstance(sp, dict):
                            sp_name = sp.get("name", "")
                            # Identify ONLY whether the viewing character themselves is the culprit
                            if char_id is not None and (
                                sp.get("characterId") == char_id
                                or (sp_name and char_name and (sp_name == char_name or char_name.startswith(sp_name)))
                            ):
                                self_is_culprit = bool(sp.get("isCulprit", False))
                            # NEVER expose isCulprit or confront in the public suspect list!
                            suspects_public.append(
                                {
                                    "name": sp_name,
                                    "alibi": sp.get("alibi"),
                                }
                            )
                    mm_view: dict[str, Any] = {
                        "phase": self.state.get("phase"),
                        "role": trt.get("role"),
                        "intro": trt.get("intro"),
                        "publicClues": copy.deepcopy(self.state["publicClues"]),
                        "suspects": suspects_public,
                        "truthUnlocked": bool(self.state.get("truthUnlocked")),
                    }
                    if self.state.get("truthUnlocked"):
                        mm_view["truth"] = trt.get("truth")
                        mm_view["votes"] = copy.deepcopy(self.state["votes"])
                    view["murderMystery"] = mm_view

                    if char_id is not None:
                        view["_selfIsCulprit"] = self_is_culprit

            # Character-private ledger (strictly isolated to char_id)
            if char_id is not None:
                private_talks = [
                    copy.deepcopy(log)
                    for log in self.state.get("secretTalkLogs", [])
                    if char_id in log.get("participants", [])
                ]
                private_clues = copy.deepcopy(self.state.get("playerClues", {}).get(char_id, []))
                cp: dict[str, Any] = {
                    "characterId": char_id,
                    "memory": char_mem,
                    "privateClues": private_clues,
                    "secretTalkLogs": private_talks,
                }
                p_goal = self.state.get("playerGoals", {}).get(char_id)
                if isinstance(p_goal, dict):
                    cp["secretGoal"] = copy.deepcopy(p_goal)
                if "_selfIsCulprit" in view:
                    cp["isCulprit"] = view.pop("_selfIsCulprit")
                view["characterPrivate"] = cp

            return view

    # ------------------------------------------------------------------
    # 2. LLM Context Builder
    # ------------------------------------------------------------------
    def build_prompt_context(
        self,
        viewer: str,
        role_mode: str,
        player_action: str = "",
        dice_roll: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Build a role-appropriate, visibility-safe prompt payload for an LLM turn."""
        if role_mode not in VALID_ROLE_MODES:
            raise ValueError(f"Invalid role_mode '{role_mode}'. Expected one of {sorted(VALID_ROLE_MODES)}.")

        internal_viewer = "gm_only" if role_mode in ("trpg_gm", "trpg_copilot", "mm_host", "game_director") else viewer
        if role_mode in ("game_npc", "mm_suspect") and not viewer.startswith("character:"):
            raise ValueError(f"role_mode '{role_mode}' requires viewer='character:<id>' for strict isolation.")

        ctx_view = self.get_view(internal_viewer)
        output_guard_viewer = "gm_only" if role_mode == "trpg_copilot" else viewer

        guardrails = [
            "출력에 forbiddenSpoilerTerms 및 GM 설계 메타 용어를 포함하지 마세요.",
            "Show, Don't Tell을 유지하고, characterMemories의 relationships.toneNote와 knownFacts를 반드시 반영하세요.",
            "서술과 함께 변경된 상태를 statePatch JSON으로 반환하세요.",
        ]
        if role_mode == "trpg_gm":
            guardrails.append("일반 탐색으로 doomClock을 올리지 말고, 실패 시에도 Fail Forward로 새로운 분기를 여세요.")
            guardrails.append("GM 비공개 결과표와 사건의 진실을 플레이어에게 직접 누설하지 마세요.")
        elif role_mode == "trpg_copilot":
            guardrails.append("인간 GM 전용 코파일럿: 즉흥 서술 2안, 영향받는 NPC 반응, 권장 statePatch를 간결히 제안하세요.")
        elif role_mode == "mm_suspect":
            guardrails.append("본인의 characterPrivate 시트와 공개 단서, 본인이 참여한 밀담만 알고 있습니다. 타인의 비밀은 모릅니다.")
            guardrails.append("진범이더라도 자발적으로 자백하지 말고, 결정적 모순 증거가 제시될 때만 동요하세요.")
        elif role_mode == "mm_host":
            guardrails.append("vote_and_ending 전에는 진상(truth)이나 타인의 비밀을 공개하지 마세요.")

        return {
            "roleMode": role_mode,
            "targetViewer": viewer,
            "outputGuardViewer": output_guard_viewer,
            "promptTemplateRef": "prompts/05_live_runtime.md",
            "guardrails": guardrails,
            "playerAction": player_action,
            "diceRoll": dice_roll,
            "context": ctx_view,
            "expectedOutputKeys": ["narration", "speaker", "requiresRoll", "statePatch"],
        }

    # ------------------------------------------------------------------
    # 3. Real-Time Output Spoiler & Meta-Leak Guard
    # ------------------------------------------------------------------
    def guard_output(self, text: str, viewer: str = "player_public") -> dict[str, Any]:
        """Validate LLM-generated narration/dialogue BEFORE displaying it to a player."""
        if not _is_valid_viewer(viewer):
            raise ValueError(f"Invalid viewer '{viewer}'.")
        if not isinstance(text, str):
            return {
                "ok": False,
                "viewer": viewer,
                "violations": ["[TYPE] 출력 텍스트는 문자열이어야 합니다."],
                "warnings": [],
            }

        if viewer == "gm_only":
            return {"ok": True, "viewer": viewer, "violations": [], "warnings": []}

        with self._lock:
            violations: list[str] = []
            warnings: list[str] = []
            norm_text = _normalize_match_text(text)

            # 1) Forbidden spoiler terms (whitespace & case normalized)
            if not self.state.get("truthUnlocked"):
                for term in self._forbidden_terms():
                    if _normalize_match_text(term) in norm_text:
                        violations.append(f"[SPOILER] 금지 스포일러 어휘 노출: '{term}'")

            # 2) GM / Author meta terms
            for mterm in META_LEAK_TERMS:
                if _normalize_match_text(mterm) in norm_text:
                    violations.append(f"[META_LEAK] GM/설계 메타 용어 노출: '{mterm}'")

            # 3) Character secret leak check
            if not self.state.get("truthUnlocked"):
                self_id = viewer.split(":", 1)[1] if viewer.startswith("character:") else None
                for cid, mem in self.state["characterMemories"].items():
                    for sec in mem.get("secretsHeld", []):
                        if isinstance(sec, str) and len(sec.strip()) >= 12:
                            if _normalize_match_text(sec) in norm_text:
                                if cid == self_id:
                                    warnings.append(
                                        f"[SELF_SECRET] 화자('{cid}') 자신의 미공개 비밀 원문이 발화에 포함되었습니다. 의도된 고백인지 확인하세요."
                                    )
                                else:
                                    violations.append(f"[SECRET_LEAK] 타 인물('{cid}')의 비공개 비밀 원문 노출")

            return {
                "ok": len(violations) == 0,
                "viewer": viewer,
                "violations": violations,
                "warnings": warnings,
            }

    # ------------------------------------------------------------------
    # 4. State Patch Application
    # ------------------------------------------------------------------
    def apply_patch(self, patch: dict[str, Any]) -> dict[str, Any]:
        """Apply a structured turn StatePatch to SessionState safely (thread-safe)."""
        if not isinstance(patch, dict):
            raise ValueError("StatePatch must be a JSON object (dict).")

        with self._lock:
            warnings: list[str] = []
            self.state["turnCount"] += 1
            turn = self.state["turnCount"]

            # worldFlags
            wf = patch.get("worldFlags")
            if wf is not None:
                if isinstance(wf, dict):
                    for k, v in wf.items():
                        if isinstance(k, str) and k.strip():
                            self.state["worldFlags"][k.strip()] = v
                else:
                    warnings.append("worldFlags must be an object; ignored.")

            # currentChapter / visitedChapters
            if isinstance(patch.get("currentChapter"), str) and patch["currentChapter"].strip():
                ch_id = patch["currentChapter"].strip()
                self.state["currentChapter"] = ch_id
                visited = self.state.setdefault("visitedChapters", [])
                if ch_id not in visited:
                    visited.append(ch_id)

            # currentScene
            if isinstance(patch.get("currentScene"), int) and not isinstance(patch.get("currentScene"), bool):
                self.state["currentScene"] = max(0, patch["currentScene"])

            # doomClockDelta
            dc_delta = patch.get("doomClockDelta")
            if dc_delta is not None:
                if isinstance(dc_delta, int) and not isinstance(dc_delta, bool) and dc_delta != 0:
                    reason = patch.get("doomClockReason", "")
                    if dc_delta > 0 and (not isinstance(reason, str) or not reason.strip()):
                        warnings.append("doomClock 증가 시 공정한 위기 시계 규칙에 따라 doomClockReason 명시를 권장합니다.")
                    new_val = max(0, min(self.state["doomClockMax"], self.state["doomClock"] + dc_delta))
                    self.state["doomClock"] = new_val
                    self.state["doomClockHistory"].append(
                        {"turn": turn, "delta": dc_delta, "value": new_val, "reason": reason}
                    )
                elif not isinstance(dc_delta, int) or isinstance(dc_delta, bool):
                    warnings.append("doomClockDelta must be an integer; ignored.")

            # pendingRoll
            if "pendingRoll" in patch:
                pr = patch["pendingRoll"]
                if pr is None or isinstance(pr, dict):
                    self.state["pendingRoll"] = copy.deepcopy(pr)
                else:
                    warnings.append("pendingRoll must be an object or null; ignored.")

            # players (TRPG character sheets: stats, vital, role, inventory, traits)
            pl_ups = patch.get("playerUpdates")
            if isinstance(pl_ups, dict):
                players_bucket = self.state.setdefault("players", {})
                for pid, pdata in pl_ups.items():
                    if isinstance(pid, str) and pid.strip() and isinstance(pdata, dict):
                        cur_p = players_bucket.setdefault(pid.strip(), {})
                        cur_p.update(copy.deepcopy(pdata))

            # playerGoals (asymmetric secret objectives per character:<id>)
            pg_ups = patch.get("playerGoals")
            if isinstance(pg_ups, dict):
                pg_bucket = self.state.setdefault("playerGoals", {})
                for cid, gdata in pg_ups.items():
                    if isinstance(cid, str) and cid.strip() and isinstance(gdata, dict):
                        pg_bucket[cid.strip()] = copy.deepcopy(gdata)

            # recentIntentHistory append (bounded ring buffer for multi-turn intent pivot tracking)
            ih_add = patch.get("intentHistoryAppend")
            if isinstance(ih_add, dict):
                hist = self.state.setdefault("recentIntentHistory", [])
                hist.append(copy.deepcopy(ih_add))
                if len(hist) > 12:
                    del hist[:-12]

            # npcStates
            npc_st = patch.get("npcStates")
            if isinstance(npc_st, dict):
                for nid, vals in npc_st.items():
                    if isinstance(nid, str) and isinstance(vals, dict):
                        cur = self.state["npcStates"].setdefault(nid, {})
                        cur.update(copy.deepcopy(vals))

            # timelineAppend
            tl_add = patch.get("timelineAppend")
            if isinstance(tl_add, list):
                existing_events = self._all_timeline_events()
                max_order = max((e.get("order", 0) for e in existing_events if isinstance(e.get("order"), int)), default=0)
                existing_ids = {e.get("id") for e in existing_events if isinstance(e.get("id"), str)}
                for item in tl_add:
                    if not isinstance(item, dict):
                        warnings.append("timelineAppend entry must be an object; skipped.")
                        continue
                    ev_text = item.get("event")
                    vis = item.get("visibility", "player_public")
                    if not isinstance(ev_text, str) or not ev_text.strip():
                        warnings.append("timelineAppend entry missing event text; skipped.")
                        continue
                    if not _is_valid_visibility(vis):
                        warnings.append(f"timelineAppend invalid visibility '{vis}'; defaulted to 'gm_only'.")
                        vis = "gm_only"
                    max_order += 1
                    eid = item.get("id")
                    if not isinstance(eid, str) or not eid.strip() or eid in existing_ids:
                        eid = f"ev-live-{turn:03d}-{max_order:03d}"
                    existing_ids.add(eid)
                    self.state["liveTimeline"].append(
                        {
                            "id": eid,
                            "order": max_order,
                            "timeLabel": item.get("timeLabel", f"Turn {turn}"),
                            "event": ev_text.strip(),
                            "participants": item.get("participants", []) if isinstance(item.get("participants"), list) else [],
                            "visibility": vis,
                        }
                    )

            # memoryUpdates
            mem_ups = patch.get("memoryUpdates")
            if isinstance(mem_ups, list):
                for mu in mem_ups:
                    if not isinstance(mu, dict):
                        continue
                    cid = mu.get("characterId")
                    if cid not in self.state["characterMemories"]:
                        warnings.append(f"memoryUpdates: unknown characterId '{cid}'; skipped.")
                        continue
                    mem = self.state["characterMemories"][cid]
                    known = mem.setdefault("knownFacts", [])
                    for fid in mu.get("addKnownFacts", []) or []:
                        if isinstance(fid, str) and fid not in known:
                            known.append(fid)
                    secrets = mem.setdefault("secretsHeld", [])
                    for sec in mu.get("addSecrets", []) or []:
                        if isinstance(sec, str) and sec not in secrets:
                            secrets.append(sec)
                    for rev_sec in mu.get("revealSecrets", []) or []:
                        if rev_sec in secrets:
                            secrets.remove(rev_sec)

            # relationshipUpdates
            rel_ups = patch.get("relationshipUpdates")
            if isinstance(rel_ups, list):
                for ru in rel_ups:
                    if not isinstance(ru, dict):
                        continue
                    cid = ru.get("characterId")
                    tid = ru.get("targetId")
                    stage = ru.get("stage")
                    if cid not in self.state["characterMemories"]:
                        warnings.append(f"relationshipUpdates: unknown characterId '{cid}'; skipped.")
                        continue
                    if stage is not None and stage not in VALID_REL_STAGES:
                        warnings.append(f"relationshipUpdates: invalid stage '{stage}'; skipped.")
                        continue
                    rels = self.state["characterMemories"][cid].setdefault("relationships", [])
                    matched = next((r for r in rels if isinstance(r, dict) and r.get("targetId") == tid), None)
                    if matched is None:
                        rels.append(
                            {
                                "targetId": tid,
                                "stage": stage or "안면",
                                "lastEventId": ru.get("lastEventId"),
                                "toneNote": ru.get("toneNote", ""),
                            }
                        )
                    else:
                        if stage is not None:
                            matched["stage"] = stage
                        if "lastEventId" in ru:
                            matched["lastEventId"] = ru["lastEventId"]
                        if isinstance(ru.get("toneNote"), str):
                            matched["toneNote"] = ru["toneNote"]

            # clueTransfers
            clue_tx = patch.get("clueTransfers")
            if isinstance(clue_tx, list):
                for ct in clue_tx:
                    if not isinstance(ct, dict) or not isinstance(ct.get("clue"), str) or not ct["clue"].strip():
                        continue
                    clue_text = ct["clue"].strip()
                    owner = ct.get("owner")
                    is_public = bool(ct.get("public", False))
                    if isinstance(owner, str) and owner.strip():
                        bucket = self.state["playerClues"].setdefault(owner.strip(), [])
                        if clue_text not in bucket:
                            bucket.append(clue_text)
                    if is_public and clue_text not in self.state["publicClues"]:
                        self.state["publicClues"].append(clue_text)

            # secretTalkAppend (isolated 1:1 talks)
            st_add = patch.get("secretTalkAppend")
            if isinstance(st_add, list):
                for st in st_add:
                    if not isinstance(st, dict):
                        continue
                    parts = st.get("participants")
                    summary = st.get("summary")
                    if isinstance(parts, list) and len(parts) >= 2 and isinstance(summary, str) and summary.strip():
                        self.state["secretTalkLogs"].append(
                            {
                                "turn": turn,
                                "participants": [str(p) for p in parts],
                                "summary": summary.strip(),
                            }
                        )

            # phaseTransition (applied before votes check so same-patch transition + vote works cleanly)
            phase_next = patch.get("phaseTransition")
            if isinstance(phase_next, str) and phase_next.strip():
                allowed = self.state.get("phases") or VALID_MM_PHASES
                if phase_next in allowed:
                    self.state["phase"] = phase_next
                else:
                    warnings.append(f"phaseTransition '{phase_next}' not in allowed phases {allowed}; ignored.")

            # votes (validate against known MM suspects when available)
            votes = patch.get("votes")
            if isinstance(votes, dict):
                trt = self.scenario.get("talemoaRuntime")
                known_suspects = (
                    {s.get("name") for s in trt.get("suspects", []) if isinstance(s, dict) and s.get("name")}
                    if isinstance(trt, dict) and trt.get("mode") == "MM"
                    else set()
                )
                if self.scenario.get("genreModule") == "murder-mystery" and self.state.get("phase") not in (
                    "discuss",
                    "vote_and_ending",
                ):
                    warnings.append(f"투표가 '{self.state.get('phase')}' 페이즈에 기록되었습니다(권장: vote_and_ending).")
                for voter, target in votes.items():
                    if isinstance(voter, str) and isinstance(target, str):
                        if known_suspects and target not in known_suspects:
                            warnings.append(f"votes: 용의자 목록에 없는 대상 '{target}' (허용: {sorted(known_suspects)})")
                        self.state["votes"][voter] = target

            if patch.get("unlockTruth") is True:
                self.state["truthUnlocked"] = True

            self.state["eventLog"].append({"turn": turn, "patchKeys": sorted(patch.keys())})

            return {
                "applied": True,
                "turnCount": turn,
                "warnings": warnings,
                "worldFlags": copy.deepcopy(self.state["worldFlags"]),
                "doomClock": self.state["doomClock"],
                "phase": self.state["phase"],
            }

    def evaluate_player_goals(self) -> dict[str, Any]:
        """Evaluate competing per-player secret goals asymmetrically against current worldFlags."""
        with self._lock:
            flags = self.state.get("worldFlags", {})
            results: dict[str, Any] = {}
            for cid, gdata in self.state.get("playerGoals", {}).items():
                if not isinstance(gdata, dict):
                    continue
                cond = str(gdata.get("condition", ""))
                achieved = _eval_flag_condition(cond, flags) if cond.strip() else False
                results[cid] = {
                    "goal": gdata.get("goal"),
                    "condition": cond,
                    "achieved": achieved,
                }
            return results

    # ------------------------------------------------------------------
    # 5. Ending Evaluator
    # ------------------------------------------------------------------
    def evaluate_endings(self) -> dict[str, Any]:
        """Evaluate currently reachable/triggered endings based on genre and live state."""
        with self._lock:
            genre = self.scenario.get("genreModule")
            flags = self.state["worldFlags"]

            if genre == "game":
                grt = self.scenario.get("gameRuntime", {})
                endings = grt.get("endings", []) if isinstance(grt, dict) else []
                matched = []
                for end in endings:
                    if isinstance(end, dict):
                        cond = end.get("condition", "")
                        if _eval_flag_condition(cond, flags):
                            matched.append(copy.deepcopy(end))
                return {
                    "genre": "game",
                    "worldFlags": copy.deepcopy(flags),
                    "matchedEndings": matched,
                    "recommendedEnding": matched[0] if matched else None,
                }

            trt = self.scenario.get("talemoaRuntime", {})
            if genre == "trpg" and isinstance(trt, dict):
                dc = self.state["doomClock"]
                dc_max = self.state["doomClockMax"]
                if dc >= dc_max:
                    suggested = "endingBad"
                elif flags.get("truth_revealed") or flags.get("escaped_all"):
                    suggested = "endingTrue"
                else:
                    suggested = "endingNormal"
                return {
                    "genre": "trpg",
                    "doomClock": dc,
                    "doomClockMax": dc_max,
                    "suggestedKey": suggested,
                    "suggestedText": trt.get(suggested),
                    "openEndedEchoGuide": self.scenario.get("motifReframing"),
                }

            if genre == "murder-mystery" and isinstance(trt, dict):
                suspects = trt.get("suspects", [])
                culprit = next(
                    (s.get("name") for s in suspects if isinstance(s, dict) and s.get("isCulprit") is True), None
                )
                tally: dict[str, int] = {}
                for target in self.state["votes"].values():
                    tally[target] = tally.get(target, 0) + 1
                if tally:
                    max_votes = max(tally.values())
                    top_list = sorted(name for name, cnt in tally.items() if cnt == max_votes)
                    is_tie = len(top_list) > 1
                    top_voted = None if is_tie else top_list[0]
                else:
                    top_list = []
                    is_tie = False
                    top_voted = None

                caught = bool(culprit and not is_tie and top_voted == culprit)
                result: dict[str, Any] = {
                    "genre": "murder-mystery",
                    "phase": self.state["phase"],
                    "voteTally": tally,
                    "topVoted": top_voted,
                    "topVotedList": top_list,
                    "isTie": is_tie,
                    "truthUnlocked": bool(self.state.get("truthUnlocked")),
                }
                if self.state.get("truthUnlocked"):
                    result["culprit"] = culprit
                    result["culpritCaught"] = caught
                    result["truth"] = trt.get("truth")
                return result

            return {"genre": genre, "worldFlags": copy.deepcopy(flags)}


# ----------------------------------------------------------------------
# Local HTTP JSON Bridge (127.0.0.1 by default, thread-safe, zero deps)
# ----------------------------------------------------------------------
def create_http_server(
    runtime: ScenarioRuntime,
    host: str = "127.0.0.1",
    port: int = 8765,
    state_path: Path | None = None,
    learning: Any | None = None,
    knowledge_pkg: dict[str, Any] | None = None,
) -> ThreadingHTTPServer:
    class RuntimeHandler(BaseHTTPRequestHandler):
        def _send_json(self, payload: dict[str, Any], status: int = HTTPStatus.OK) -> None:
            body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.end_headers()
            self.wfile.write(body)

        def _read_json_body(self) -> dict[str, Any]:
            raw_len = self.headers.get("Content-Length", "0")
            try:
                length = int(raw_len)
            except ValueError as exc:
                raise ValueError(f"Invalid Content-Length: {raw_len!r}") from exc
            if length < 0 or length > MAX_HTTP_BODY_BYTES:
                raise ValueError(f"Request body too large or invalid ({length} bytes, max {MAX_HTTP_BODY_BYTES}).")
            raw = self.rfile.read(length) if length > 0 else b"{}"
            data = json.loads(raw.decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("Request body must be a JSON object.")
            return data

        def do_OPTIONS(self) -> None:  # noqa: N802
            self._send_json({"ok": True})

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            qs = parse_qs(parsed.query)
            try:
                if parsed.path == "/health":
                    st = runtime.export_state()
                    self._send_json(
                        {
                            "ok": True,
                            "runtimeVersion": st.get("runtimeVersion", "3.1"),
                            "scenarioId": runtime.scenario.get("id"),
                            "title": runtime.scenario.get("title"),
                            "genreModule": runtime.scenario.get("genreModule"),
                            "turnCount": st["turnCount"],
                        }
                    )
                elif parsed.path == "/view":
                    viewer = qs.get("viewer", ["player_public"])[0]
                    self._send_json(runtime.get_view(viewer))
                elif parsed.path == "/actions":
                    from standalone_runner import StandaloneRunner

                    viewer = qs.get("viewer", ["player_public"])[0]
                    self._send_json(
                        {
                            "viewer": viewer,
                            "actions": StandaloneRunner(
                                runtime, learning=learning, knowledge_pkg=knowledge_pkg
                            ).available_actions(viewer),
                        }
                    )
                elif parsed.path == "/learning/profile":
                    if learning is None or learning.player is None:
                        self._send_json({"enabled": False, "error": "PlayerProfileStore is not attached."}, HTTPStatus.BAD_REQUEST)
                    else:
                        self._send_json(learning.player.export())
                elif parsed.path == "/learning/experience":
                    if learning is None or learning.experience is None:
                        self._send_json({"enabled": False, "error": "ExperienceStore is not attached."}, HTTPStatus.BAD_REQUEST)
                    else:
                        self._send_json(
                            {
                                "qualityReport": learning.experience.analyze_quality(),
                                "experience": learning.experience.export(),
                            }
                        )
                elif parsed.path == "/endings":
                    self._send_json(runtime.evaluate_endings())
                else:
                    self._send_json({"error": f"Unknown endpoint: {parsed.path}"}, HTTPStatus.NOT_FOUND)
            except Exception as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            try:
                body = self._read_json_body()
                if parsed.path == "/context":
                    res = runtime.build_prompt_context(
                        viewer=body.get("viewer", "player_public"),
                        role_mode=body.get("roleMode", "game_npc"),
                        player_action=body.get("playerAction", ""),
                        dice_roll=body.get("diceRoll"),
                    )
                    self._send_json(res)
                elif parsed.path == "/guard":
                    res = runtime.guard_output(
                        text=body.get("text", ""),
                        viewer=body.get("viewer", "player_public"),
                    )
                    self._send_json(res)
                elif parsed.path == "/patch":
                    res = runtime.apply_patch(body)
                    if state_path is not None:
                        runtime.save_state(state_path)
                    self._send_json(res)
                elif parsed.path == "/roll":
                    res = runtime.roll_dice(body.get("formula", "2d6"), seed=body.get("seed"))
                    if state_path is not None:
                        runtime.save_state(state_path)
                    self._send_json(res)
                elif parsed.path == "/step":
                    from standalone_runner import StandaloneRunner

                    res = StandaloneRunner(runtime, learning=learning, knowledge_pkg=knowledge_pkg).step(body)
                    if state_path is not None:
                        runtime.save_state(state_path)
                    self._send_json(res)
                elif parsed.path == "/learning/profile":
                    if learning is None or learning.player is None:
                        self._send_json({"error": "PlayerProfileStore is not attached."}, HTTPStatus.BAD_REQUEST)
                    elif body.get("reset") is True:
                        self._send_json(learning.player.reset(keep_explicit=bool(body.get("keepExplicit", False))))
                    else:
                        self._send_json(learning.player.update_explicit(body))
                elif parsed.path == "/learning/mine":
                    if learning is None or learning.experience is None:
                        self._send_json({"error": "ExperienceStore is not attached."}, HTTPStatus.BAD_REQUEST)
                    else:
                        min_cnt = int(body.get("minCount", 2))
                        cands = learning.experience.mine_candidates(min_count=min_cnt)
                        self._send_json({"minedCount": len(cands), "candidates": cands})
                elif parsed.path == "/learning/propose":
                    if learning is None or learning.experience is None:
                        self._send_json({"error": "ExperienceStore is not attached."}, HTTPStatus.BAD_REQUEST)
                    else:
                        cand = learning.experience.propose_candidate(
                            rule=body.get("rule"),
                            source=str(body.get("source", "llm_hybrid_proposal")),
                            tone=body.get("tone"),
                            evidence_count=int(body.get("evidenceCount", 1)),
                        )
                        self._send_json(cand)
                elif parsed.path == "/learning/validate":
                    if learning is None or learning.experience is None:
                        self._send_json({"error": "ExperienceStore is not attached."}, HTTPStatus.BAD_REQUEST)
                    else:
                        cand = learning.experience.validate_candidate(
                            candidate_id=str(body.get("candidateId", "")),
                            scenario=runtime.scenario,
                        )
                        self._send_json(cand)
                elif parsed.path == "/learning/approve":
                    if learning is None or learning.experience is None:
                        self._send_json({"error": "ExperienceStore is not attached."}, HTTPStatus.BAD_REQUEST)
                    else:
                        approved = learning.experience.approve_candidate(
                            candidate_id=str(body.get("candidateId", "")),
                            reviewer=str(body.get("reviewer", "creator")),
                        )
                        self._send_json(approved)
                elif parsed.path == "/learning/rollback":
                    if learning is None or learning.experience is None:
                        self._send_json({"error": "ExperienceStore is not attached."}, HTTPStatus.BAD_REQUEST)
                    elif body.get("deactivateRuleId"):
                        ok = learning.experience.deactivate_rule(
                            str(body["deactivateRuleId"]),
                            reason=str(body.get("reason", "manual deactivate")),
                        )
                        self._send_json({"deactivated": ok, "ruleId": body["deactivateRuleId"]})
                    else:
                        rec = learning.experience.rollback(
                            target_version=int(body.get("targetVersion", 0)),
                            reason=str(body.get("reason", "manual rollback")),
                        )
                        self._send_json(rec)
                elif parsed.path == "/reset":
                    st = runtime.reset()
                    if state_path is not None:
                        runtime.save_state(state_path)
                    self._send_json({"reset": True, "state": st})
                else:
                    self._send_json({"error": f"Unknown endpoint: {parsed.path}"}, HTTPStatus.NOT_FOUND)
            except Exception as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

        def log_message(self, fmt: str, *args: Any) -> None:
            sys.stderr.write(f"[qwapqwap-runtime] {self.address_string()} - {fmt % args}\n")

    return ThreadingHTTPServer((host, port), RuntimeHandler)


# ----------------------------------------------------------------------
# CLI Entrypoint
# ----------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="runtime_engine.py",
        description="QwapQwap Scenario Skill v3.1 — Live Runtime Engine (CLI & HTTP Bridge)",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="Initialize a fresh SessionState JSON file from a scenario")
    p_init.add_argument("scenario", help="Path to validated scenario JSON")
    p_init.add_argument("--state", required=True, help="Path to write SessionState JSON")

    p_view = sub.add_parser("view", help="Get visibility-filtered view (player_public | character:<id> | gm_only)")
    p_view.add_argument("scenario", help="Path to scenario JSON")
    p_view.add_argument("--state", help="Optional path to SessionState JSON")
    p_view.add_argument("--viewer", default="player_public", help="Viewer permission level")

    p_ctx = sub.add_parser("context", help="Build a safe LLM prompt context payload for a live turn")
    p_ctx.add_argument("scenario", help="Path to scenario JSON")
    p_ctx.add_argument("--state", help="Optional path to SessionState JSON")
    p_ctx.add_argument("--viewer", default="player_public")
    p_ctx.add_argument("--role-mode", required=True, choices=sorted(VALID_ROLE_MODES))
    p_ctx.add_argument("--action", default="", help="Player action or dialogue input")
    p_ctx.add_argument("--dice-json", default=None, help="Optional JSON string of dice roll result")

    p_guard = sub.add_parser("guard", help="Check LLM output text for spoilers, meta terms, and secret leaks")
    p_guard.add_argument("scenario", help="Path to scenario JSON")
    p_guard.add_argument("--state", help="Optional path to SessionState JSON")
    p_guard.add_argument("--viewer", default="player_public")
    p_guard.add_argument("--text", required=True, help="Generated narration or dialogue to verify")

    p_patch = sub.add_parser("patch", help="Apply a StatePatch JSON to SessionState")
    p_patch.add_argument("scenario", help="Path to scenario JSON")
    p_patch.add_argument("--state", required=True, help="Path to SessionState JSON (created if missing)")
    p_patch.add_argument("--patch", required=True, help="StatePatch JSON string or @path/to/patch.json")

    p_roll = sub.add_parser("roll", help="Roll TRPG dice (e.g., 2d6+2, 1d100, 1d20-1)")
    p_roll.add_argument("formula", help="Dice expression NdM[+/-K]")
    p_roll.add_argument("--seed", type=int, default=None, help="Optional deterministic seed for testing")

    p_step = sub.add_parser("step", help="Execute one zero-LLM deterministic turn (returns JSON)")
    p_step.add_argument("scenario", help="Path to scenario JSON")
    p_step.add_argument("--state", help="Optional path to persist SessionState JSON")
    p_step.add_argument("--action", default='{"type":"start"}', help="Action JSON string, @file.json, or - for stdin")
    p_step.add_argument("--player-profile", help="Optional path to PlayerProfileStore JSON (opt-in learning)")
    p_step.add_argument("--experience-store", help="Optional path to ExperienceStore JSON (opt-in learning)")
    p_step.add_argument("--knowledge-package", help="Optional path to approved KnowledgePackage JSON (sim_lab release)")

    p_play = sub.add_parser("play", help="Launch interactive zero-LLM terminal playthrough")
    p_play.add_argument("scenario", help="Path to scenario JSON")
    p_play.add_argument("--state", help="Optional path to persist SessionState JSON")
    p_play.add_argument("--viewer", default="player_public", help="Viewer permission level")
    p_play.add_argument("--player-profile", help="Optional path to PlayerProfileStore JSON (opt-in learning)")
    p_play.add_argument("--experience-store", help="Optional path to ExperienceStore JSON (opt-in learning)")
    p_play.add_argument("--knowledge-package", help="Optional path to approved KnowledgePackage JSON (sim_lab release)")

    p_learn = sub.add_parser("learn", help="Inspect, mine, validate, approve, or rollback learned experience rules")
    p_learn.add_argument("learn_action", choices=["status", "mine", "validate", "approve", "rollback", "reset-profile"])
    p_learn.add_argument("--scenario", help="Optional scenario JSON for spoiler/canon validation")
    p_learn.add_argument("--player-profile", help="Path to PlayerProfileStore JSON")
    p_learn.add_argument("--experience-store", help="Path to ExperienceStore JSON")
    p_learn.add_argument("--candidate-id", help="Candidate ID for validate/approve")
    p_learn.add_argument("--min-count", type=int, default=2, help="Min frequency for mine")
    p_learn.add_argument("--version", type=int, default=0, help="Target version for rollback")

    p_end = sub.add_parser("endings", help="Evaluate endings against current SessionState")
    p_end.add_argument("scenario", help="Path to scenario JSON")
    p_end.add_argument("--state", help="Optional path to SessionState JSON")

    p_serve = sub.add_parser("serve", help="Start local HTTP JSON bridge for games/VTT/web apps")
    p_serve.add_argument("scenario", help="Path to scenario JSON")
    p_serve.add_argument("--state", help="Optional path to persist SessionState JSON")
    p_serve.add_argument("--player-profile", help="Optional path to PlayerProfileStore JSON (opt-in learning)")
    p_serve.add_argument("--experience-store", help="Optional path to ExperienceStore JSON (opt-in learning)")
    p_serve.add_argument("--knowledge-package", help="Optional path to approved KnowledgePackage JSON (sim_lab release)")
    p_serve.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    p_serve.add_argument("--port", type=int, default=8765, help="Bind port (default: 8765)")

    args = parser.parse_args(argv)

    def _build_learning(p_path: str | None, e_path: str | None):
        if not p_path and not e_path:
            return None
        from learning_engine import ExperienceStore, LearningCoordinator, PlayerProfileStore

        ps = PlayerProfileStore.from_file(p_path) if p_path else None
        es = ExperienceStore.from_file(e_path) if e_path else None
        return LearningCoordinator(player_store=ps, experience_store=es)

    def _load_kpkg(k_path: str | None) -> dict[str, Any] | None:
        if not k_path:
            return None
        return json.loads(Path(k_path).read_text(encoding="utf-8-sig"))

    if args.cmd == "roll":
        print(json.dumps(roll_dice(args.formula, seed=args.seed), ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "step":
        from standalone_runner import StandaloneRunner

        rt = ScenarioRuntime.from_file(args.scenario, args.state)
        learning = _build_learning(args.player_profile, args.experience_store)
        kpkg = _load_kpkg(args.knowledge_package)
        raw_act = args.action
        if raw_act == "-":
            act_obj = json.loads(sys.stdin.read().lstrip("\ufeff"))
        elif raw_act.startswith("@"):
            act_obj = json.loads(Path(raw_act[1:]).read_text(encoding="utf-8-sig"))
        else:
            act_obj = json.loads(raw_act)
        res = StandaloneRunner(rt, learning=learning, knowledge_pkg=kpkg).step(act_obj)
        if args.state:
            rt.save_state(args.state)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok", True) else 1

    if args.cmd == "play":
        from standalone_runner import run_interactive_cli

        st_path = Path(args.state) if args.state else None
        rt = ScenarioRuntime.from_file(args.scenario, st_path)
        learning = _build_learning(args.player_profile, args.experience_store)
        kpkg = _load_kpkg(args.knowledge_package)
        return run_interactive_cli(rt, state_path=st_path, viewer=args.viewer, learning=learning, knowledge_pkg=kpkg)

    if args.cmd == "learn":
        from learning_engine import ExperienceStore, PlayerProfileStore

        sc_obj = json.loads(Path(args.scenario).read_text(encoding="utf-8-sig")) if args.scenario else None
        if args.learn_action == "reset-profile":
            if not args.player_profile:
                raise SystemExit("--player-profile is required for reset-profile")
            ps = PlayerProfileStore.from_file(args.player_profile)
            print(json.dumps(ps.reset(), ensure_ascii=False, indent=2))
            return 0
        if not args.experience_store:
            raise SystemExit("--experience-store is required for this learn action")
        es = ExperienceStore.from_file(args.experience_store)
        if args.learn_action == "status":
            print(json.dumps({"qualityReport": es.analyze_quality(), "candidates": es.data["candidates"], "approvedRules": es.data["approvedRules"]}, ensure_ascii=False, indent=2))
        elif args.learn_action == "mine":
            print(json.dumps(es.mine_candidates(min_count=args.min_count), ensure_ascii=False, indent=2))
        elif args.learn_action == "validate":
            print(json.dumps(es.validate_candidate(args.candidate_id, scenario=sc_obj), ensure_ascii=False, indent=2))
        elif args.learn_action == "approve":
            print(json.dumps(es.approve_candidate(args.candidate_id), ensure_ascii=False, indent=2))
        elif args.learn_action == "rollback":
            print(json.dumps(es.rollback(args.version), ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "init":
        rt = ScenarioRuntime.from_file(args.scenario)
        rt.save_state(args.state)
        print(
            json.dumps(
                {"initialized": True, "statePath": args.state, "scenarioId": rt.state["scenarioId"]},
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    if args.cmd == "view":
        rt = ScenarioRuntime.from_file(args.scenario, args.state)
        print(json.dumps(rt.get_view(args.viewer), ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "context":
        rt = ScenarioRuntime.from_file(args.scenario, args.state)
        dice_obj = json.loads(args.dice_json) if args.dice_json else None
        payload = rt.build_prompt_context(
            viewer=args.viewer,
            role_mode=args.role_mode,
            player_action=args.action,
            dice_roll=dice_obj,
        )
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "guard":
        rt = ScenarioRuntime.from_file(args.scenario, args.state)
        res = rt.guard_output(args.text, viewer=args.viewer)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["ok"] else 1

    if args.cmd == "patch":
        rt = ScenarioRuntime.from_file(args.scenario, args.state)
        raw_patch = args.patch
        if raw_patch == "-":
            patch_obj = json.loads(sys.stdin.read().lstrip("\ufeff"))
        elif raw_patch.startswith("@"):
            patch_obj = json.loads(Path(raw_patch[1:]).read_text(encoding="utf-8-sig"))
        else:
            patch_obj = json.loads(raw_patch)
        res = rt.apply_patch(patch_obj)
        rt.save_state(args.state)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "endings":
        rt = ScenarioRuntime.from_file(args.scenario, args.state)
        print(json.dumps(rt.evaluate_endings(), ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "serve":
        st_path = Path(args.state) if args.state else None
        rt = ScenarioRuntime.from_file(args.scenario, st_path)
        learning = _build_learning(args.player_profile, args.experience_store)
        kpkg = _load_kpkg(args.knowledge_package)
        server = create_http_server(
            rt, host=args.host, port=args.port, state_path=st_path, learning=learning, knowledge_pkg=kpkg
        )
        sys.stderr.write(
            f"[qwapqwap-runtime] Serving '{rt.scenario.get('title')}' ({rt.scenario.get('genreModule')}) "
            f"on http://{args.host}:{args.port}\n"
        )
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            sys.stderr.write("[qwapqwap-runtime] Shutting down...\n")
        finally:
            server.server_close()
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
