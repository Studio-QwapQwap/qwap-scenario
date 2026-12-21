#!/usr/bin/env python3
"""
QwapQwap Scenario Skill — Zero-LLM Standalone Narrative Runner (v3.3)
Runs Game, TRPG, and Murder Mystery scenarios 100% deterministically WITHOUT any LLM API,
across ANY tone (horror, fantasy, comedy, mystery, slice-of-life, scifi, drama)!

Features:
  - Tone-Aware Profiles: vital names, clock labels, starting gear, and outcome prose adapt
    automatically to the scenario's `tone` (no horror/rain hardcoding!).
  - 3-Layer Zero-LLM Freeform Action Engine (`{"type": "freeform", "text": "..."}`):
      Layer 1: Author-defined `worldRules` (causal simulation laws triggered by keywords/tags)
      Layer 2: Universal 8-Verb Intent + Target NPC + Inventory Item (+1 bonus) Parser
      Layer 3: `resolutionSource` & `hybridHint` metadata for optional LLM escalation in Hybrid Mode
  - Works out-of-the-box on plain v1.0 JSONs AND shines with optional `standaloneContent`.
  - Passes every output through `runtime.guard_output()` before returning.
"""

from __future__ import annotations

import copy
import re
import sys
from pathlib import Path
from typing import Any

try:
    from runtime_engine import ScenarioRuntime, roll_dice
except ImportError:
    sys.path.insert(0, str(Path(__file__).parent))
    from runtime_engine import ScenarioRuntime, roll_dice

# ----------------------------------------------------------------------
# Tone-Aware Profiles (Genre & Tone Versatility)
# ----------------------------------------------------------------------
TONE_PROFILES: dict[str, dict[str, Any]] = {
    "horror": {
        "vitalName": "이성 (SAN)",
        "clockLabel": "위기 시계",
        "defaultItems": [
            "방수 손전등과 작은 수첩",
            "휴대용 녹음기와 예비 건전지",
            "낡은 손목시계와 접이식 다용도 칼",
            "구급 파우치와 호루라기",
            "초소형 라디오와 우비",
            "필름 카메라와 휴대용 녹음기",
        ],
        "partialCost": "서늘한 긴장감이 목덜미를 스치며 {vitalName}이 1 흔들렸습니다(남은 수치: {vital}).",
        "missTwist": "예상치 못한 소동과 기이한 기척이 번지며 {vitalName}이 2 깎였고(남은 수치: {vital}), **{clockLabel}가 1칸 전진**합니다.",
    },
    "fantasy": {
        "vitalName": "기력 (HP)",
        "clockLabel": "원정 긴장도",
        "defaultItems": [
            "마력 등불과 가죽 여행 수첩",
            "약초 주머니와 단검",
            "낡은 모험가 길드 휘장과 밧줄",
            "부싯돌과 작은 물약 병",
            "은화 몇 닢과 지역 지도",
            "수제 악기와 망토",
        ],
        "partialCost": "아슬아슬하게 넘겼지만 적지 않은 기력을 소모해 {vitalName}이 1 줄었습니다(남은 수치: {vital}).",
        "missTwist": "뜻밖의 변수로 상황이 꼬이며 {vitalName}이 2 줄었고(남은 수치: {vital}), **{clockLabel}가 1칸 상승**합니다.",
    },
    "comedy": {
        "vitalName": "체면/멘탈",
        "clockLabel": "대소동 게이지",
        "defaultItems": [
            "갓 구운 크루아상 봉투와 집게",
            "확성기 대용 양철 나팔",
            "정체불명의 할인 쿠폰 뭉치",
            "반짝이는 앞치마와 나무 주걱",
            "과장된 명함과 싸구려 선글라스",
            "수상하게 맛있는 특제 소스 병",
        ],
        "partialCost": "일단 먹히긴 했지만 살짝 민망한 해프닝이 따라붙어 {vitalName}이 1 깎였습니다(남은 수치: {vital}).",
        "missTwist": "온 동네가 쳐다볼 만큼 요란한 헛발질이 터지며 {vitalName}이 2 깎였고(남은 수치: {vital}), **{clockLabel}가 1칸 치솟습니다**!",
    },
    "mystery": {
        "vitalName": "집중력",
        "clockLabel": "마감 시계",
        "defaultItems": [
            "돋보기와 만년필 수첩",
            "정확한 회중시계",
            "손전등과 라텍스 장갑",
            "소형 카메라와 필름",
            "현장 약도와 색연필",
            "소형 녹음기",
        ],
        "partialCost": "실마리는 잡았지만 상대의 경계가 높아져 {vitalName}이 1 소모되었습니다(남은 수치: {vital}).",
        "missTwist": "추리가 빗나가며 현장이 소란스러워졌고 {vitalName}이 2 줄어들며 **{clockLabel}가 1칸 전진**합니다.",
    },
    "slice-of-life": {
        "vitalName": "컨디션",
        "clockLabel": "하루의 시간",
        "defaultItems": [
            "단골 손님 메모가 적힌 작은 수첩",
            "따뜻한 보온병과 컵받침",
            "책갈피 묶음과 연필",
            "계절 꽃 한 송이와 손수건",
            "카세트 플레이어와 낡은 테이프",
            "고양이 간식 봉지",
        ],
        "partialCost": "조금 서툴렀지만 마음은 전해졌고, 분주한 움직임 끝에 {vitalName}이 1 줄었습니다(남은 수치: {vital}).",
        "missTwist": "작은 실수로 찻잔이 달그락거려 {vitalName}이 2 줄고 **{clockLabel}가 1칸 흘러갔지만**, 오히려 웃으며 대화를 이어 갈 계기가 생깁니다.",
    },
    "scifi": {
        "vitalName": "시스템 안정도",
        "clockLabel": "경보 게이지",
        "defaultItems": [
            "휴대용 스캐너와 데이터패드",
            "만능 인터페이스 케이블",
            "예비 배터리 셀",
            "광학 위장 패치",
            "응급 나노킷",
            "암호 해독 동글",
        ],
        "partialCost": "목표는 달성했으나 미세한 역추적 신호가 남아 {vitalName}이 1 떨어졌습니다(남은 수치: {vital}).",
        "missTwist": "보안 센서가 울리며 {vitalName}이 2 하락했고(남은 수치: {vital}), **{clockLabel}가 1칸 상승**합니다.",
    },
    "drama": {
        "vitalName": "평정심",
        "clockLabel": "갈등 시계",
        "defaultItems": [
            "오래된 편지 봉투",
            "손수건과 낡은 사진",
            "메모장과 볼펜",
            "작은 열쇠고리",
            "시계",
            "녹음기",
        ],
        "partialCost": "진심은 닿았지만 감정의 여파로 {vitalName}이 1 흔들렸습니다(남은 수치: {vital}).",
        "missTwist": "말이 엇나가며 공기가 무거워졌고 {vitalName}이 2 줄어들며 **{clockLabel}가 1칸 전진**합니다.",
    },
}

# 8 Universal Freeform Intents (for Zero-LLM unexpected player actions)
INTENT_RULES: list[tuple[str, tuple[str, ...], list[str], str]] = [
    (
        "social_deceive",
        ("거짓말", "연기", "사칭", "신내림", "속이", "허세", "척하", "변장", "뻥", "꾸며", "bluff", "lie", "pretend"),
        ["화술", "talk", "매력", "설득", "배짱"],
        "기발한 연기와 임기응변",
    ),
    (
        "social_persuade",
        ("설득", "부탁", "거래", "협상", "제안", "선물", "건네", "나눠", "대접", "달래", "칭찬", "동업", "사과", "말을 걸", "대화", "차분히", "비무장", "persuade", "offer", "trade"),
        ["화술", "talk", "설득", "교섭", "매력"],
        "진심 어린 제안과 교섭",
    ),
    (
        "social_intimidate",
        ("협박", "윽박", "소리치", "위협", "추궁", "따지", "호통", "압박", "intimidate", "threaten"),
        ["배짱", "화술", "talk", "act", "힘"],
        "거침없는 압박과 기세",
    ),
    (
        "stealth_sneak",
        ("몰래", "숨", "잠입", "살금", "뒤로", "훔쳐", "슬쩍", "눈치", "피해", "sneak", "hide", "steal"),
        ["손재주", "관찰", "act", "민첩", "investigate"],
        "은밀한 기동과 타이밍 포착",
    ),
    (
        "investigate",
        ("조사", "관찰", "살피", "사진", "녹음", "냄새", "확인", "엿듣", "비춰", "들춰", "읽", "검사", "inspect", "look", "search"),
        ["관찰", "investigate", "조사", "지식", "탐색"],
        "세밀한 관찰과 단서 추적",
    ),
    (
        "craft_use",
        ("개조", "고치", "만들", "연결", "틀어", "켜", "사용", "조합", "요리", "구워", "굽", "섞", "연주", "부르", "노래", "craft", "cook", "use", "play"),
        ["손재주", "act", "제작", "요리", "관찰"],
        "도구와 주변 환경을 활용한 즉흥 응용",
    ),
    (
        "physical_force",
        ("부수", "밀어", "들이받", "때리", "뛰어", "던지", "열어젖", "막아", "잡아", "달려", "점프", "smash", "push", "run", "attack"),
        ["배짱", "act", "힘", "손재주", "돌파"],
        "과감한 정면 돌파",
    ),
]


_NEGATED_CLAUSE_RE = re.compile(
    r"[가-힣A-Za-z0-9]{1,12}(?:하지\s*않고|지\s*않고|하지\s*말고|지\s*말고|않고|말고)"
)
_FEIGNED_CLAUSE_RE = re.compile(
    r"([가-힣A-Za-z0-9]{1,12})(?:하는\s*척|는\s*척|인\s*척|은\s*척|\s+척)(?:하며|하고|하면서|해|한다)?"
)
_KOREAN_FEIGNED_TAIL_RE = re.compile(r"[가-힣]{1,8}\s*척(?:하며|하고|하면서|해|한다)?")


def _preprocess_korean_intent_text(text: str) -> tuple[str, bool]:
    """Strip negated clauses ('위협하지 않고', '거짓말하지 않고', '열지 않고', '들이받지 말고')
    and feigned surface verbs ('설득하는 척하며', '모른 척', '못 본 척') so opposite-intent minimal pairs resolve accurately.
    Returns (cleaned_positive_text, has_feigned_action).
    """
    has_feigned = bool(_FEIGNED_CLAUSE_RE.search(text) or _KOREAN_FEIGNED_TAIL_RE.search(text))
    cleaned = _NEGATED_CLAUSE_RE.sub(" ", text)
    cleaned = _FEIGNED_CLAUSE_RE.sub(" ", cleaned)
    cleaned = _KOREAN_FEIGNED_TAIL_RE.sub(" ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return (cleaned if cleaned else text, has_feigned)


def _pick_stat_by_prefs(prefs: list[str], available_stats: dict[str, int], fallback_idx: int = 0) -> tuple[str, int]:
    if not available_stats:
        return ("판정", 0)
    for key in prefs:
        if key in available_stats:
            return (key, int(available_stats[key]))
    keys = list(available_stats.keys())
    pick = keys[fallback_idx % len(keys)]
    return (pick, int(available_stats[pick]))


def _stat_key_for_choice(choice_text: str, choice_idx: int, available_stats: dict[str, int]) -> tuple[str, int]:
    """Infer the most fitting stat key and modifier for a choice deterministically."""
    low = choice_text.casefold()
    for _, keywords, prefs, _ in INTENT_RULES:
        if any(k in low for k in keywords):
            return _pick_stat_by_prefs(prefs, available_stats, choice_idx)
    return _pick_stat_by_prefs([], available_stats, choice_idx)


class StandaloneRunner:
    """Zero-LLM deterministic game/TRPG/MM turn engine layered directly over ScenarioRuntime."""

    def __init__(
        self,
        runtime: ScenarioRuntime,
        learning: Any | None = None,
        knowledge_pkg: dict[str, Any] | None = None,
    ) -> None:
        self.rt = runtime
        self.learning = learning
        self.knowledge_pkg = copy.deepcopy(knowledge_pkg) if isinstance(knowledge_pkg, dict) else None
        self._seen_turn_hashes: set[str] = set()
        if self.knowledge_pkg is not None:
            pkg_ver = self.knowledge_pkg.get("version")
            if isinstance(pkg_ver, int):
                self.rt.pin_rule_version(pkg_ver)

    @property
    def genre(self) -> str:
        return str(self.rt.scenario.get("genreModule", "game"))

    @property
    def tone(self) -> str:
        raw = self.rt.scenario.get("tone")
        if isinstance(raw, str) and raw in TONE_PROFILES:
            return raw
        # Smart default tone inference from genre if omitted in legacy v1.0 files
        if self.genre == "murder-mystery":
            return "mystery"
        if self.genre == "trpg":
            return "horror" if "이성" in str((self.rt.scenario.get("talemoaRuntime") or {}).get("vitalName", "")) else "fantasy"
        return "drama"

    @property
    def profile(self) -> dict[str, Any]:
        return TONE_PROFILES.get(self.tone, TONE_PROFILES["drama"])

    @property
    def clock_label(self) -> str:
        rcfg = self.rt.scenario.get("runtimeConfig")
        if isinstance(rcfg, dict) and isinstance(rcfg.get("clockLabel"), str) and rcfg["clockLabel"].strip():
            return rcfg["clockLabel"].strip()
        return self.profile["clockLabel"]

    @property
    def standalone_cfg(self) -> dict[str, Any]:
        sc = self.rt.scenario.get("standaloneContent")
        return sc if isinstance(sc, dict) else {}

    @property
    def world_rules(self) -> list[dict[str, Any]]:
        wr = self.rt.scenario.get("worldRules")
        return [r for r in wr if isinstance(r, dict)] if isinstance(wr, list) else []

    @property
    def density(self) -> str:
        if self.learning is not None:
            pref = self.learning.preferred_density()
            if pref in ("compact", "standard", "novel"):
                return str(pref)
        rcfg = self.rt.scenario.get("runtimeConfig")
        if isinstance(rcfg, dict) and rcfg.get("narrationDensity") in ("compact", "standard", "novel"):
            return str(rcfg["narrationDensity"])
        return "standard"

    def _safe_guard(self, text: str, viewer: str) -> dict[str, Any]:
        return self.rt.guard_output(text, viewer=viewer)

    def _match_target_npc(self, text: str) -> tuple[str | None, dict[str, Any] | None]:
        low = text.casefold()
        for cid, mem in self.rt.state["characterMemories"].items():
            full_name = str(mem.get("name", ""))
            short_name = full_name.split("(")[0].strip()
            candidates = [short_name, full_name, cid]
            # Also match 2+ char Korean tokens inside short_name (e.g., "서연", "박 영감", "하민", "드래곤")
            for part in short_name.split():
                if len(part) >= 2:
                    candidates.append(part)
            if any(c and c.casefold() in low for c in candidates):
                return (cid, mem)
        return (None, None)

    def _match_inventory_item(self, text: str, inventory: list[str]) -> str | None:
        low = text.casefold()
        for item in inventory:
            if not isinstance(item, str):
                continue
            for token in item.replace("과", " ").replace("와", " ").split():
                clean = token.strip(",.()[]")
                if len(clean) >= 2 and clean.casefold() in low:
                    return item
        return None

    def _match_world_rule(self, text: str) -> dict[str, Any] | None:
        cleaned, _ = _preprocess_korean_intent_text(text)
        low = cleaned.casefold()
        for rule in self.world_rules:
            kws = rule.get("keywords", [])
            if isinstance(kws, list) and any(isinstance(k, str) and k.strip() and k.strip().casefold() in low for k in kws):
                return rule
        return None

    def _match_package_rule(self, text: str) -> dict[str, Any] | None:
        """Search approved KnowledgePackage worldRules (tone-specific first, then 'any'; strictly below scenario rules)."""
        if not isinstance(self.knowledge_pkg, dict):
            return None
        pinned = self.rt.state.get("pinnedRuleVersion")
        rules = self.knowledge_pkg.get("worldRules", [])
        if not isinstance(rules, list):
            return None
        cleaned, _ = _preprocess_korean_intent_text(text)
        low = cleaned.casefold()
        ordered = sorted(
            (r for r in rules if isinstance(r, dict) and r.get("active", True)),
            key=lambda r: (
                1 if isinstance(r.get("applicableTones"), list) and self.tone in r.get("applicableTones", []) else 0,
                int(r.get("priority", 0)),
            ),
            reverse=True,
        )
        for rule in ordered:
            rver = rule.get("introducedInVersion", 0)
            if isinstance(pinned, int) and isinstance(rver, int) and rver > pinned:
                continue
            tones = rule.get("applicableTones")
            if isinstance(tones, list) and tones and self.tone not in tones and "any" not in tones:
                continue
            kws = rule.get("keywords", [])
            if isinstance(kws, list) and any(isinstance(k, str) and k.strip() and k.strip().casefold() in low for k in kws):
                return copy.deepcopy(rule)
        return None

    def _classify_intents(self, text: str) -> list[tuple[str, list[str], str]]:
        """Detect primary (and optional secondary compound) intents with Korean negation & feigned-action handling."""
        cleaned, has_feigned = _preprocess_korean_intent_text(text)
        low = cleaned.casefold()
        found: list[tuple[str, list[str], str]] = []
        seen_ids: set[str] = set()

        # Check positive clause intents first
        for intent_id, keywords, prefs, label in INTENT_RULES:
            if any(k in low for k in keywords) and intent_id not in seen_ids:
                found.append((intent_id, prefs, label))
                seen_ids.add(intent_id)
        if isinstance(self.knowledge_pkg, dict):
            pinned = self.rt.state.get("pinnedRuleVersion")
            for ir in self.knowledge_pkg.get("intentRules", []):
                if not isinstance(ir, dict) or not ir.get("active", True):
                    continue
                rver = ir.get("introducedInVersion", 0)
                if isinstance(pinned, int) and isinstance(rver, int) and rver > pinned:
                    continue
                kws = ir.get("keywords", [])
                iid = str(ir.get("intentId", "creative_improv"))
                if isinstance(kws, list) and any(isinstance(k, str) and k.strip() and k.strip().casefold() in low for k in kws):
                    if iid not in seen_ids:
                        found.append(
                            (
                                iid,
                                list(ir.get("preferredStats", ["화술", "손재주", "관찰", "배짱"])),
                                str(ir.get("label", "확장 의도 대응")),
                            )
                        )
                        seen_ids.add(iid)

        # If a feigned clause ('~하는 척') was present and main clause didn't already classify stealth/deceive, add social_deceive!
        if has_feigned and "stealth_sneak" not in seen_ids and "social_deceive" not in seen_ids:
            found.insert(0, ("social_deceive", ["화술", "talk", "매력", "설득", "배짱"], "겉과 속이 다른 기만·연기"))
            seen_ids.add("social_deceive")
        elif has_feigned and "stealth_sneak" in seen_ids:
            # Ensure stealth_sneak leads when feigning persuasion to steal!
            found.sort(key=lambda item: 0 if item[0] == "stealth_sneak" else 1)

        if not found:
            found.append(("creative_improv", ["화술", "손재주", "관찰", "배짱", "talk", "act", "investigate"], "예상 밖의 기발한 즉흥 행동"))
        return found

    def _classify_intent(self, text: str) -> tuple[str, list[str], str]:
        return self._classify_intents(text)[0]

    def _match_npc_pattern(self, intent_id: str, stage: str, tier: str) -> str | None:
        """Look up a generalized NPC reaction pattern from KnowledgePackage matching (intent, stage, tier)."""
        if not isinstance(self.knowledge_pkg, dict):
            return None
        pinned = self.rt.state.get("pinnedRuleVersion")
        for pat in self.knowledge_pkg.get("npcPatterns", []):
            if not isinstance(pat, dict) or not pat.get("active", True):
                continue
            rver = pat.get("introducedInVersion", 0)
            if isinstance(pinned, int) and isinstance(rver, int) and rver > pinned:
                continue
            if pat.get("intent") not in (intent_id, "any"):
                continue
            if pat.get("stage") not in (stage, "any"):
                continue
            if pat.get("tier") not in (tier, "any"):
                continue
            tones = pat.get("applicableTones")
            if isinstance(tones, list) and tones and self.tone not in tones and "any" not in tones:
                continue
            if isinstance(pat.get("reaction"), str) and pat["reaction"].strip():
                return pat["reaction"].strip()
        return None

    # ------------------------------------------------------------------
    # Available Actions Discovery (for UI menus / buttons / CLI)
    # ------------------------------------------------------------------
    def available_actions(self, viewer: str = "player_public") -> list[dict[str, Any]]:
        if self.rt.state.get("worldFlags", {}).get("_standalone_finished"):
            return [{"id": "reset", "label": "처음부터 다시 플레이하기", "action": {"type": "reset"}}]

        if self.genre == "trpg":
            pid = viewer.split(":", 1)[1] if viewer.startswith("character:") else "p1"
            return self._trpg_actions(player_id=pid)
        if self.genre == "murder-mystery":
            return self._mm_actions(viewer)
        return self._game_actions()

    def _resolve_player_id(self, act: dict[str, Any], viewer: str) -> str:
        pid = act.get("playerId")
        if isinstance(pid, str) and pid.strip():
            return pid.strip()
        if viewer.startswith("character:"):
            return viewer.split(":", 1)[1]
        return "p1"

    def _trpg_actions(self, player_id: str = "p1") -> list[dict[str, Any]]:
        st = self.rt.state
        trt = self.rt.scenario.get("talemoaRuntime", {})
        scenes = trt.get("scenes", []) if isinstance(trt, dict) else []

        if player_id not in st.get("players", {}):
            return [
                {
                    "id": "chargen",
                    "label": "GM 비공개 결과표로 캐릭터 생성 (주사위 굴리기)",
                    "action": {"type": "chargen", "playerId": player_id},
                }
            ]

        if st.get("pendingRoll"):
            pr = st["pendingRoll"]
            return [
                {
                    "id": "resolve_roll",
                    "label": f"주사위 굴리기 ({pr.get('formula', '2d6')})",
                    "action": {"type": "resolve_roll"},
                }
            ]

        idx = st.get("currentScene", 0)
        if idx >= len(scenes) or st["doomClock"] >= st["doomClockMax"]:
            return [{"id": "ending", "label": "열린 수미상관 결말 확인하기", "action": {"type": "ending"}}]

        sc = scenes[idx]
        actions: list[dict[str, Any]] = []
        for cidx, choice in enumerate(sc.get("choices", [])):
            actions.append(
                {
                    "id": f"choose:{cidx}",
                    "label": str(choice),
                    "action": {"type": "choose", "choiceIndex": cidx, "autoRoll": True},
                }
            )
        for cid, mem in st["characterMemories"].items():
            actions.append(
                {
                    "id": f"talk:{cid}",
                    "label": f"[인물 대화] {mem.get('name', cid)}에게 말을 건다",
                    "action": {"type": "talk_npc", "characterId": cid},
                }
            )
        if idx + 1 < len(scenes):
            actions.append(
                {
                    "id": "next_scene",
                    "label": "다음 장소(장면)로 이동한다",
                    "action": {"type": "advance_scene"},
                }
            )
        else:
            actions.append(
                {
                    "id": "ending",
                    "label": "현재까지의 선택으로 결말을 맞이한다",
                    "action": {"type": "ending"},
                }
            )
        return actions

    def _mm_actions(self, viewer: str) -> list[dict[str, Any]]:
        st = self.rt.state
        trt = self.rt.scenario.get("talemoaRuntime", {})
        clues = trt.get("clues", []) if isinstance(trt, dict) else []
        suspects = trt.get("suspects", []) if isinstance(trt, dict) else []
        phase = st.get("phase") or "prep"
        owner = viewer.split(":", 1)[1] if viewer.startswith("character:") else "detective"
        owned = set(st.get("playerClues", {}).get(owner, []))
        public_set = set(st.get("publicClues", []))
        actions: list[dict[str, Any]] = []

        if phase == "prep":
            actions.append({"id": "start_inv1", "label": "사건 숙지 완료 → 1차 조사 시작", "action": {"type": "next_phase"}})
            return actions

        if phase in ("investigate_1", "investigate_2"):
            for i, cl in enumerate(clues):
                if cl not in owned and cl not in public_set:
                    preview = cl.split("(")[0].strip()[:28]
                    actions.append(
                        {
                            "id": f"investigate:{i}",
                            "label": f"[조사] 단서 #{i + 1} 살펴보기 ({preview}…)",
                            "action": {"type": "investigate", "clueIndex": i, "viewer": viewer},
                        }
                    )
            for cl in sorted(owned - public_set):
                actions.append(
                    {
                        "id": f"share:{cl[:12]}",
                        "label": f"[공개] 획득한 단서 전체 공유: {cl[:24]}…",
                        "action": {"type": "share_clue", "clue": cl, "viewer": viewer},
                    }
                )
            actions.append({"id": "next_phase", "label": "다음 페이즈로 넘어가기", "action": {"type": "next_phase"}})
            return actions

        if phase == "secret_talk":
            for cid, mem in st["characterMemories"].items():
                if cid == owner:
                    continue
                actions.append(
                    {
                        "id": f"secret_talk:{cid}",
                        "label": f"[1:1 밀담] {mem.get('name', cid)}와(과) 따로 이야기한다",
                        "action": {"type": "secret_talk", "targetId": cid, "viewer": viewer},
                    }
                )
            actions.append({"id": "next_phase", "label": "밀담 종료 → 2차 조사로 이동", "action": {"type": "next_phase"}})
            return actions

        if phase == "discuss":
            for sp in suspects:
                sname = sp.get("name", "")
                actions.append(
                    {
                        "id": f"confront:{sname}",
                        "label": f"[추궁] {sname}의 알리바이를 추궁한다",
                        "action": {"type": "confront", "suspectName": sname, "viewer": viewer},
                    }
                )
            actions.append({"id": "to_vote", "label": "토론 종료 → 최종 비밀 투표 진행", "action": {"type": "next_phase"}})
            return actions

        if phase == "vote_and_ending":
            if not st.get("truthUnlocked"):
                for sp in suspects:
                    sname = sp.get("name", "")
                    actions.append(
                        {
                            "id": f"vote:{sname}",
                            "label": f"[최종 지목] 진범으로 '{sname}' 투표하기",
                            "action": {"type": "vote", "suspectName": sname, "viewer": viewer},
                        }
                    )
            else:
                actions.append({"id": "reset", "label": "처음부터 다시 추리하기", "action": {"type": "reset"}})
        return actions

    def _game_actions(self) -> list[dict[str, Any]]:
        st = self.rt.state
        grt = self.rt.scenario.get("gameRuntime", {})
        chapters = grt.get("chapters", []) if isinstance(grt, dict) else []
        cur_id = st.get("currentChapter")
        cur_idx = next((i for i, c in enumerate(chapters) if isinstance(c, dict) and c.get("id") == cur_id), 0)
        cur_ch = chapters[cur_idx] if 0 <= cur_idx < len(chapters) else None
        flags = st.get("worldFlags", {})
        actions: list[dict[str, Any]] = []

        if cur_ch:
            ch_done_flag = f"cleared_{cur_ch.get('id')}"
            if not flags.get(ch_done_flag):
                actions.append(
                    {
                        "id": f"explore:{cur_ch.get('id')}",
                        "label": f"[플레이 목표] {cur_ch.get('playGoal', '현재 챕터 탐험')}",
                        "action": {"type": "explore"},
                    }
                )
            for cid, mem in st["characterMemories"].items():
                if "protag" in cid:
                    continue
                actions.append(
                    {
                        "id": f"talk:{cid}",
                        "label": f"[NPC 대화] {mem.get('name', cid)}에게 말을 건다",
                        "action": {"type": "talk_npc", "characterId": cid},
                    }
                )
            if cur_idx + 1 < len(chapters):
                actions.append(
                    {
                        "id": "next_chapter",
                        "label": f"다음 챕터로 이동 ({chapters[cur_idx + 1].get('title', '다음 장')})",
                        "action": {"type": "next_chapter"},
                    }
                )
            else:
                actions.append(
                    {
                        "id": "ending",
                        "label": "여정의 결말(멀티 엔딩) 확인하기",
                        "action": {"type": "ending"},
                    }
                )
        return actions

    # ------------------------------------------------------------------
    # Main Zero-LLM Turn Step Dispatcher
    # ------------------------------------------------------------------
    def step(self, action: dict[str, Any] | None = None) -> dict[str, Any]:
        """Execute a complete zero-LLM deterministic turn and return ready-to-render output."""
        act = action if isinstance(action, dict) else {"type": "start"}
        act_type = str(act.get("type", "start"))
        viewer = str(act.get("viewer", "player_public"))

        if act_type == "reset":
            self.rt.reset()
            return self.step({"type": "start", "viewer": viewer})

        if act_type == "freeform":
            result = self._step_freeform(act, viewer)
        elif self.genre == "trpg":
            result = self._step_trpg(act, viewer)
        elif self.genre == "murder-mystery":
            result = self._step_mm(act, viewer)
        else:
            result = self._step_game(act, viewer)

        narration = result.get("narration", "")
        is_rep = False
        if narration:
            import hashlib

            nhash = hashlib.sha256(narration.strip().encode("utf-8")).hexdigest()[:16]
            if nhash in self._seen_turn_hashes:
                is_rep = True
            elif self.learning is not None and self.learning.is_repetitive(narration):
                is_rep = True
            self._seen_turn_hashes.add(nhash)

        if is_rep and narration:
            tpls = self.knowledge_pkg.get("templates") if isinstance(self.knowledge_pkg, dict) else None
            tpl_variants = None
            if isinstance(tpls, dict):
                tpl_variants = tpls.get(f"antiRepetition_{self.tone}") or tpls.get("antiRepetition")
            # Rotate across both session turns AND cumulative player turns so multi-session games stay fresh!
            global_turn = self.rt.state["turnCount"]
            if self.learning is not None and getattr(self.learning, "player", None) is not None:
                global_turn += int(self.learning.player.data.get("inferred", {}).get("totalTurns", 0))
            if isinstance(tpl_variants, list) and tpl_variants:
                t_idx = global_turn % len(tpl_variants)
                tag = f"{tpl_variants[t_idx]} (기록 #{global_turn})"
            else:
                tag = f"조금 다른 각도에서 상황을 다시 곱씹어 봅니다. (기록 #{global_turn})"
            narration = f"{narration}\n*({tag})*"
            result["narration"] = narration
            result["antiRepetitionApplied"] = True

        guard = self._safe_guard(narration, viewer=viewer)
        result["guard"] = guard
        result["mode"] = "standalone_deterministic"
        result["tone"] = self.tone
        result["turnCount"] = self.rt.state["turnCount"]
        actions = self.available_actions(viewer=viewer)
        result["availableActions"] = actions

        if self.learning is not None:
            self.learning.observe_turn(scenario=self.rt.scenario, action=act, result=result)
            weights = self.learning.action_weights(actions)
            if weights:
                result["actionWeights"] = weights
        return result

    # ------------------------------------------------------------------
    # 3-Layer Zero-LLM Freeform Action Handler (All 3 Genres!)
    # ------------------------------------------------------------------
    def _step_freeform(self, act: dict[str, Any], viewer: str) -> dict[str, Any]:
        raw_text = str(act.get("text", "")).strip()
        if not raw_text:
            # Check KnowledgePackage exceptionHandler for empty/incomplete beginner declarations
            if isinstance(self.knowledge_pkg, dict):
                for eh in self.knowledge_pkg.get("exceptionHandlers", []):
                    if isinstance(eh, dict) and eh.get("trigger") == "empty_freeform":
                        variants = eh.get("responses")
                        if isinstance(variants, list) and variants:
                            msg = str(variants[self.rt.state["turnCount"] % len(variants)])
                        else:
                            msg = str(eh.get("response", "어떤 행동을 하실지 한 문장으로 알려 주세요."))
                        return {
                            "ok": True,
                            "sceneTitle": "행동 보완 안내",
                            "narration": msg,
                            "resolutionSource": "exception_handler",
                            "isFinished": False,
                        }
            return {"ok": False, "narration": "자유 행동 내용을 입력해 주세요.", "isFinished": False}

        st = self.rt.state
        pid = self._resolve_player_id(act, viewer)
        player = st.get("players", {}).get(pid) or st.get("players", {}).get("p1", {})
        p_stats = player.get("stats", {"관찰": 1, "화술": 1, "손재주": 1})
        inventory = list(player.get("inventory", []))
        vital_name = player.get("vitalName") or self.profile["vitalName"]
        vital = int(player.get("vital", 10))

        # Guard against rule_breaker meta-term / spoiler injection in raw player input so narration never echoes leaks
        input_guard = self._safe_guard(raw_text, viewer=viewer)
        safe_display_text = raw_text if input_guard["ok"] else "세계의 규칙을 시험하는 돌발 행동"

        # Strict Precedence: 1) Scenario worldRules -> 2) Learning ExperienceStore -> 3) KnowledgePackage -> 4) Intent Parser
        matched_rule = self._match_world_rule(raw_text)
        learned_rule = None
        pkg_rule = None
        if matched_rule is None and self.learning is not None:
            learned_rule = self.learning.search_learned_rule(raw_text, tone=self.tone)
        if matched_rule is None and learned_rule is None:
            pkg_rule = self._match_package_rule(raw_text)
        active_rule = matched_rule or learned_rule or pkg_rule
        target_cid, target_mem = self._match_target_npc(raw_text)
        used_item = self._match_inventory_item(raw_text, inventory)
        detected_intents = self._classify_intents(raw_text)
        intent_id, intent_prefs, intent_label = detected_intents[0]
        secondary_intent = detected_intents[1][0] if len(detected_intents) > 1 else None
        secondary_label = detected_intents[1][2] if len(detected_intents) > 1 else None

        # Determine stat + item bonus (learning NEVER modifies dice odds or thresholds!)
        if active_rule and isinstance(active_rule.get("stat"), str):
            stat_name, stat_mod = _pick_stat_by_prefs([active_rule["stat"]] + intent_prefs, p_stats)
        else:
            stat_name, stat_mod = _pick_stat_by_prefs(intent_prefs, p_stats)
        item_bonus = 1 if used_item else 0
        total_mod = stat_mod + item_bonus
        formula = f"2d6{total_mod:+d}" if total_mod else "2d6"

        dice_res = act.get("diceRoll")
        if not isinstance(dice_res, dict) or "total" not in dice_res:
            dice_res = self.rt.roll_dice(formula, seed=act.get("seed"))
        total = int(dice_res["total"])
        tier = "strong_hit" if total >= 10 else ("partial_hit" if total >= 7 else "miss")

        flags_update: dict[str, Any] = {f"freeform_{intent_id}": True}
        dc_delta = 0
        dc_reason = ""
        ev_id = f"ev-live-free-{st['turnCount'] + 1}"
        npc_updates: list[dict[str, Any]] = []
        rel_updates: list[dict[str, Any]] = []
        clue_transfers: list[dict[str, Any]] = []
        if matched_rule:
            resolution_source = "world_rule"
        elif learned_rule:
            resolution_source = "learned_rule"
        elif pkg_rule:
            resolution_source = "knowledge_package"
        else:
            resolution_source = "intent_parser"

        if active_rule:
            # Layer 1 (Scenario World Rule) or Layer 1.5 (Approved Learned / KnowledgePackage Rule)
            # Support tone-specific narrative variants so the exact same action produces distinct world-faithful outcomes!
            rule_id = str(active_rule.get("id", "rule"))
            flags_update[f"triggered_{rule_id}"] = True
            if isinstance(active_rule.get("worldFlags"), dict):
                flags_update.update(active_rule["worldFlags"])
            tone_vars = active_rule.get("toneVariants") if isinstance(active_rule.get("toneVariants"), dict) else {}
            t_override = tone_vars.get(self.tone) if isinstance(tone_vars.get(self.tone), dict) else {}
            if tier == "strong_hit":
                body = str(t_override.get("strongHit") or active_rule.get("strongHit") or "세계의 법칙이 당신의 기발한 행동에 완벽히 호응합니다!")
                if isinstance(active_rule.get("revealClue"), str) and active_rule["revealClue"].strip():
                    clue_transfers.append({"clue": active_rule["revealClue"].strip(), "owner": "p1", "public": True})
            elif tier == "partial_hit":
                vital = max(0, vital - 1)
                cost_line = self.profile["partialCost"].format(vitalName=vital_name, vital=vital)
                body = str(t_override.get("partialHit") or active_rule.get("partialHit") or f"행동이 세계의 반응을 끌어냈습니다! {cost_line}")
            else:
                vital = max(0, vital - 2)
                dc_delta = int(active_rule.get("clockDeltaOnMiss", 1))
                dc_reason = f"자유 행동({rule_id}) 대실패({total})"
                miss_line = self.profile["missTwist"].format(vitalName=vital_name, vital=vital, clockLabel=self.clock_label)
                body = str(t_override.get("miss") or active_rule.get("miss") or f"의도와 달리 상황이 예상 밖으로 튀었습니다! {miss_line}")
        else:
            # Layer 2: Universal Intent + NPC + Item Emergent Resolution ("Yes, and...")
            target_str = f"**{target_mem.get('name')}**을(를) 상대로 한 " if target_mem else ""
            item_note = f"(소지품 「{used_item}」 활용 보너스 +1!)" if used_item else ""
            if tier == "strong_hit":
                body = (
                    f"**[대성공 · {total}]** {target_str}{intent_label}이(가) 절묘하게 먹혀들었습니다! {item_note}\n"
                    + (
                        f"**{target_mem.get('name')}**이(가) 예상치 못한 반응에 무장 해제되며 당신 쪽으로 마음이 크게 기웁니다."
                        if target_mem
                        else "주변 상황이 당신이 의도한 방향으로 유쾌하고 유리하게 열리며 새로운 실마리가 드러납니다."
                    )
                )
            elif tier == "partial_hit":
                vital = max(0, vital - 1)
                cost_line = self.profile["partialCost"].format(vitalName=vital_name, vital=vital)
                body = (
                    f"**[부분 성공 · {total}]** {target_str}{intent_label}이(가) 절반의 성과를 거두었습니다. {item_note}\n"
                    f"{cost_line}"
                )
            else:
                vital = max(0, vital - 2)
                if self.genre == "trpg":
                    dc_delta = 1
                    dc_reason = f"자유 행동({intent_label}) 대실패({total})"
                miss_line = self.profile["missTwist"].format(vitalName=vital_name, vital=vital, clockLabel=self.clock_label)
                body = (
                    f"**[실패 전진 · {total}]** {target_str}{intent_label}이(가) 엉뚱한 방향으로 굴러갔습니다! {item_note}\n"
                    f"{miss_line}\n"
                    f"하지만 막다른 길은 아닙니다 — 이 돌발 상황 자체가 다음 선택의 새로운 발판이 됩니다."
                )

        # Detect Multi-Turn Intent Shift / Pivot (Setup -> Pivot on same NPC or consecutive turns!)
        pivot_type: str | None = None
        pivot_line = ""
        recent_hist = st.get("recentIntentHistory", [])
        prev_same_npc = next(
            (h for h in reversed(recent_hist) if target_cid and h.get("targetNpc") == target_cid),
            recent_hist[-1] if recent_hist else None,
        )
        if isinstance(prev_same_npc, dict):
            prev_intent = prev_same_npc.get("intent")
            same_target = (not target_cid) or (prev_same_npc.get("targetNpc") == target_cid)
            if same_target and prev_intent in ("social_persuade", "talk_npc") and intent_id in ("stealth_sneak", "social_deceive", "social_intimidate", "physical_force"):
                pivot_type = "betrayal_after_trust"
                pivot_line = "\n⚡ *[의도 전환 감지: 신뢰 구축 직후의 기습/배신]* 직전까지 쌓아 올린 안도감을 역이용하는 급선회입니다!"
                flags_update["pivot_betrayal_after_trust"] = True
            elif same_target and prev_intent in ("social_intimidate", "physical_force") and intent_id == "social_persuade":
                pivot_type = "deescalation_after_hostility"
                pivot_line = "\n⚡ *[의도 전환 감지: 압박 직후의 유화/회유]* 방금 전의 날 선 태도를 거두고 화해의 손길을 내밉니다."
                flags_update["pivot_deescalation"] = True
            elif prev_intent == "investigate" and intent_id in ("craft_use", "physical_force", "social_persuade"):
                pivot_type = "execution_after_recon"

        # Apply generalized NPC reaction pattern from KnowledgePackage when targeting an NPC
        npc_pattern_line = ""
        if target_cid and target_mem:
            # Causal invariant: check if targeted NPC has departed / is incapacitated
            npc_st = st.get("npcStates", {}).get(target_cid, {})
            if npc_st.get("status") in ("departed", "absent", "incapacitated", "dead", "arrested"):
                status_note = npc_st.get("statusNote") or "이미 자리를 비운 상태"
                return {
                    "ok": True,
                    "sceneTitle": "부재 중인 인물",
                    "narration": f"**{target_mem.get('name')}**을(를) 향해 행동하려 했지만, 이미 자리에 없습니다. ({status_note})",
                    "npcUnavailable": True,
                    "resolutionSource": "causal_invariant",
                    "isFinished": False,
                }
            rels = target_mem.get("relationships", [])
            cur_stage = rels[0].get("stage", "안면") if rels else "안면"
            pat_tpl = self._match_npc_pattern(intent_id, cur_stage, tier)
            if pat_tpl:
                npc_pattern_line = "\n" + pat_tpl.format(npc=target_mem.get("name", "상대"))
            npc_updates.append({"characterId": target_cid, "addKnownFacts": [ev_id]})
            if pivot_type == "betrayal_after_trust":
                new_stage = "적대" if tier == "miss" else "경계"
                tone_note_new = f"신뢰를 쌓은 직후 배신적 행동('{safe_display_text[:20]}')을 겪어 깊이 경계함"
            elif pivot_type == "deescalation_after_hostility":
                new_stage = "안면" if tier != "miss" else "경계"
                tone_note_new = f"직전 압박 이후 태도를 누그러뜨린 진심을 살피며 조심스레 응대함"
            else:
                new_stage = "신뢰" if tier == "strong_hit" else ("경계" if tier == "miss" and intent_id in ("social_intimidate", "social_deceive") else "안면")
                tone_note_new = f"방금 일어난 돌발 행동('{safe_display_text[:24]}')을 생생히 기억하며 반응함"
            rel_updates.append(
                {
                    "characterId": target_cid,
                    "targetId": "p1" if self.genre == "trpg" else "char-protag",
                    "stage": new_stage,
                    "lastEventId": ev_id,
                    "toneNote": tone_note_new,
                }
            )

        compound_note = f" + 복합 의도({secondary_label})" if secondary_label else ""

        patch: dict[str, Any] = {
            "worldFlags": flags_update,
            "timelineAppend": [
                {
                    "id": ev_id,
                    "timeLabel": f"Turn {st['turnCount'] + 1}",
                    "event": f"자유 행동 선언: {safe_display_text}",
                    "participants": [p for p in ["p1", target_cid] if p],
                    "visibility": "player_public",
                }
            ],
            "memoryUpdates": npc_updates,
            "relationshipUpdates": rel_updates,
            "clueTransfers": clue_transfers,
            "intentHistoryAppend": {
                "turn": st["turnCount"] + 1,
                "intent": intent_id,
                "targetNpc": target_cid,
                "tier": tier,
            },
        }
        if pid in st.get("players", {}):
            patch["playerUpdates"] = {pid: {"vital": vital}}
        elif "p1" in st.get("players", {}):
            patch["playerUpdates"] = {"p1": {"vital": vital}}
        if dc_delta:
            patch["doomClockDelta"] = dc_delta
            patch["doomClockReason"] = dc_reason

        patch_res = self.rt.apply_patch(patch)
        item_tag = f" + 소지품 보너스(+1)" if item_bonus else ""
        rule_title = active_rule.get("label", intent_label) if active_rule else intent_label
        scene_label = (
            "세계 법칙 발동"
            if matched_rule
            else ("학습된 규칙 발동" if (learned_rule or pkg_rule) else intent_label)
        )
        narration = (
            f"▶ 자유 행동 선언: \"{safe_display_text}\"\n"
            f"▶ 해석: {rule_title}{compound_note} (`{stat_name}`{item_tag}) · `{formula}` → {dice_res.get('rolls', [])} = **{total}**\n\n"
            f"{body}{pivot_line}{npc_pattern_line}"
        )
        return {
            "ok": True,
            "sceneTitle": f"자유 행동 ({scene_label})",
            "narration": narration,
            "dialogue": [],
            "diceRoll": dice_res,
            "requiresRoll": None,
            "statePatchApplied": patch_res,
            "resolutionSource": resolution_source,
            "matchedWorldRule": active_rule.get("id") if active_rule else None,
            "detectedIntent": intent_id,
            "detectedSecondaryIntent": secondary_intent,
            "intentPivotDetected": pivot_type is not None,
            "pivotType": pivot_type,
            "detectedTargetNpc": target_cid,
            "detectedItem": used_item,
            "hybridHint": {
                "canEscalateToLlm": resolution_source == "intent_parser",
                "reason": (
                    "세계 법칙에 직접 매칭됨"
                    if matched_rule
                    else (
                        "승인된 학습/지식 패키지 규칙에 매칭됨 (Zero-LLM 적용)"
                        if (learned_rule or pkg_rule)
                        else "범용 의도 파서로 처리됨 — 하이브리드 앱에서는 선택적으로 LLM 즉흥 서술 보강 가능"
                    )
                ),
            },
            "isFinished": False,
            "ending": None,
        }

    # ------------------------------------------------------------------
    # TRPG Zero-LLM Engine
    # ------------------------------------------------------------------
    def _step_trpg(self, act: dict[str, Any], viewer: str) -> dict[str, Any]:
        act_type = act.get("type", "start")
        trt = self.rt.scenario.get("talemoaRuntime", {})
        scenes = trt.get("scenes", []) if isinstance(trt, dict) else []
        roles = trt.get("roles", []) if isinstance(trt, dict) else []
        motif = self.rt.scenario.get("motifReframing", {})
        st = self.rt.state
        sc_custom = self.standalone_cfg.get("trpg", {}) if isinstance(self.standalone_cfg.get("trpg"), dict) else {}

        if act_type == "start":
            intro = trt.get("intro") or self.rt.scenario.get("publicSummary", "")
            motif_line = f"\n\n[{motif.get('motif')}] — {motif.get('earlyMeaning')}." if self.density == "novel" and motif else ""
            return {
                "ok": True,
                "sceneTitle": f"{self.rt.scenario.get('title')} · 세션 준비",
                "narration": f"{intro}{motif_line}\n\n본격적으로 움직이기 전, GM 비공개 결과표로 당신의 캐릭터를 정합니다.",
                "dialogue": [],
                "diceRoll": None,
                "requiresRoll": None,
                "statePatchApplied": None,
                "isFinished": False,
                "ending": None,
            }

        if act_type == "chargen":
            pid = self._resolve_player_id(act, viewer)
            seed = act.get("seed")
            r1 = self.rt.roll_dice("1d6", seed=seed)
            r2 = self.rt.roll_dice("1d6", seed=(seed + 1) if isinstance(seed, int) else None)
            chosen_role = roles[(r1["total"] - 1) % len(roles)] if roles else {
                "id": "adventurer",
                "name": "현장 모험가",
                "desc": "관찰 +2 · 화술 +1",
                "stats": {"관찰": 2, "화술": 1, "손재주": 0},
            }
            gm_tables = (self.rt.scenario.get("runtimeConfig") or {}).get("gmOnlyTables", {})
            item_table = gm_tables.get("startingItems") if isinstance(gm_tables, dict) else None
            default_items = self.profile["defaultItems"]
            items = item_table[(r2["total"] - 1) % len(item_table)] if isinstance(item_table, list) and item_table else default_items[(r2["total"] - 1) % len(default_items)]
            vital_name = trt.get("vitalName") or self.profile["vitalName"]
            player_name = str(act.get("playerName") or f"당신({chosen_role.get('name')})")
            player_sheet = {
                "playerId": pid,
                "name": player_name,
                "roleId": chosen_role.get("id"),
                "role": chosen_role.get("name"),
                "vitalName": vital_name,
                "vital": 10,
                "stats": copy.deepcopy(chosen_role.get("stats", {"investigate": 1, "talk": 1, "act": 1})),
                "inventory": [items],
            }
            patch_res = self.rt.apply_patch(
                {
                    "currentScene": st.get("currentScene", 0),
                    "worldFlags": {"chargen_done": True},
                    "playerUpdates": {pid: player_sheet},
                }
            )
            cur_sc = scenes[0] if scenes else {}
            stat_str = " · ".join(f"{k} {v:+d}" for k, v in player_sheet["stats"].items())
            narration = (
                f"[캐릭터 생성 완료 — GM 비공개 결과표 선언]\n"
                f"주사위 눈금 {r1['total']}, {r2['total']}에 따라 당신은 **{chosen_role.get('name')}**({chosen_role.get('desc', '')})로 확정되었습니다.\n"
                f"• 능력치: {stat_str} | {vital_name}: 10 | 소지품: {items}\n\n"
                f"── {cur_sc.get('name', '1장')} ──\n"
                f"{cur_sc.get('desc', '')}"
            )
            return {
                "ok": True,
                "sceneTitle": cur_sc.get("name", "1장"),
                "narration": narration,
                "dialogue": [],
                "diceRoll": {"chargenRolls": [r1, r2]},
                "requiresRoll": None,
                "statePatchApplied": patch_res,
                "isFinished": False,
                "ending": None,
            }

        if act_type == "talk_npc":
            cid = str(act.get("characterId", ""))
            mem = st["characterMemories"].get(cid)
            if not mem:
                return {"ok": False, "narration": f"인물 '{cid}'을(를) 찾을 수 없습니다.", "isFinished": False}
            npc_st = st.get("npcStates", {}).get(cid, {})
            if npc_st.get("status") in ("departed", "absent", "incapacitated", "dead", "arrested"):
                status_note = npc_st.get("statusNote") or "이미 자리를 떠났습니다"
                return {
                    "ok": True,
                    "sceneTitle": f"{mem.get('name')} (부재 중)",
                    "narration": f"**{mem.get('name')}**에게 말을 걸려 했지만, 이미 자리에 없습니다. ({status_note})",
                    "dialogue": [],
                    "npcUnavailable": True,
                    "resolutionSource": "causal_invariant",
                    "isFinished": False,
                }
            rels = mem.get("relationships", [])
            p_rel = next((r for r in rels if r.get("targetId") == "p1"), None)
            stage = p_rel.get("stage", "초면") if p_rel else "초면"
            tone_note = p_rel.get("toneNote") if p_rel else (rels[0].get("toneNote", "") if rels else "")
            npc_scripts = sc_custom.get("npcDialogues", {}).get(cid, {})
            custom_line = npc_scripts.get(stage) or npc_scripts.get("default")

            if custom_line:
                line = str(custom_line)
            else:
                if stage == "초면":
                    line = f"\"처음 뵙는 얼굴이네요. 무슨 일로 오셨나요?\" ({tone_note or mem.get('desire', '')})"
                else:
                    line = f"\"아까 나눈 이야기, 잘 기억하고 있습니다.\" ({tone_note or '한결 부드러워진 어조로 답합니다.'})"

            next_stage = "안면" if stage == "초면" else "신뢰"
            ev_id = f"ev-live-talk-{st['turnCount'] + 1}"
            patch_res = self.rt.apply_patch(
                {
                    "worldFlags": {f"talked_{cid}": True},
                    "timelineAppend": [
                        {
                            "id": ev_id,
                            "timeLabel": f"Turn {st['turnCount'] + 1}",
                            "event": f"{mem.get('name')}와(과) 대화를 나누며 관계를 쌓음",
                            "participants": ["p1", cid],
                            "visibility": "player_public",
                        }
                    ],
                    "memoryUpdates": [{"characterId": cid, "addKnownFacts": [ev_id]}],
                    "relationshipUpdates": [
                        {
                            "characterId": cid,
                            "targetId": "p1",
                            "stage": next_stage,
                            "lastEventId": ev_id,
                            "toneNote": f"이전 대화를 기억하며 {next_stage} 단계의 태도로 응대함",
                        }
                    ],
                }
            )
            cur_sc = scenes[st["currentScene"]] if 0 <= st["currentScene"] < len(scenes) else {}
            return {
                "ok": True,
                "sceneTitle": cur_sc.get("name", self.rt.scenario.get("title")),
                "narration": f"**{mem.get('name')}**에게 다가갑니다.\n{line}\n*(일반 대화이므로 {self.clock_label}는 움직이지 않습니다.)*",
                "dialogue": [{"speaker": mem.get("name"), "characterId": cid, "text": line}],
                "diceRoll": None,
                "requiresRoll": None,
                "statePatchApplied": patch_res,
                "isFinished": False,
                "ending": None,
            }

        if act_type == "advance_scene":
            next_idx = st.get("currentScene", 0) + 1
            if next_idx >= len(scenes):
                return self._step_trpg({"type": "ending"}, viewer)
            patch_res = self.rt.apply_patch({"currentScene": next_idx})
            cur_sc = scenes[next_idx]
            return {
                "ok": True,
                "sceneTitle": cur_sc.get("name", f"{next_idx + 1}장"),
                "narration": f"발걸음을 옮겨 다음 장소에 도착합니다.\n\n── {cur_sc.get('name')} ──\n{cur_sc.get('desc', '')}",
                "dialogue": [],
                "diceRoll": None,
                "requiresRoll": None,
                "statePatchApplied": patch_res,
                "isFinished": False,
                "ending": None,
            }

        if act_type in ("choose", "resolve_roll"):
            idx = st.get("currentScene", 0)
            if idx >= len(scenes):
                return self._step_trpg({"type": "ending"}, viewer)
            sc = scenes[idx]
            choices = sc.get("choices", [])
            pid = self._resolve_player_id(act, viewer)
            player = st.get("players", {}).get(pid) or st.get("players", {}).get("p1", {})
            p_stats = player.get("stats", {})

            if act_type == "choose":
                cidx = int(act.get("choiceIndex", 0))
                if cidx < 0 or cidx >= len(choices):
                    cidx = 0
                choice_text = str(choices[cidx])
                stat_name, stat_mod = _stat_key_for_choice(choice_text, cidx, p_stats)
                formula = f"2d6{stat_mod:+d}" if stat_mod else "2d6"
                req_roll = {
                    "choiceIndex": cidx,
                    "choiceText": choice_text,
                    "stat": stat_name,
                    "modifier": stat_mod,
                    "formula": formula,
                    "target": 7,
                    "strongHit": 10,
                }
                if not act.get("autoRoll", True):
                    patch_res = self.rt.apply_patch({"pendingRoll": req_roll})
                    return {
                        "ok": True,
                        "sceneTitle": sc.get("name"),
                        "narration": f"당신은 **\"{choice_text}\"** 행동을 선언했습니다.\n결과를 가르기 위해 **{stat_name} 판정(`{formula}`, 7+ 성공 / 10+ 대성공)**을 굴려 주세요!",
                        "dialogue": [],
                        "diceRoll": None,
                        "requiresRoll": req_roll,
                        "statePatchApplied": patch_res,
                        "isFinished": False,
                        "ending": None,
                    }
            else:
                req_roll = st.get("pendingRoll") or {
                    "choiceIndex": 0,
                    "choiceText": str(choices[0]) if choices else "행동",
                    "stat": "판정",
                    "modifier": 0,
                    "formula": "2d6",
                }

            dice_res = act.get("diceRoll")
            if not isinstance(dice_res, dict) or "total" not in dice_res:
                dice_res = self.rt.roll_dice(req_roll["formula"], seed=act.get("seed"))
            total = int(dice_res["total"])
            tier = "strong_hit" if total >= 10 else ("partial_hit" if total >= 7 else "miss")

            scene_outcomes = sc_custom.get("sceneOutcomes", {}).get(str(idx), {})
            choice_out = scene_outcomes.get(str(req_roll["choiceIndex"]), {})
            custom_text = choice_out.get(tier)

            clue = sc.get("clue", "")
            item = sc.get("item", "")
            vital_name = player.get("vitalName") or self.profile["vitalName"]
            vital = int(player.get("vital", 10))
            flags_update: dict[str, Any] = {f"scene_{idx}_resolved": True}
            dc_delta = 0
            dc_reason = ""
            clues_collected = int(st["worldFlags"].get("_trpg_clues_found", 0))
            inv = list(player.get("inventory", []))

            if tier == "strong_hit":
                clues_collected += 1
                flags_update["_trpg_clues_found"] = clues_collected
                if item and item not in inv:
                    inv.append(item)
                outcome_text = custom_text or (
                    f"**[대성공 · {total}]** 기막힌 판단이 완벽하게 들어맞았습니다! "
                    f"핵심 성과 **「{clue}」**을(를) 깔끔히 확보했고, "
                    + (f"유용한 소지품 **「{item}」**까지 손에 넣었습니다." if item else "상황의 주도권을 완전히 쥐었습니다.")
                )
            elif tier == "partial_hit":
                clues_collected += 1
                flags_update["_trpg_clues_found"] = clues_collected
                vital = max(0, vital - 1)
                cost_line = self.profile["partialCost"].format(vitalName=vital_name, vital=vital)
                outcome_text = custom_text or (
                    f"**[부분 성공 · {total}]** 아슬아슬하게 목표에 닿았습니다! "
                    f"**「{clue}」**을(를) 확보했지만, {cost_line}"
                )
            else:
                vital = max(0, vital - 2)
                dc_delta = 1
                dc_reason = f"6- 판정 대실패({total})로 {self.clock_label} 전진"
                miss_line = self.profile["missTwist"].format(vitalName=vital_name, vital=vital, clockLabel=self.clock_label)
                outcome_text = custom_text or (
                    f"**[실패 전진 · {total}]** 계획대로 풀리지 않았습니다! {miss_line} "
                    f"하지만 혼란 속에서도 **「{clue}」**의 실마리만은 놓치지 않고 다음 국면으로 이어집니다."
                )

            if clues_collected >= max(2, len(scenes) - 1):
                flags_update["truth_revealed"] = True

            next_scene = idx + 1
            patch: dict[str, Any] = {
                "pendingRoll": None,
                "worldFlags": flags_update,
                "currentScene": next_scene if next_scene < len(scenes) else len(scenes),
                "playerUpdates": {pid: {"vital": vital, "inventory": inv}},
                "clueTransfers": [{"clue": clue, "owner": pid, "public": True}] if clue else [],
            }
            if dc_delta:
                patch["doomClockDelta"] = dc_delta
                patch["doomClockReason"] = dc_reason
            patch_res = self.rt.apply_patch(patch)

            transition_text = ""
            if next_scene < len(scenes) and self.rt.state["doomClock"] < self.rt.state["doomClockMax"]:
                nxt = scenes[next_scene]
                transition_text = f"\n\n── {nxt.get('name')} ──\n{nxt.get('desc', '')}"
            else:
                transition_text = "\n\n모든 장면이 절정에 다다랐습니다. 이제 오늘의 선택이 만들어 낸 결말을 확인할 차례입니다."

            narration = (
                f"▶ 선언: {req_roll['choiceText']}\n"
                f"▶ 판정: `{req_roll['formula']}` → 눈금 {dice_res.get('rolls', [])} = **{total}**\n\n"
                f"{outcome_text}{transition_text}"
            )
            return {
                "ok": True,
                "sceneTitle": scenes[next_scene]["name"] if next_scene < len(scenes) else "결말 직전",
                "narration": narration,
                "dialogue": [],
                "diceRoll": dice_res,
                "requiresRoll": None,
                "statePatchApplied": patch_res,
                "isFinished": False,
                "ending": None,
            }

        if act_type == "ending":
            end_eval = self.rt.evaluate_endings()
            patch_res = self.rt.apply_patch({"unlockTruth": True, "worldFlags": {"_standalone_finished": True}})
            echo = f"\n\n[열린 수미상관 · {motif.get('motif')}]\n{motif.get('lateMeaning', '')}" if motif else ""
            narration = f"══ 최종 결말 ══\n\n{end_eval.get('suggestedText', '')}{echo}"
            return {
                "ok": True,
                "sceneTitle": f"엔딩 · {end_eval.get('suggestedKey')}",
                "narration": narration,
                "dialogue": [],
                "diceRoll": None,
                "requiresRoll": None,
                "statePatchApplied": patch_res,
                "isFinished": True,
                "ending": end_eval,
            }

        return {"ok": False, "narration": f"알 수 없는 TRPG 행동 유형: {act_type}", "isFinished": False}

    # ------------------------------------------------------------------
    # Murder Mystery Zero-LLM Engine
    # ------------------------------------------------------------------
    def _step_mm(self, act: dict[str, Any], viewer: str) -> dict[str, Any]:
        act_type = act.get("type", "start")
        trt = self.rt.scenario.get("talemoaRuntime", {})
        clues = trt.get("clues", []) if isinstance(trt, dict) else []
        suspects = trt.get("suspects", []) if isinstance(trt, dict) else []
        st = self.rt.state
        owner = viewer.split(":", 1)[1] if viewer.startswith("character:") else "detective"
        phase = st.get("phase") or "prep"

        if act_type == "start":
            intro = trt.get("intro") or self.rt.scenario.get("publicSummary", "")
            role = trt.get("role", "사건 조사자")
            suspect_lines = "\n".join(f"• **{s.get('name')}**: \"{s.get('alibi')}\"" for s in suspects)
            narration = (
                f"══ {self.rt.scenario.get('title')} (준비 페이즈) ══\n"
                f"• 당신의 역할: {role}\n\n"
                f"{intro}\n\n"
                f"[용의자들의 초기 알리바이]\n{suspect_lines}"
            )
            return {
                "ok": True,
                "sceneTitle": "준비 · 사건 숙지",
                "narration": narration,
                "dialogue": [],
                "diceRoll": None,
                "requiresRoll": None,
                "statePatchApplied": None,
                "isFinished": False,
                "ending": None,
            }

        if act_type == "next_phase":
            phases = st.get("phases") or ["prep", "investigate_1", "secret_talk", "investigate_2", "discuss", "vote_and_ending"]
            cur_i = phases.index(phase) if phase in phases else 0
            nxt_phase = phases[min(cur_i + 1, len(phases) - 1)]
            patch_res = self.rt.apply_patch({"phaseTransition": nxt_phase})
            phase_labels = {
                "investigate_1": "1차 조사 페이즈 — 현장 단서를 비공개로 수집하고, 필요한 단서만 공개할 수 있습니다.",
                "secret_talk": "1:1 밀담 페이즈 — 원하는 인물과 따로 대화해 속내나 상호 알리바이를 확인하세요.",
                "investigate_2": "2차 조사 페이즈 — 남은 핵심 단서를 확보해 알리바이의 균열을 찾으세요.",
                "discuss": "전체 토론 · 추궁 페이즈 — 모은 단서를 바탕으로 각 용의자의 알리바이를 추궁하세요.",
                "vote_and_ending": "최종 비밀 투표 페이즈 — 이제 진범이라고 확신하는 인물 1명을 지목하세요.",
            }
            return {
                "ok": True,
                "sceneTitle": f"페이즈 전환 · {nxt_phase}",
                "narration": f"▶ **{phase_labels.get(nxt_phase, nxt_phase)}**",
                "dialogue": [],
                "diceRoll": None,
                "requiresRoll": None,
                "statePatchApplied": patch_res,
                "isFinished": False,
                "ending": None,
            }

        if act_type == "investigate":
            cidx = int(act.get("clueIndex", 0))
            if not (0 <= cidx < len(clues)):
                return {"ok": False, "narration": "해당 번호의 단서가 없습니다.", "isFinished": False}
            clue_text = str(clues[cidx])
            patch_res = self.rt.apply_patch(
                {"clueTransfers": [{"clue": clue_text, "owner": owner, "public": bool(act.get("public", False))}]}
            )
            vis_note = "전체 공개됨" if act.get("public", False) else "개인 비공개 획득 (원할 때 전체 공개 가능)"
            return {
                "ok": True,
                "sceneTitle": f"{phase} · 단서 확보",
                "narration": f"현장을 세밀히 살핀 끝에 새로운 단서를 발견했습니다!\n\n📌 **단서 #{cidx + 1}**: {clue_text}\n*({vis_note})*",
                "dialogue": [],
                "diceRoll": None,
                "requiresRoll": None,
                "statePatchApplied": patch_res,
                "isFinished": False,
                "ending": None,
            }

        if act_type == "share_clue":
            clue_text = str(act.get("clue", ""))
            patch_res = self.rt.apply_patch({"clueTransfers": [{"clue": clue_text, "owner": owner, "public": True}]})
            return {
                "ok": True,
                "sceneTitle": "단서 전체 공개",
                "narration": f"당신이 확보한 단서를 테이블 중앙에 올려 모두와 공유했습니다.\n📌 {clue_text}",
                "dialogue": [],
                "diceRoll": None,
                "requiresRoll": None,
                "statePatchApplied": patch_res,
                "isFinished": False,
                "ending": None,
            }

        if act_type == "secret_talk":
            tid = str(act.get("targetId", ""))
            mem = st["characterMemories"].get(tid)
            if not mem:
                return {"ok": False, "narration": f"밀담 대상 '{tid}'을(를) 찾을 수 없습니다.", "isFinished": False}
            rels = mem.get("relationships", [])
            rel_hint = rels[0].get("toneNote", "") if rels else "조심스럽게 주변을 살핍니다."
            summary = f"{owner}와(과) {mem.get('name')}의 1:1 밀담: {mem.get('name')}이(가) 자신의 입장과 주변 정황을 털어놓음"
            patch_res = self.rt.apply_patch(
                {"secretTalkAppend": [{"participants": [owner, tid], "summary": summary}]}
            )
            talk_text = (
                f"**{mem.get('name')}**과(와) 복도 구석에서 1:1 밀담을 나눕니다.\n"
                f"\"{mem.get('desire', '진실이 밝혀지길 바랄 뿐이오.')} — 다만 남들 앞에서는 꺼내기 어려운 사정이 있소.\"\n"
                f"*({rel_hint} · 이 대화 기록은 밀담 참여자 2인에게만 비공개 저장됩니다.)*"
            )
            return {
                "ok": True,
                "sceneTitle": f"1:1 밀담 · {mem.get('name')}",
                "narration": talk_text,
                "dialogue": [{"speaker": mem.get("name"), "characterId": tid, "text": talk_text}],
                "diceRoll": None,
                "requiresRoll": None,
                "statePatchApplied": patch_res,
                "isFinished": False,
                "ending": None,
            }

        if act_type == "confront":
            sname = str(act.get("suspectName", ""))
            sp = next((s for s in suspects if s.get("name") == sname), None)
            if not sp:
                return {"ok": False, "narration": f"용의자 '{sname}'을(를) 찾을 수 없습니다.", "isFinished": False}
            owned_count = len(set(st.get("playerClues", {}).get(owner, [])) | set(st.get("publicClues", [])))
            if owned_count < 2:
                remaining = max(0, len(clues) - owned_count)
                extra_hint = f"아직 현장에 살펴보지 않은 단서가 {remaining}곳 남아 있습니다." if remaining > 0 else ""
                if isinstance(self.knowledge_pkg, dict):
                    for eh in self.knowledge_pkg.get("exceptionHandlers", []):
                        if isinstance(eh, dict) and eh.get("trigger") == "insufficient_clues":
                            extra_hint = str(eh.get("response", extra_hint)).format(remaining=remaining, owned=owned_count)
                            break
                narration = (
                    f"**{sname}**에게 의혹을 제기했지만, 아직 결정적 물증이 부족합니다.\n"
                    f"**{sname}**: \"{sp.get('alibi')} 근거 없이 사람 몰아세우지 마시죠.\"\n"
                    f"*(힌트: 조사 페이즈에서 단서를 최소 2개 이상 모은 뒤 추궁하면 빈틈을 찌를 수 있습니다. {extra_hint})*"
                )
                return {
                    "ok": True,
                    "sceneTitle": f"추궁 · {sname}",
                    "narration": narration,
                    "dialogue": [{"speaker": sname, "text": sp.get("alibi")}],
                    "diceRoll": None,
                    "requiresRoll": None,
                    "statePatchApplied": None,
                    "isFinished": False,
                    "ending": None,
                }
            patch_res = self.rt.apply_patch({"worldFlags": {f"confronted_{sname}": True}})
            narration = f"확보한 단서({owned_count}개)를 들이밀며 **{sname}**을(를) 정면으로 추궁합니다!\n\n▶ {sp.get('confront')}"
            return {
                "ok": True,
                "sceneTitle": f"추궁 성공 · {sname}",
                "narration": narration,
                "dialogue": [{"speaker": sname, "text": sp.get("confront")}],
                "diceRoll": None,
                "requiresRoll": None,
                "statePatchApplied": patch_res,
                "isFinished": False,
                "ending": None,
            }

        if act_type == "vote":
            sname = str(act.get("suspectName", ""))
            patch_res = self.rt.apply_patch(
                {
                    "phaseTransition": "vote_and_ending",
                    "votes": {owner: sname},
                    "unlockTruth": True,
                    "worldFlags": {"_standalone_finished": True},
                }
            )
            end_eval = self.rt.evaluate_endings()
            motif = self.rt.scenario.get("motifReframing", {})
            verdict = "🎉 **진범 검거 성공!**" if end_eval.get("culpritCaught") else f"🌑 **추리 실패…** (지목: {sname} / 진범: {end_eval.get('culprit')})"
            echo = f"\n\n[수미상관 여운 · {motif.get('motif')}]\n{motif.get('lateMeaning', '')}" if motif else ""
            narration = f"══ 최종 투표 결과 & 결말북 ══\n\n{verdict}\n\n{end_eval.get('truth', '')}{echo}"
            return {
                "ok": True,
                "sceneTitle": "결말북 · 진상 공개",
                "narration": narration,
                "dialogue": [],
                "diceRoll": None,
                "requiresRoll": None,
                "statePatchApplied": patch_res,
                "isFinished": True,
                "ending": end_eval,
            }

        return {"ok": False, "narration": f"알 수 없는 머더미스터리 행동 유형: {act_type}", "isFinished": False}

    # ------------------------------------------------------------------
    # Game Zero-LLM Engine
    # ------------------------------------------------------------------
    def _step_game(self, act: dict[str, Any], viewer: str) -> dict[str, Any]:
        act_type = act.get("type", "start")
        grt = self.rt.scenario.get("gameRuntime", {})
        chapters = grt.get("chapters", []) if isinstance(grt, dict) else []
        motif = self.rt.scenario.get("motifReframing", {})
        st = self.rt.state
        cur_id = st.get("currentChapter")
        cur_idx = next((i for i, c in enumerate(chapters) if isinstance(c, dict) and c.get("id") == cur_id), 0)
        cur_ch = chapters[cur_idx] if 0 <= cur_idx < len(chapters) else {}
        game_custom = self.standalone_cfg.get("game", {}) if isinstance(self.standalone_cfg.get("game"), dict) else {}

        if act_type == "start":
            narration = (
                f"══ {self.rt.scenario.get('title')} ══\n"
                f"{self.rt.scenario.get('publicSummary', '')}\n\n"
                f"• 초반 모티프: {motif.get('motif', '')} — {motif.get('earlyMeaning', '')}\n\n"
                f"── {cur_ch.get('title', '1장')} ──\n"
                f"▶ 목표: {cur_ch.get('playGoal', '')}"
            )
            return {
                "ok": True,
                "sceneTitle": cur_ch.get("title", "1장"),
                "narration": narration,
                "dialogue": [],
                "diceRoll": None,
                "requiresRoll": None,
                "statePatchApplied": None,
                "isFinished": False,
                "ending": None,
            }

        if act_type == "explore":
            new_flags: dict[str, Any] = {f"cleared_{cur_ch.get('id')}": True}
            for wf in cur_ch.get("worldFlags", []) or []:
                new_flags[str(wf)] = True
            ev_id = f"ev-live-ch-{cur_ch.get('id')}"
            patch_res = self.rt.apply_patch(
                {
                    "worldFlags": new_flags,
                    "timelineAppend": [
                        {
                            "id": ev_id,
                            "timeLabel": cur_ch.get("title", f"Turn {st['turnCount'] + 1}"),
                            "event": f"{cur_ch.get('playGoal', '챕터 목표')}을(를) 완수함",
                            "participants": ["char-protag"],
                            "visibility": "player_public",
                        }
                    ],
                }
            )
            ch_prose = game_custom.get("chapterNarration", {}).get(cur_ch.get("id"))
            body = ch_prose or f"**「{cur_ch.get('playGoal')}」**을(를) 완수했습니다. 여정의 조각들이 하나씩 맞물리기 시작합니다."
            return {
                "ok": True,
                "sceneTitle": f"{cur_ch.get('title')} · 목표 달성",
                "narration": body,
                "dialogue": [],
                "diceRoll": None,
                "requiresRoll": None,
                "statePatchApplied": patch_res,
                "isFinished": False,
                "ending": None,
            }

        if act_type == "talk_npc":
            cid = str(act.get("characterId", ""))
            mem = st["characterMemories"].get(cid)
            if not mem:
                return {"ok": False, "narration": f"NPC '{cid}'을(를) 찾을 수 없습니다.", "isFinished": False}
            npc_st = st.get("npcStates", {}).get(cid, {})
            if npc_st.get("status") in ("departed", "absent", "incapacitated", "dead", "arrested"):
                status_note = npc_st.get("statusNote") or "이미 자리를 비웠습니다"
                return {
                    "ok": True,
                    "sceneTitle": f"{cur_ch.get('title')} · {mem.get('name')} (부재 중)",
                    "narration": f"**{mem.get('name')}**을(를) 찾았지만 지금은 자리에 없습니다. ({status_note})",
                    "dialogue": [],
                    "npcUnavailable": True,
                    "resolutionSource": "causal_invariant",
                    "isFinished": False,
                }
            rels = mem.get("relationships", [])
            rel = rels[0] if rels else {}
            stage = rel.get("stage", "안면")
            tone_note = rel.get("toneNote", "")
            last_ev_id = rel.get("lastEventId")
            all_ev = {e.get("id"): e for e in self.rt._all_timeline_events()}
            last_ev = all_ev.get(last_ev_id) if last_ev_id else None

            custom_dlg = game_custom.get("npcDialogues", {}).get(cid, {}).get(cur_ch.get("id"))
            recalled = (
                self.learning.recall_npc_memories(str(self.rt.scenario.get("id", "")), cid, limit=2)
                if self.learning is not None
                else []
            )
            if custom_dlg:
                line = str(custom_dlg)
            else:
                recall = f"지난 일({last_ev.get('event')})을 또렷이 기억하는 듯 " if last_ev else ""
                line = f"{mem.get('name')}이(가) {recall}반갑게 눈을 맞춥니다.\n\"{tone_note or mem.get('desire')}\""
            if recalled:
                line = f"{line}\n*(장기 기억 회상: \"{recalled[0]['summary']}\")*"

            ev_id = f"ev-live-npc-{cid}-{st['turnCount'] + 1}"
            patch_res = self.rt.apply_patch(
                {
                    "worldFlags": {f"spoke_{cid}_{cur_ch.get('id')}": True},
                    "timelineAppend": [
                        {
                            "id": ev_id,
                            "timeLabel": cur_ch.get("title", "대화"),
                            "event": f"{mem.get('name')}와(과) 깊은 대화를 나눔",
                            "participants": ["char-protag", cid],
                            "visibility": "player_public",
                        }
                    ],
                    "memoryUpdates": [{"characterId": cid, "addKnownFacts": [ev_id]}],
                    "relationshipUpdates": [
                        {
                            "characterId": cid,
                            "targetId": rel.get("targetId", "char-protag"),
                            "stage": "신뢰" if stage in ("안면", "신뢰") else "안면",
                            "lastEventId": ev_id,
                            "toneNote": tone_note or "이전 사건을 기억하며 마음을 연 어조",
                        }
                    ],
                }
            )
            return {
                "ok": True,
                "sceneTitle": f"{cur_ch.get('title')} · {mem.get('name')}",
                "narration": line,
                "dialogue": [{"speaker": mem.get("name"), "characterId": cid, "text": line}],
                "diceRoll": None,
                "requiresRoll": None,
                "statePatchApplied": patch_res,
                "isFinished": False,
                "ending": None,
            }

        if act_type == "next_chapter":
            if cur_idx + 1 >= len(chapters):
                return self._step_game({"type": "ending"}, viewer)
            nxt = chapters[cur_idx + 1]
            patch_res = self.rt.apply_patch({"currentChapter": nxt.get("id")})
            return {
                "ok": True,
                "sceneTitle": nxt.get("title"),
                "narration": f"── {nxt.get('title')} ──\n▶ 새로운 목표: {nxt.get('playGoal', '')}",
                "dialogue": [],
                "diceRoll": None,
                "requiresRoll": None,
                "statePatchApplied": patch_res,
                "isFinished": False,
                "ending": None,
            }

        if act_type == "ending":
            end_eval = self.rt.evaluate_endings()
            patch_res = self.rt.apply_patch({"unlockTruth": True, "worldFlags": {"_standalone_finished": True}})
            rec = end_eval.get("recommendedEnding")
            if rec:
                end_text = f"**{rec.get('title')}**\n여운: {rec.get('emotion', '')}"
            else:
                end_text = "**열린 결말 · 미완의 기록**\n아직 모든 조각이 모이지 않은 채 여정이 막을 내립니다."
            echo = f"\n\n[수미상관 · {motif.get('motif')}]\n초반: {motif.get('earlyMeaning', '')}\n결말: {motif.get('lateMeaning', '')}" if motif else ""
            return {
                "ok": True,
                "sceneTitle": rec.get("title") if rec else "엔딩",
                "narration": f"══ 여정의 결말 ══\n\n{end_text}{echo}",
                "dialogue": [],
                "diceRoll": None,
                "requiresRoll": None,
                "statePatchApplied": patch_res,
                "isFinished": True,
                "ending": end_eval,
            }

        return {"ok": False, "narration": f"알 수 없는 게임 행동 유형: {act_type}", "isFinished": False}


def run_interactive_cli(
    runtime: ScenarioRuntime,
    state_path: Path | None = None,
    viewer: str = "player_public",
    learning: Any | None = None,
    knowledge_pkg: dict[str, Any] | None = None,
) -> int:
    """Zero-LLM interactive terminal player accepting BOTH menu numbers AND direct freeform text!"""
    runner = StandaloneRunner(runtime, learning=learning, knowledge_pkg=knowledge_pkg)
    res = runner.step({"type": "start", "viewer": viewer})
    while True:
        print("\n" + "=" * 60)
        print(f"[{res.get('sceneTitle', '')}] (Turn {res.get('turnCount', 0)} · Tone: {res.get('tone', '')})")
        print("-" * 60)
        print(res.get("narration", ""))
        if not res.get("guard", {}).get("ok", True):
            print("\n[GUARD WARNING]", res["guard"]["violations"])
        actions = res.get("availableActions", [])
        if not actions:
            break
        print("\n선택 가능한 행동 (번호 입력 또는 자유 행동 문장 직접 입력):")
        for i, item in enumerate(actions, 1):
            print(f"  {i}. {item['label']}")
        print("  q. 종료")
        try:
            raw = input("\n입력 > ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n세션을 종료합니다.")
            break
        if not raw:
            continue
        if raw.lower() in ("q", "quit", "exit"):
            break
        if raw.isdigit() and 1 <= int(raw) <= len(actions):
            chosen = dict(actions[int(raw) - 1]["action"])
            chosen.setdefault("viewer", viewer)
        else:
            chosen = {"type": "freeform", "text": raw, "viewer": viewer}
        res = runner.step(chosen)
        if state_path is not None:
            runtime.save_state(state_path)
    return 0
