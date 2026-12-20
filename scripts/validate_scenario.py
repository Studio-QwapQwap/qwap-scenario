#!/usr/bin/env python3
"""
QwapQwap Scenario Skill — Standard Library Validator (v1.0)
Validates common narrative integrity (canon, timeline, character memories,
foreshadowing payoffs, spoiler isolation, motif reframing, independent review)
and genre runtime schemas (TRPG / Murder Mystery / Game).
"""

import json
import sys
from pathlib import Path

VALID_GENRES = {"game", "trpg", "murder-mystery"}
VALID_VISIBILITY = {"creator_only", "gm_only", "player_public"}
VALID_REL_STAGES = {"초면", "안면", "신뢰", "경계", "적대"}


def validate_scenario(data: dict) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    # 1. Required metadata
    for key in ["schemaVersion", "id", "title", "genreModule", "theme", "targetEmotion", "publicSummary"]:
        if not isinstance(data.get(key), str) or not data[key].strip():
            errors.append(f"[META] 필수 문자열 필드 누락 또는 빈 값: '{key}'")

    genre = data.get("genreModule")
    if genre not in VALID_GENRES:
        errors.append(f"[META] genreModule은 {sorted(VALID_GENRES)} 중 하나여야 합니다. (현재: {genre})")

    # 2. Motif reframing (Craft M4)
    motif = data.get("motifReframing")
    if not isinstance(motif, dict):
        warnings.append("[CRAFT-M4] motifReframing(모티프 의미 전복)이 정의되지 않았습니다.")
    else:
        for mk in ["motif", "earlyMeaning", "lateMeaning"]:
            if not isinstance(motif.get(mk), str) or not motif[mk].strip():
                errors.append(f"[CRAFT-M4] motifReframing.{mk} 값이 비어 있습니다.")
        if motif.get("earlyMeaning") and motif.get("earlyMeaning") == motif.get("lateMeaning"):
            warnings.append("[CRAFT-M4] earlyMeaning과 lateMeaning이 동일합니다. 정서 변주를 검토하세요.")

    # 3. Spoiler isolation (Coherence C3)
    pub_summary = str(data.get("publicSummary", ""))
    forbidden = data.get("forbiddenSpoilerTerms", [])
    if isinstance(forbidden, list):
        for term in forbidden:
            if isinstance(term, str) and term.strip() and term in pub_summary:
                errors.append(f"[COHERENCE-C3] publicSummary에 금지 스포일러 어휘가 노출됨: '{term}'")

    # 4. Canon & Timeline (Coherence C1)
    canon = data.get("canon", [])
    if not isinstance(canon, list) or len(canon) == 0:
        errors.append("[COHERENCE-C1] 확정 설정(canon)이 최소 1개 이상 필요합니다.")

    timeline = data.get("timeline", [])
    event_ids = set()
    if not isinstance(timeline, list) or len(timeline) == 0:
        errors.append("[COHERENCE-C1] 사건 시간선(timeline)이 최소 1개 이상 필요합니다.")
    else:
        prev_order = -1
        for idx, ev in enumerate(timeline):
            eid = ev.get("id")
            order = ev.get("order")
            vis = ev.get("visibility", "")
            if not eid or eid in event_ids:
                errors.append(f"[COHERENCE-C1] timeline[{idx}] id 누락 또는 중복: {eid}")
            else:
                event_ids.add(eid)
            if not isinstance(order, int) or order <= prev_order:
                errors.append(f"[COHERENCE-C1] timeline[{idx}] order가 오름차순 정수가 아닙니다: {order}")
            else:
                prev_order = order
            if not (vis in VALID_VISIBILITY or (isinstance(vis, str) and vis.startswith("character:"))):
                errors.append(f"[COHERENCE-C3] timeline[{idx}] visibility 값 오류: '{vis}'")

    # 5. Foreshadowing payoff (Coherence C4)
    foreshadowing = data.get("foreshadowing", [])
    if not isinstance(foreshadowing, list) or len(foreshadowing) == 0:
        warnings.append("[COHERENCE-C4] 복선(foreshadowing) 항목이 비어 있습니다.")
    else:
        for idx, fs in enumerate(foreshadowing):
            if not fs.get("setupScene") or not fs.get("payoffScene"):
                errors.append(f"[COHERENCE-C4] foreshadowing[{idx}]에 setupScene 또는 payoffScene이 누락되었습니다.")

    # 6. Character memories & relationships (Coherence C2 + Craft M1)
    chars = data.get("characterMemories", [])
    char_ids = set()
    if not isinstance(chars, list) or len(chars) == 0:
        errors.append("[COHERENCE-C2] characterMemories(인물 기억 원장)가 최소 1명 이상 필요합니다.")
    else:
        for idx, ch in enumerate(chars):
            cid = ch.get("characterId")
            if not cid or cid in char_ids:
                errors.append(f"[COHERENCE-C2] characterMemories[{idx}] characterId 누락 또는 중복: {cid}")
            else:
                char_ids.add(cid)
            if not isinstance(ch.get("desire"), str) or not ch["desire"].strip():
                errors.append(f"[CRAFT-M1] 인물 '{cid}'의 핵심 욕망(desire)이 비어 있습니다.")

        for ch in chars:
            cid = ch.get("characterId")
            for fid in ch.get("knownFacts", []):
                if fid not in event_ids:
                    errors.append(f"[COHERENCE-C2] 인물 '{cid}'의 knownFacts '{fid}'가 timeline에 없습니다.")
            for rel in ch.get("relationships", []):
                tid = rel.get("targetId")
                if tid not in char_ids:
                    errors.append(f"[COHERENCE-C2] 인물 '{cid}'의 관계 대상 '{tid}'가 characterMemories에 없습니다.")
                if rel.get("stage") not in VALID_REL_STAGES:
                    errors.append(f"[COHERENCE-C2] 인물 '{cid}'→'{tid}' 관계 단계 오류: '{rel.get('stage')}'")
                lev = rel.get("lastEventId")
                if lev and lev not in event_ids:
                    errors.append(f"[COHERENCE-C2] 인물 '{cid}'→'{tid}' lastEventId '{lev}'가 timeline에 없습니다.")

    # 7. Independent review gate
    rev = data.get("reviewStatus", {})
    if not isinstance(rev, dict) or not rev.get("reviewerIndependent"):
        errors.append("[REVIEW] 독립 서사 검수(reviewStatus.reviewerIndependent=true)가 완료되지 않았습니다.")
    if not rev.get("coherencePassed"):
        errors.append("[REVIEW] 축 1(빈틈없는가: coherencePassed)이 통과 상태가 아닙니다.")
    if not rev.get("craftPassed"):
        errors.append("[REVIEW] 축 2(맛있는가: craftPassed)가 통과 상태가 아닙니다.")

    # 8. Optional TaleMoa playable runtime validation
    rt = data.get("talemoaRuntime")
    if isinstance(rt, dict):
        mode = rt.get("mode")
        if mode == "TRPG":
            roles = rt.get("roles", [])
            scenes = rt.get("scenes", [])
            if len(roles) < 3:
                errors.append("[TRPG] talemoaRuntime.roles는 최소 3종이 필요합니다.")
            if len(scenes) < 3:
                errors.append("[TRPG] talemoaRuntime.scenes는 최소 3장 이상 필요합니다.")
            for idx, sc in enumerate(scenes):
                if not sc.get("clue") or len(sc.get("choices", [])) < 3:
                    errors.append(f"[TRPG] scenes[{idx}]에 clue 또는 3개 이상의 choices가 필요합니다.")
            for ek in ["endingTrue", "endingNormal", "endingBad"]:
                if not rt.get(ek):
                    errors.append(f"[TRPG] 필수 엔딩 누락: '{ek}'")
        elif mode == "MM":
            clues = rt.get("clues", [])
            suspects = rt.get("suspects", [])
            if len(clues) < 3:
                errors.append("[MM] talemoaRuntime.clues는 최소 3개 이상 필요합니다.")
            if len(suspects) < 3:
                errors.append("[MM] talemoaRuntime.suspects는 최소 3명 이상 필요합니다.")
            culprits = [s.get("name") for s in suspects if s.get("isCulprit") is True]
            if len(culprits) != 1:
                errors.append(f"[MM] 진범(isCulprit=true)은 정확히 1명이어야 합니다. (현재: {culprits})")
            for sp in suspects:
                if not sp.get("alibi") or not sp.get("confront"):
                    errors.append(f"[MM] 용의자 '{sp.get('name')}'에 alibi 또는 confront가 누락되었습니다.")
            if not rt.get("truth"):
                errors.append("[MM] truth(진상 공개)가 비어 있습니다.")

    # 9. Optional Game runtime validation
    grt = data.get("gameRuntime")
    if isinstance(grt, dict):
        chapters = grt.get("chapters", [])
        endings = grt.get("endings", [])
        if len(chapters) < 2:
            errors.append("[GAME] gameRuntime.chapters는 최소 2장 이상 필요합니다.")
        for idx, ch in enumerate(chapters):
            if not ch.get("playGoal") or not ch.get("narrativeGoal"):
                errors.append(f"[GAME] chapters[{idx}]에 playGoal 또는 narrativeGoal이 누락되었습니다.")
        if len(endings) < 2:
            errors.append("[GAME] gameRuntime.endings는 최소 2개 이상 필요합니다.")

    return errors, warnings


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("Usage: python validate_scenario.py <file1.json> [file2.json ...]")
        return 2

    exit_code = 0
    for arg in argv[1:]:
        path = Path(arg)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"[FAIL] {path}: JSON 읽기 오류 — {exc}")
            exit_code = 1
            continue

        errors, warnings = validate_scenario(data)
        if errors:
            print(f"[FAIL] {path} ({len(errors)} errors, {len(warnings)} warnings)")
            for e in errors:
                print("  ERROR:", e)
            for w in warnings:
                print("  WARN :", w)
            exit_code = 1
        else:
            print(f"[PASS] {path} (0 errors, {len(warnings)} warnings)")
            for w in warnings:
                print("  WARN :", w)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
