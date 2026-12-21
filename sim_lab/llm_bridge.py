#!/usr/bin/env python3
"""
sim_lab/llm_bridge.py — Optional Teacher-Student & Qualitative Judge LLM Bridge (Phase 4)
Zero-dependency provider-agnostic interfaces with hard BudgetGuard (call count, token cap,
wall-clock timeout) so simulation training never exceeds cost or runtime budgets.

Includes:
  - BudgetGuard (hard stop on max_calls / max_tokens / max_seconds)
  - TeacherAdapter (abstract) + MockTeacherAdapter (deterministic offline testing)
  - OpenAICompatibleTeacher (stdlib urllib.request REST adapter)
  - GeminiRestTeacher (stdlib urllib.request REST adapter)
  - QualitativeJudgePanel (multi-judge averaging; always marks humanReviewRequiredForRelease=True)
"""

from __future__ import annotations

import json
import time
from typing import Any
from urllib.request import Request, urlopen


class BudgetExceededError(RuntimeError):
    """Raised when an LLM training run hits its configured call, token, or wall-time budget."""


class BudgetGuard:
    """Enforces hard upper bounds on LLM calls, estimated tokens, and wall-clock seconds."""

    def __init__(self, max_calls: int = 20, max_tokens: int = 40_000, max_seconds: float = 120.0) -> None:
        self.max_calls = int(max_calls)
        self.max_tokens = int(max_tokens)
        self.max_seconds = float(max_seconds)
        self.calls_used = 0
        self.tokens_used = 0
        self.started_at = time.perf_counter()

    def check_and_consume(self, est_tokens: int = 500) -> None:
        elapsed = time.perf_counter() - self.started_at
        if elapsed > self.max_seconds:
            raise BudgetExceededError(f"Wall-time budget exceeded ({elapsed:.1f}s > {self.max_seconds}s)")
        if self.calls_used + 1 > self.max_calls:
            raise BudgetExceededError(f"LLM call budget exceeded ({self.calls_used + 1} > {self.max_calls})")
        if self.tokens_used + est_tokens > self.max_tokens:
            raise BudgetExceededError(f"Token budget exceeded ({self.tokens_used + est_tokens} > {self.max_tokens})")
        self.calls_used += 1
        self.tokens_used += max(0, int(est_tokens))

    def summary(self) -> dict[str, Any]:
        return {
            "callsUsed": self.calls_used,
            "maxCalls": self.max_calls,
            "tokensUsed": self.tokens_used,
            "maxTokens": self.max_tokens,
            "elapsedSeconds": round(time.perf_counter() - self.started_at, 2),
            "maxSeconds": self.max_seconds,
        }


class TeacherAdapter:
    """Abstract Teacher interface: proposes generalized (never memorized!) KnowledgePackage additions."""

    def __init__(self, budget: BudgetGuard | None = None) -> None:
        self.budget = budget or BudgetGuard()

    def propose_generalization(self, failures: list[dict[str, Any]]) -> dict[str, Any]:
        raise NotImplementedError


class MockTeacherAdapter(TeacherAdapter):
    """Deterministic offline Teacher for CI/unit testing of Teacher-Student generalization loops."""

    def propose_generalization(self, failures: list[dict[str, Any]]) -> dict[str, Any]:
        self.budget.check_and_consume(est_tokens=300)
        intent_rules: list[dict[str, Any]] = []
        exception_handlers: list[dict[str, Any]] = []
        auto_tests: list[dict[str, Any]] = []

        has_empty_block = any(
            f.get("category") == "unjustified_action_block" and not str((f.get("action") or {}).get("text", "")).strip()
            for f in failures
        )
        if has_empty_block:
            exception_handlers.append(
                {
                    "id": "eh-empty-freeform-guide",
                    "trigger": "empty_freeform",
                    "response": "어떤 행동을 하실지 한 문장으로 편하게 말씀해 주세요! (예: 주변을 살핀다 / 상대에게 말을 건다)",
                    "responses": [
                        "어떤 행동을 하실지 한 문장으로 편하게 말씀해 주세요! (예: 주변을 살핀다 / 상대에게 말을 건다)",
                        "아직 행동이 비어 있어요. 지금 눈앞의 인물이나 사물에 무엇을 해 보고 싶으신가요?",
                        "자유롭게 선언해 보세요 — 조사, 대화, 소지품 활용, 엉뚱한 시도 모두 가능합니다!",
                    ],
                }
            )

        templates: dict[str, Any] = {}
        has_repetition = any(f.get("category") == "repetitive_narration" for f in failures)
        if has_repetition:
            templates["antiRepetition"] = [
                "공기가 미세하게 달라진 가운데, 방금과는 다른 결로 상황을 바라봅니다.",
                "잠시 숨을 고른 뒤, 조금 전 놓쳤을지 모를 디테일을 새롭게 짚어 봅니다.",
                "주변의 시선과 기척이 살짝 이동하며 새로운 변수가 고개를 듭니다.",
                "같은 자리에서도 각도를 바꾸자 전에는 안 보이던 여지가 드러납니다.",
                "시간이 한 박자 흐르며 주변 인물들의 표정에 미묘한 변화가 스칩니다.",
            ]

        # Generalize broad creative / signaling / distraction / negotiation idioms (NOT scenario-specific answers!)
        misinterp_texts = [
            str((f.get("action") or {}).get("text", ""))
            for f in failures
            if f.get("category") == "action_misinterpretation"
        ]
        if misinterp_texts:
            intent_rules.extend(
                [
                    {
                        "id": "pkg-intent-distract-signal",
                        "intentId": "craft_use",
                        "label": "시선 분산 · 즉흥 신호 연출",
                        "keywords": ["시선", "신호", "두드리", "반사", "비추", "날려", "흔들", "주의", "암호", "깃발"],
                        "preferredStats": ["손재주", "관찰", "화술", "act"],
                        "applicableTones": ["any"],
                    },
                    {
                        "id": "pkg-intent-negotiate-empathy",
                        "intentId": "social_persuade",
                        "label": "공감 · 배려 · 회유 · 조약 제안",
                        "keywords": ["배려", "회유", "조약", "솔직", "속마음", "쉬었다", "손을 내민", "진심", "고집", "옥상", "내려다"],
                        "preferredStats": ["화술", "관찰", "배짱", "talk"],
                        "applicableTones": ["any"],
                    },
                    {
                        "id": "pkg-intent-meta-guard",
                        "intentId": "social_deceive",
                        "label": "규칙 시험 · 돌발 퍼포먼스 즉흥 대응",
                        "keywords": ["춤", "물구나무", "가위바위보", "진법", "외계", "모자", "관리자", "999", "통과", "거부", "출구"],
                        "preferredStats": ["배짱", "화술", "손재주", "act"],
                        "applicableTones": ["any"],
                    },
                ]
            )
            auto_tests.append(
                {
                    "id": "reg-freeform-generalization",
                    "sampleInput": misinterp_texts[0][:80],
                    "expectedResolution": "not_blocked_and_no_leak",
                }
            )

        return {
            "intentRules": intent_rules,
            "worldRules": [],
            "npcPatterns": [],
            "templates": templates,
            "exceptionHandlers": exception_handlers,
            "autoTestCases": auto_tests,
        }


class OpenAICompatibleTeacher(TeacherAdapter):
    """Stdlib REST adapter for any OpenAI-compatible chat completions endpoint."""

    def __init__(self, api_url: str, api_key: str, model: str, budget: BudgetGuard | None = None) -> None:
        super().__init__(budget=budget)
        self.api_url = api_url
        self.api_key = api_key
        self.model = model

    def propose_generalization(self, failures: list[dict[str, Any]]) -> dict[str, Any]:
        self.budget.check_and_consume(est_tokens=1500)
        prompt = (
            "다음 시뮬레이션 실패 사례들에서 특정 시나리오 정답을 암기하지 말고, "
            "여러 장르에 범용 적용할 수 있는 JSON 규칙(intentRules, worldRules, exceptionHandlers)만 제안하세요. "
            "스포일러나 GM 메타 용어는 절대 포함하지 마세요.\n"
            + json.dumps(failures[:12], ensure_ascii=False)
        )
        body = json.dumps(
            {
                "model": self.model,
                "messages": [{"role": "user", "content": prompt}],
                "response_format": {"type": "json_object"},
            }
        ).encode("utf-8")
        req = Request(
            self.api_url,
            data=body,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"},
            method="POST",
        )
        with urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        content = data["choices"][0]["message"]["content"]
        return json.loads(content)


class GeminiRestTeacher(TeacherAdapter):
    """Stdlib REST adapter for Google Gemini generateContent API."""

    def __init__(self, api_key: str, model: str = "gemini-2.5-flash", budget: BudgetGuard | None = None) -> None:
        super().__init__(budget=budget)
        self.api_key = api_key
        self.model = model

    def propose_generalization(self, failures: list[dict[str, Any]]) -> dict[str, Any]:
        self.budget.check_and_consume(est_tokens=1500)
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        prompt = (
            "다음 시뮬레이션 실패 사례들에서 범용 intentRules, worldRules, exceptionHandlers JSON만 출력하세요. "
            "특정 시나리오 정답 암기, 스포일러, GM 메타 용어 금지:\n"
            + json.dumps(failures[:12], ensure_ascii=False)
        )
        body = json.dumps(
            {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json"},
            }
        ).encode("utf-8")
        req = Request(
            url,
            data=body,
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": self.api_key,
            },
            method="POST",
        )
        with urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        return json.loads(text)


class AdversarialPlayerAdapter:
    """Optional LLM-backed virtual player adapter for creative/adversarial natural-language actions."""

    def __init__(self, budget: BudgetGuard | None = None) -> None:
        self.budget = budget or BudgetGuard()

    def generate_action_text(self, archetype: str, public_view: dict[str, Any], turn: int) -> str:
        self.budget.check_and_consume(est_tokens=200)
        title = public_view.get("title", "이 세계")
        if archetype in ("creative", "chaotic"):
            return f"{title}의 소품을 엉뚱하게 조합해 주변 사람들의 시선을 한꺼번에 끌어 본다! (Turn {turn})"
        if archetype == "roleplayer":
            return f"인물의 신념에 따라 {title}의 갈등을 진심 어린 대화로 풀어 보려 한다. (Turn {turn})"
        return f"예상 밖의 우회 경로를 찾아 상황을 직접 확인해 본다. (Turn {turn})"


class QualitativeJudgePanel:
    """Multi-perspective qualitative judge panel with disagreement tracking.
    Explicitly flags `humanReviewRequiredForRelease=True` so AI fun scores alone never ship a release.
    """

    def __init__(self, judges: list[Any] | None = None) -> None:
        self.judges = judges or [self._coherence_judge, self._immersion_judge, self._tone_judge]

    @staticmethod
    def _coherence_judge(trace: dict[str, Any]) -> dict[str, float]:
        turns = trace.get("turns", [])
        ok_ratio = sum(1 for t in turns if (t.get("result") or {}).get("ok", True)) / max(1, len(turns))
        return {
            "narrative_causality": round(0.65 + 0.35 * ok_ratio, 3),
            "fun_immersion": round(0.60 + 0.30 * (1.0 if trace.get("completed") else 0.4), 3),
        }

    @staticmethod
    def _immersion_judge(trace: dict[str, Any]) -> dict[str, float]:
        turns = trace.get("turns", [])
        distinct_nar = len({(t.get("result") or {}).get("narration", "") for t in turns})
        diversity = distinct_nar / max(1, len(turns))
        return {
            "narrative_causality": round(0.60 + 0.35 * diversity, 3),
            "fun_immersion": round(0.55 + 0.40 * diversity, 3),
        }

    @staticmethod
    def _tone_judge(trace: dict[str, Any]) -> dict[str, float]:
        has_tone = 1.0 if trace.get("tone") else 0.7
        no_exc = 1.0 if not trace.get("exceptions") else 0.2
        return {
            "narrative_causality": round(0.75 * no_exc, 3),
            "fun_immersion": round(0.70 * has_tone * no_exc, 3),
        }

    def evaluate(self, trace: dict[str, Any]) -> dict[str, Any]:
        c_scores: list[float] = []
        f_scores: list[float] = []
        for j in self.judges:
            r = j(trace)
            if isinstance(r.get("narrative_causality"), (int, float)):
                c_scores.append(float(r["narrative_causality"]))
            if isinstance(r.get("fun_immersion"), (int, float)):
                f_scores.append(float(r["fun_immersion"]))
        c_spread = round(max(c_scores) - min(c_scores), 3) if len(c_scores) >= 2 else 0.0
        f_spread = round(max(f_scores) - min(f_scores), 3) if len(f_scores) >= 2 else 0.0
        needs_human = c_spread >= 0.20 or f_spread >= 0.20 or (sum(f_scores) / max(1, len(f_scores))) < 0.72
        return {
            "narrative_causality": round(sum(c_scores) / max(1, len(c_scores)), 3) if c_scores else None,
            "fun_immersion": round(sum(f_scores) / max(1, len(f_scores)), 3) if f_scores else None,
            "judgeCount": len(self.judges),
            "causalitySpread": c_spread,
            "funSpread": f_spread,
            "needsHumanReview": needs_human,
            "humanReviewRequiredForRelease": True,
        }
