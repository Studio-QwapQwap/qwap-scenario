#!/usr/bin/env python3
"""
QwapQwap Scenario Skill — Continual Learning & Experience Engine (v3.4)
Zero-dependency extension module adding 4-layer memory & continual improvement
WITHOUT mutating Canon, WITHOUT leaking secrets, and WITHOUT manipulating dice odds.

Data Layer Separation:
  Layer A: Canon (immutable scenario JSON — NEVER modified by learning)
  Layer B: Session Memory (ScenarioRuntime.state — per-session isolated)
  Layer C: PlayerProfileStore (explicit preferences vs inferred style + bounded long-term NPC memory)
  Layer D: ExperienceStore (generalized telemetry, Zero-LLM & LLM-hybrid rule candidates,
                            strict spoiler/meta/canon validation, versioned approval & rollback)

Works 100% offline in Zero-LLM mode AND accepts optional LLM-hybrid rule proposals
(always staged as unapproved candidates until validated and explicitly approved).
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import sys
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from validate_scenario import META_LEAK_TERMS
except ImportError:
    sys.path.insert(0, str(Path(__file__).parent))
    from validate_scenario import META_LEAK_TERMS

MAX_LONG_TERM_MEMORIES = 200
MAX_RECENT_HASHES = 60
MAX_UNHANDLED_LOG = 300


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().casefold()


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    fd, tmp_name = tempfile.mkstemp(prefix=".qwap_learn_", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _extract_scenario_secret_terms(scenario: dict[str, Any] | None) -> list[str]:
    """Collect forbiddenSpoilerTerms + character secretsHeld to scrub before persisting cross-session data."""
    if not isinstance(scenario, dict):
        return []
    terms: list[str] = []
    for t in scenario.get("forbiddenSpoilerTerms", []):
        if isinstance(t, str) and t.strip():
            terms.append(t.strip())
    rcfg = scenario.get("runtimeConfig")
    if isinstance(rcfg, dict):
        for t in rcfg.get("extraForbiddenTerms", []):
            if isinstance(t, str) and t.strip():
                terms.append(t.strip())
    for ch in scenario.get("characterMemories", []):
        if isinstance(ch, dict):
            for sec in ch.get("secretsHeld", []):
                if isinstance(sec, str) and len(sec.strip()) >= 10:
                    terms.append(sec.strip())
    return terms


def contains_sensitive_or_meta(text: str, scenario: dict[str, Any] | None = None) -> list[str]:
    """Return list of safety violations if text leaks spoilers, character secrets, or GM meta terms."""
    if not isinstance(text, str) or not text.strip():
        return []
    norm_txt = _norm(text)
    violations: list[str] = []
    for mterm in META_LEAK_TERMS:
        if _norm(mterm) in norm_txt:
            violations.append(f"[META_LEAK] '{mterm}'")
    for sterm in _extract_scenario_secret_terms(scenario):
        if _norm(sterm) in norm_txt:
            violations.append(f"[SECRET_OR_SPOILER] '{sterm[:24]}'")
    return violations


def _extract_korean_keywords(text: str) -> list[str]:
    """Extract clean 2+ char Korean/alphanumeric tokens for Zero-LLM pattern mining."""
    stopwords = {
        "한다", "했다", "하고", "하며", "에서", "으로", "에게", "앞에서", "갑자기",
        "몰래", "조용히", "슬쩍", "그냥", "한번", "다시", "지금", "여기", "저기",
    }
    raw_tokens = re.findall(r"[가-힣A-Za-z0-9]{2,12}", text)
    out: list[str] = []
    for tok in raw_tokens:
        low = tok.casefold()
        if low in stopwords:
            continue
        # Strip common Korean trailing particles cleanly when token length >= 3
        for suffix in ("으로", "에서", "에게", "한테", "을", "를", "은", "는", "이", "가", "과", "와", "도", "만"):
            if len(low) >= 3 and low.endswith(suffix) and len(low) - len(suffix) >= 2:
                low = low[: -len(suffix)]
                break
        if len(low) >= 2 and low not in stopwords and low not in out:
            out.append(low)
    return out


# ----------------------------------------------------------------------
# Layer C: Player Profile Store (Explicit vs Inferred + Long-Term Memory)
# ----------------------------------------------------------------------
class PlayerProfileStore:
    """Persistent, opt-in Player Memory separated into explicit settings and inferred style."""

    def __init__(self, data: dict[str, Any] | None = None, path: Path | None = None) -> None:
        self._lock = threading.RLock()
        self.path = path
        self.data: dict[str, Any] = copy.deepcopy(data) if isinstance(data, dict) else self._default_data()

    @classmethod
    def from_file(cls, path: str | Path) -> "PlayerProfileStore":
        p = Path(path)
        if p.exists():
            data = json.loads(p.read_text(encoding="utf-8-sig"))
            return cls(data=data, path=p)
        return cls(path=p)

    def _default_data(self) -> dict[str, Any]:
        return {
            "profileVersion": "1.0",
            "updatedAt": _utc_now(),
            "explicit": {
                "enabled": True,
                "preferredDensity": None,  # "compact" | "standard" | "novel" | None
                "preferredDifficulty": "normal",
                "favoriteGenres": [],
                "favoriteTones": [],
                "customTags": [],
            },
            "inferred": {
                "sessionsPlayed": 0,
                "totalTurns": 0,
                "actionTypeCounts": {},
                "intentCounts": {},
                "toneCounts": {},
                "favoriteTags": {},
                "topStyle": None,
                "freeformTurns": 0,
                "freeformRatio": 0.0,
            },
            "longTermMemories": [],
            "recentNarrationHashes": [],
        }

    def is_enabled(self) -> bool:
        with self._lock:
            return bool(self.data.get("explicit", {}).get("enabled", True))

    def export(self) -> dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self.data)

    def save(self, path: str | Path | None = None) -> None:
        with self._lock:
            target = Path(path) if path is not None else self.path
            if target is None:
                return
            self.data["updatedAt"] = _utc_now()
            _atomic_write_json(target, self.data)

    def update_explicit(self, updates: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            exp = self.data.setdefault("explicit", {})
            if "enabled" in updates and isinstance(updates["enabled"], bool):
                exp["enabled"] = updates["enabled"]
            if "preferredDensity" in updates and updates["preferredDensity"] in (None, "compact", "standard", "novel"):
                exp["preferredDensity"] = updates["preferredDensity"]
            if "preferredDifficulty" in updates and updates["preferredDifficulty"] in ("easy", "normal", "hard"):
                exp["preferredDifficulty"] = updates["preferredDifficulty"]
            for list_key in ("favoriteGenres", "favoriteTones", "customTags"):
                if isinstance(updates.get(list_key), list):
                    exp[list_key] = [str(x).strip() for x in updates[list_key] if str(x).strip()]
            self.data["updatedAt"] = _utc_now()
            self.save()
            return self.export()

    def reset(self, keep_explicit: bool = False) -> dict[str, Any]:
        with self._lock:
            saved_explicit = copy.deepcopy(self.data.get("explicit")) if keep_explicit else None
            self.data = self._default_data()
            if saved_explicit is not None:
                self.data["explicit"] = saved_explicit
            self.save()
            return self.export()

    def is_repetitive(self, text: str) -> bool:
        """Check whether an output narration duplicates a recent narration."""
        if not text:
            return False
        digest = hashlib.sha256(_norm(text).encode("utf-8")).hexdigest()[:16]
        with self._lock:
            return digest in self.data.get("recentNarrationHashes", [])

    def record_narration_hash(self, text: str) -> None:
        if not self.is_enabled() or not text:
            return
        digest = hashlib.sha256(_norm(text).encode("utf-8")).hexdigest()[:16]
        with self._lock:
            hashes = self.data.setdefault("recentNarrationHashes", [])
            if digest not in hashes:
                hashes.append(digest)
            if len(hashes) > MAX_RECENT_HASHES:
                del hashes[:-MAX_RECENT_HASHES]

    def record_turn(
        self,
        action_type: str,
        tone: str,
        intent: str | None = None,
        tags: list[str] | None = None,
    ) -> None:
        if not self.is_enabled():
            return
        with self._lock:
            inf = self.data.setdefault("inferred", {})
            inf["totalTurns"] = int(inf.get("totalTurns", 0)) + 1
            if action_type == "start":
                inf["sessionsPlayed"] = int(inf.get("sessionsPlayed", 0)) + 1

            atc = inf.setdefault("actionTypeCounts", {})
            atc[action_type] = int(atc.get(action_type, 0)) + 1

            tc = inf.setdefault("toneCounts", {})
            if tone:
                tc[tone] = int(tc.get(tone, 0)) + 1

            if action_type == "freeform":
                inf["freeformTurns"] = int(inf.get("freeformTurns", 0)) + 1

            if intent:
                ic = inf.setdefault("intentCounts", {})
                ic[intent] = int(ic.get(intent, 0)) + 1
                inf["topStyle"] = max(ic.items(), key=lambda kv: kv[1])[0]

            if tags:
                ft = inf.setdefault("favoriteTags", {})
                for tg in tags:
                    if isinstance(tg, str) and tg.strip():
                        key = tg.strip().casefold()
                        ft[key] = int(ft.get(key, 0)) + 1

            total = max(1, int(inf["totalTurns"]))
            inf["freeformRatio"] = round(int(inf.get("freeformTurns", 0)) / total, 3)
            self.data["updatedAt"] = _utc_now()
            self.save()

    def add_long_term_memory(
        self,
        scenario_id: str,
        summary: str,
        npc_id: str | None = None,
        tags: list[str] | None = None,
        scenario: dict[str, Any] | None = None,
    ) -> bool:
        """Store a deduplicated, spoiler-scrubbed long-term memory (e.g., for multi-session games like 만물상)."""
        if not self.is_enabled() or not isinstance(summary, str) or not summary.strip():
            return False
        # Strict privacy & spoiler check: never persist GM secrets or spoilers into player memory!
        if contains_sensitive_or_meta(summary, scenario):
            return False

        clean_summary = summary.strip()
        dedup_key = hashlib.sha256(f"{scenario_id}|{npc_id or ''}|{_norm(clean_summary)}".encode("utf-8")).hexdigest()[:16]
        with self._lock:
            mems = self.data.setdefault("longTermMemories", [])
            if any(m.get("id") == dedup_key for m in mems):
                return False
            mems.append(
                {
                    "id": dedup_key,
                    "scenarioId": scenario_id,
                    "npcId": npc_id,
                    "summary": clean_summary,
                    "tags": [str(t).strip().casefold() for t in (tags or []) if str(t).strip()],
                    "createdAt": _utc_now(),
                }
            )
            # Capacity management: trim oldest entries beyond cap
            if len(mems) > MAX_LONG_TERM_MEMORIES:
                del mems[:-MAX_LONG_TERM_MEMORIES]
            self.save()
            return True

    def recall_memories(
        self,
        scenario_id: str | None = None,
        npc_id: str | None = None,
        query_tags: list[str] | None = None,
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        """Retrieve relevant long-term memories by scenario, NPC, and tag overlap."""
        with self._lock:
            mems = list(self.data.get("longTermMemories", []))
        qtags = {t.strip().casefold() for t in (query_tags or []) if isinstance(t, str) and t.strip()}
        scored: list[tuple[int, dict[str, Any]]] = []
        for m in mems:
            if scenario_id is not None and m.get("scenarioId") != scenario_id:
                continue
            if npc_id is not None and m.get("npcId") != npc_id:
                continue
            score = 1
            if qtags:
                mtags = set(m.get("tags", []))
                score += len(qtags & mtags) * 3
            scored.append((score, copy.deepcopy(m)))
        scored.sort(key=lambda pair: (pair[0], pair[1].get("createdAt", "")), reverse=True)
        return [item for _, item in scored[:limit]]

    def compute_action_weights(self, actions: list[dict[str, Any]]) -> dict[str, float]:
        """Compute non-coercive preference weights for UI highlighting / ambient event prioritization.
        Never hides actions and NEVER alters dice odds!
        """
        with self._lock:
            inf = self.data.get("inferred", {})
            atc = inf.get("actionTypeCounts", {})
            fav_tags = inf.get("favoriteTags", {})
        weights: dict[str, float] = {}
        for act in actions:
            aid = str(act.get("id", ""))
            atype = str((act.get("action") or {}).get("type", ""))
            label = str(act.get("label", "")).casefold()
            w = 1.0
            if atype in atc:
                w += min(0.5, int(atc[atype]) * 0.05)
            for tag, cnt in fav_tags.items():
                if tag in label:
                    w += min(0.5, int(cnt) * 0.1)
            weights[aid] = round(w, 2)
        return weights


# ----------------------------------------------------------------------
# Layer D: Experience Knowledge Store (Telemetry + Versioned Rule Pipeline)
# ----------------------------------------------------------------------
class ExperienceStore:
    """Generalized cross-session experience store with staged rule candidates,
    strict validation, versioned approval, and instant rollback."""

    def __init__(self, data: dict[str, Any] | None = None, path: Path | None = None) -> None:
        self._lock = threading.RLock()
        self.path = path
        self.data: dict[str, Any] = copy.deepcopy(data) if isinstance(data, dict) else self._default_data()

    @classmethod
    def from_file(cls, path: str | Path) -> "ExperienceStore":
        p = Path(path)
        if p.exists():
            data = json.loads(p.read_text(encoding="utf-8-sig"))
            return cls(data=data, path=p)
        return cls(path=p)

    def _default_data(self) -> dict[str, Any]:
        return {
            "experienceVersion": "1.0",
            "ruleSchemaVersion": 0,
            "updatedAt": _utc_now(),
            "telemetry": {
                "totalRecordedTurns": 0,
                "rollStats": {"strong_hit": 0, "partial_hit": 0, "miss": 0},
                "deadlockEvents": 0,
                "repetitionEvents": 0,
                "clueShortageEvents": 0,
                "guardBlockEvents": 0,
                "unhandledFreeforms": [],
            },
            "candidates": [],
            "approvedRules": [],
            "versionHistory": [],
        }

    def export(self) -> dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self.data)

    def save(self, path: str | Path | None = None) -> None:
        with self._lock:
            target = Path(path) if path is not None else self.path
            if target is None:
                return
            self.data["updatedAt"] = _utc_now()
            _atomic_write_json(target, self.data)

    def record_turn_telemetry(
        self,
        *,
        genre: str,
        tone: str,
        dice_tier: str | None = None,
        deadlock: bool = False,
        repetitive: bool = False,
        clue_shortage: bool = False,
        guard_blocked: bool = False,
        unhandled_freeform: dict[str, Any] | None = None,
        scenario: dict[str, Any] | None = None,
    ) -> None:
        with self._lock:
            tel = self.data.setdefault("telemetry", {})
            tel["totalRecordedTurns"] = int(tel.get("totalRecordedTurns", 0)) + 1
            if dice_tier in ("strong_hit", "partial_hit", "miss"):
                rs = tel.setdefault("rollStats", {"strong_hit": 0, "partial_hit": 0, "miss": 0})
                rs[dice_tier] = int(rs.get(dice_tier, 0)) + 1
            if deadlock:
                tel["deadlockEvents"] = int(tel.get("deadlockEvents", 0)) + 1
            if repetitive:
                tel["repetitionEvents"] = int(tel.get("repetitionEvents", 0)) + 1
            if clue_shortage:
                tel["clueShortageEvents"] = int(tel.get("clueShortageEvents", 0)) + 1
            if guard_blocked:
                tel["guardBlockEvents"] = int(tel.get("guardBlockEvents", 0)) + 1

            # Store ONLY generalized keywords & intent — NEVER raw PII or scenario secrets!
            if isinstance(unhandled_freeform, dict):
                raw_text = str(unhandled_freeform.get("text", ""))
                if not contains_sensitive_or_meta(raw_text, scenario):
                    kws = _extract_korean_keywords(raw_text)
                    if kws:
                        uf = tel.setdefault("unhandledFreeforms", [])
                        uf.append(
                            {
                                "genre": genre,
                                "tone": tone,
                                "intent": unhandled_freeform.get("intent", "creative_improv"),
                                "keywords": kws[:6],
                                "timestamp": _utc_now(),
                            }
                        )
                        if len(uf) > MAX_UNHANDLED_LOG:
                            del uf[:-MAX_UNHANDLED_LOG]
            self.save()

    def analyze_quality(self) -> dict[str, Any]:
        """Generate a Zero-LLM quality diagnostic report from accumulated telemetry."""
        with self._lock:
            tel = self.data.get("telemetry", {})
            rs = tel.get("rollStats", {})
            total_rolls = sum(int(rs.get(k, 0)) for k in ("strong_hit", "partial_hit", "miss"))
            miss_rate = round(int(rs.get("miss", 0)) / total_rolls, 3) if total_rolls else 0.0
            strong_rate = round(int(rs.get("strong_hit", 0)) / total_rolls, 3) if total_rolls else 0.0

            findings: list[str] = []
            if total_rolls >= 5 and miss_rate > 0.55:
                findings.append(f"판정 실패율({miss_rate:.0%})이 높습니다. 능력치 보정이나 도구 보너스 기회를 늘리는 시나리오 보완을 권장합니다.")
            if total_rolls >= 5 and strong_rate > 0.75:
                findings.append(f"대성공률({strong_rate:.0%})이 높습니다. 긴장감을 높일 대안 도전이나 리스크 요소를 검토하세요.")
            if int(tel.get("clueShortageEvents", 0)) >= 2:
                findings.append("머더미스터리 단서 부족으로 추궁이 막힌 사례가 반복되었습니다. 1차 조사 단서 배치를 보강하세요.")
            if int(tel.get("deadlockEvents", 0)) >= 2:
                findings.append("진행 교착 사례가 감지되었습니다. 3단 단서 경로나 Fail Forward 대안 경로를 점검하세요.")
            if int(tel.get("repetitionEvents", 0)) >= 2:
                findings.append("반복 서술이 감지되었습니다. `standaloneContent` 변주 문구 추가를 권장합니다.")

            return {
                "totalRecordedTurns": int(tel.get("totalRecordedTurns", 0)),
                "totalRolls": total_rolls,
                "rollDistribution": copy.deepcopy(rs),
                "missRate": miss_rate,
                "strongHitRate": strong_rate,
                "deadlockEvents": int(tel.get("deadlockEvents", 0)),
                "repetitionEvents": int(tel.get("repetitionEvents", 0)),
                "clueShortageEvents": int(tel.get("clueShortageEvents", 0)),
                "guardBlockEvents": int(tel.get("guardBlockEvents", 0)),
                "unhandledFreeformCount": len(tel.get("unhandledFreeforms", [])),
                "pendingCandidates": sum(1 for c in self.data.get("candidates", []) if c.get("status") in ("pending", "validated")),
                "activeApprovedRules": sum(1 for r in self.data.get("approvedRules", []) if r.get("active", True)),
                "ruleSchemaVersion": int(self.data.get("ruleSchemaVersion", 0)),
                "recommendations": findings,
            }

    # ------------------------------------------------------------------
    # Staged Rule Candidate Pipeline (Mine / Propose -> Validate -> Approve -> Rollback)
    # ------------------------------------------------------------------
    def propose_candidate(
        self,
        rule: dict[str, Any],
        source: str = "manual",
        tone: str | None = None,
        evidence_count: int = 1,
    ) -> dict[str, Any]:
        """Stage a new rule improvement candidate (NEVER immediately active until validated & approved)."""
        if not isinstance(rule, dict):
            raise ValueError("Candidate rule must be a JSON object.")
        with self._lock:
            cid = f"cand-{len(self.data['candidates']) + 1:04d}"
            entry = {
                "candidateId": cid,
                "source": source,  # "zero_llm_frequency" | "llm_hybrid_proposal" | "manual"
                "tone": tone,
                "evidenceCount": int(evidence_count),
                "status": "pending",
                "createdAt": _utc_now(),
                "rule": copy.deepcopy(rule),
                "validationReport": None,
            }
            self.data["candidates"].append(entry)
            self.save()
            return copy.deepcopy(entry)

    def mine_candidates(self, min_count: int = 2) -> list[dict[str, Any]]:
        """Zero-LLM pattern mining: detect recurring keywords in unhandled freeforms and draft rule candidates."""
        with self._lock:
            uf = list(self.data.get("telemetry", {}).get("unhandledFreeforms", []))
            existing_kw_sets = [
                set(c.get("rule", {}).get("keywords", []))
                for c in self.data.get("candidates", [])
            ] + [
                set(r.get("rule", {}).get("keywords", []))
                for r in self.data.get("approvedRules", [])
                if r.get("active", True)
            ]

        kw_counts: dict[tuple[str, str], int] = {}
        kw_intent: dict[tuple[str, str], str] = {}
        for item in uf:
            tone = str(item.get("tone", "drama"))
            intent = str(item.get("intent", "creative_improv"))
            for kw in item.get("keywords", []):
                key = (tone, kw)
                kw_counts[key] = kw_counts.get(key, 0) + 1
                kw_intent[key] = intent

        stat_by_intent = {
            "social_persuade": "화술",
            "social_deceive": "화술",
            "social_intimidate": "배짱",
            "stealth_sneak": "손재주",
            "investigate": "관찰",
            "craft_use": "손재주",
            "physical_force": "배짱",
        }

        created: list[dict[str, Any]] = []
        for (tone, kw), cnt in sorted(kw_counts.items(), key=lambda kv: kv[1], reverse=True):
            if cnt < min_count:
                continue
            if any(kw in ks for ks in existing_kw_sets):
                continue
            intent = kw_intent[(tone, kw)]
            stat = stat_by_intent.get(intent, "손재주")
            rule_obj = {
                "id": f"learned-{tone}-{kw}",
                "label": f"학습된 자유 행동 패턴: '{kw}' 활용",
                "keywords": [kw],
                "stat": stat,
                "strongHit": f"'{kw}'을(를) 활용한 기발한 발상이 정확히 통했습니다! 주변 상황이 유리하게 열리며 새로운 실마리를 얻습니다.",
                "partialHit": f"'{kw}'을(를) 시도해 절반의 성과를 거두었지만, 예상치 못한 작은 대가가 따라붙습니다.",
                "miss": f"'{kw}'을(를) 시도하다 뜻밖의 해프닝이 벌어졌지만, 그 덕분에 전혀 새로운 전개가 열립니다.",
                "worldFlags": {f"used_pattern_{kw}": True},
            }
            cand = self.propose_candidate(rule_obj, source="zero_llm_frequency", tone=tone, evidence_count=cnt)
            existing_kw_sets.append({kw})
            created.append(cand)
        return created

    def validate_candidate(self, candidate_id: str, scenario: dict[str, Any] | None = None) -> dict[str, Any]:
        """Validate a staged candidate for schema integrity, spoiler/secret leaks, meta terms, and ID conflicts."""
        with self._lock:
            cand = next((c for c in self.data["candidates"] if c.get("candidateId") == candidate_id), None)
            if cand is None:
                raise ValueError(f"Unknown candidateId '{candidate_id}'.")

            rule = cand.get("rule", {})
            errors: list[str] = []
            if not isinstance(rule.get("id"), str) or not rule["id"].strip():
                errors.append("[RULE] rule.id가 비어 있습니다.")
            kws = rule.get("keywords")
            if not isinstance(kws, list) or not kws or any(not isinstance(k, str) or not k.strip() for k in kws):
                errors.append("[RULE] rule.keywords는 1개 이상의 문자열 배열이어야 합니다.")

            for field in ("label", "strongHit", "partialHit", "miss"):
                val = rule.get(field)
                if isinstance(val, str):
                    for v in contains_sensitive_or_meta(val, scenario):
                        errors.append(f"[SAFETY] rule.{field}: {v}")
            if isinstance(kws, list):
                for kw in kws:
                    if isinstance(kw, str):
                        for v in contains_sensitive_or_meta(kw, scenario):
                            errors.append(f"[SAFETY] rule.keywords('{kw}'): {v}")

            # Check conflict with existing active rule IDs
            active_ids = {
                r.get("rule", {}).get("id")
                for r in self.data.get("approvedRules", [])
                if r.get("active", True)
            }
            if rule.get("id") in active_ids:
                errors.append(f"[CONFLICT] 이미 활성화된 규칙 ID와 충돌합니다: '{rule.get('id')}'")

            report = {"ok": len(errors) == 0, "errors": errors, "checkedAt": _utc_now()}
            cand["validationReport"] = report
            cand["status"] = "validated" if report["ok"] else "rejected"
            self.save()
            return copy.deepcopy(cand)

    def approve_candidate(self, candidate_id: str, reviewer: str = "creator") -> dict[str, Any]:
        """Promote a validated candidate into versioned approvedRules (with immutable audit log)."""
        with self._lock:
            cand = next((c for c in self.data["candidates"] if c.get("candidateId") == candidate_id), None)
            if cand is None:
                raise ValueError(f"Unknown candidateId '{candidate_id}'.")
            if cand.get("status") != "validated":
                raise ValueError(f"Candidate '{candidate_id}' must be validated before approval (current: {cand.get('status')}).")

            prev_ver = int(self.data.get("ruleSchemaVersion", 0))
            new_ver = prev_ver + 1
            self.data["ruleSchemaVersion"] = new_ver
            approved_entry = {
                "version": new_ver,
                "candidateId": candidate_id,
                "source": cand.get("source"),
                "tone": cand.get("tone"),
                "approvedBy": reviewer,
                "approvedAt": _utc_now(),
                "active": True,
                "rule": copy.deepcopy(cand["rule"]),
            }
            self.data["approvedRules"].append(approved_entry)
            cand["status"] = "approved"
            self.data["versionHistory"].append(
                {
                    "action": "approve",
                    "fromVersion": prev_ver,
                    "toVersion": new_ver,
                    "candidateId": candidate_id,
                    "ruleId": cand["rule"].get("id"),
                    "actor": reviewer,
                    "timestamp": _utc_now(),
                }
            )
            self.save()
            return copy.deepcopy(approved_entry)

    def rollback(self, target_version: int, reason: str = "manual rollback") -> dict[str, Any]:
        """Rollback approvedRules to target_version by deactivating rules introduced after target_version."""
        if not isinstance(target_version, int) or target_version < 0:
            raise ValueError("target_version must be an integer >= 0.")
        with self._lock:
            prev_ver = int(self.data.get("ruleSchemaVersion", 0))
            deactivated: list[str] = []
            for entry in self.data.get("approvedRules", []):
                if int(entry.get("version", 0)) > target_version and entry.get("active", True):
                    entry["active"] = False
                    deactivated.append(str(entry.get("rule", {}).get("id")))
                elif int(entry.get("version", 0)) <= target_version:
                    entry["active"] = True
            self.data["ruleSchemaVersion"] = min(prev_ver, target_version)
            rec = {
                "action": "rollback",
                "fromVersion": prev_ver,
                "toVersion": self.data["ruleSchemaVersion"],
                "deactivatedRuleIds": deactivated,
                "reason": reason,
                "timestamp": _utc_now(),
            }
            self.data["versionHistory"].append(rec)
            self.save()
            return rec

    def deactivate_rule(self, rule_id: str, reason: str = "removed bad rule") -> bool:
        with self._lock:
            found = False
            for entry in self.data.get("approvedRules", []):
                if entry.get("rule", {}).get("id") == rule_id and entry.get("active", True):
                    entry["active"] = False
                    found = True
            if found:
                self.data["versionHistory"].append(
                    {"action": "deactivate", "ruleId": rule_id, "reason": reason, "timestamp": _utc_now()}
                )
                self.save()
            return found

    def search_approved_rules(self, text: str, tone: str | None = None) -> dict[str, Any] | None:
        """Zero-LLM retrieval: match a freeform action against active, approved learned rules."""
        if not isinstance(text, str) or not text.strip():
            return None
        low = text.casefold()
        with self._lock:
            # Prefer tone-matching rules first, then tone-agnostic rules (most recent version first)
            active = [e for e in reversed(self.data.get("approvedRules", [])) if e.get("active", True)]
        for pass_tone in (True, False):
            for entry in active:
                etone = entry.get("tone")
                if pass_tone and tone and etone != tone:
                    continue
                if not pass_tone and etone not in (None, tone):
                    continue
                rule = entry.get("rule", {})
                kws = rule.get("keywords", [])
                if any(isinstance(k, str) and k.strip() and k.strip().casefold() in low for k in kws):
                    return copy.deepcopy(rule)
        return None


# ----------------------------------------------------------------------
# Coordinator Facade (Connects Layer C + Layer D to StandaloneRunner / Runtime)
# ----------------------------------------------------------------------
class LearningCoordinator:
    """Opt-in facade wiring PlayerProfileStore and ExperienceStore into live gameplay."""

    def __init__(
        self,
        player_store: PlayerProfileStore | None = None,
        experience_store: ExperienceStore | None = None,
    ) -> None:
        self.player = player_store
        self.experience = experience_store

    def preferred_density(self) -> str | None:
        if self.player and self.player.is_enabled():
            return self.player.data.get("explicit", {}).get("preferredDensity")
        return None

    def search_learned_rule(self, text: str, tone: str | None = None) -> dict[str, Any] | None:
        if self.experience is None:
            return None
        return self.experience.search_approved_rules(text, tone=tone)

    def recall_npc_memories(self, scenario_id: str, npc_id: str, limit: int = 3) -> list[dict[str, Any]]:
        if self.player is None or not self.player.is_enabled():
            return []
        return self.player.recall_memories(scenario_id=scenario_id, npc_id=npc_id, limit=limit)

    def is_repetitive(self, narration: str) -> bool:
        if self.player is None or not self.player.is_enabled():
            return False
        return self.player.is_repetitive(narration)

    def action_weights(self, actions: list[dict[str, Any]]) -> dict[str, float]:
        if self.player is None or not self.player.is_enabled():
            return {}
        return self.player.compute_action_weights(actions)

    def observe_turn(
        self,
        *,
        scenario: dict[str, Any],
        action: dict[str, Any],
        result: dict[str, Any],
    ) -> None:
        """Observe a completed turn and safely update Layer C (Player) and Layer D (Experience)."""
        act_type = str(action.get("type", "start"))
        genre = str(scenario.get("genreModule", "game"))
        tone = str(result.get("tone", "drama"))
        narration = str(result.get("narration", ""))
        intent = result.get("detectedIntent")
        dice = result.get("diceRoll") if isinstance(result.get("diceRoll"), dict) else None
        dice_tier = dice.get("tier2d6") if dice else None
        if dice_tier is None and dice and "total" in dice and act_type in ("choose", "resolve_roll", "freeform"):
            tot = int(dice["total"])
            dice_tier = "strong_hit" if tot >= 10 else ("partial_hit" if tot >= 7 else "miss")

        guard_blocked = not bool((result.get("guard") or {}).get("ok", True))
        clue_shortage = act_type == "confront" and "물증이 부족" in narration
        repetitive = self.is_repetitive(narration)

        # Layer C: Player Profile update (only if enabled!)
        if self.player and self.player.is_enabled():
            tags: list[str] = []
            if intent:
                tags.append(str(intent))
            if result.get("matchedWorldRule"):
                tags.append(str(result["matchedWorldRule"]))
            self.player.record_turn(action_type=act_type, tone=tone, intent=intent, tags=tags)
            self.player.record_narration_hash(narration)

            # Long-term NPC memory extraction (for multi-session games like 만물상)
            npc_id = result.get("detectedTargetNpc") or action.get("characterId")
            if npc_id and act_type in ("talk_npc", "freeform") and not guard_blocked:
                sess_no = int(self.player.data.get("inferred", {}).get("sessionsPlayed", 0))
                summary = (
                    f"[회차 {sess_no}] {str(action.get('text', '')).strip()[:60]}"
                    if act_type == "freeform"
                    else f"[회차 {sess_no}] {result.get('sceneTitle', '대화')}에서 교류함"
                )
                self.player.add_long_term_memory(
                    scenario_id=str(scenario.get("id", "unknown")),
                    summary=summary,
                    npc_id=str(npc_id),
                    tags=[genre, tone] + tags,
                    scenario=scenario,
                )

        # Layer D: Experience Store telemetry
        if self.experience is not None:
            unhandled = None
            if act_type == "freeform" and result.get("resolutionSource") == "intent_parser":
                unhandled = {"text": str(action.get("text", "")), "intent": intent or "creative_improv"}
            self.experience.record_turn_telemetry(
                genre=genre,
                tone=tone,
                dice_tier=dice_tier,
                deadlock=(not result.get("ok", True)) or clue_shortage,
                repetitive=repetitive,
                clue_shortage=clue_shortage,
                guard_blocked=guard_blocked,
                unhandled_freeform=unhandled,
                scenario=scenario,
            )
