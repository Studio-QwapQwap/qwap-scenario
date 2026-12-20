#!/usr/bin/env python3
"""
QwapQwap Scenario Skill — Standard Library Validator (v1.2)
- Defensive type/null checks (never crashes with Python traceback on malformed AI output)
- Spoiler leak scanning across ALL player_public surfaces (publicSummary + player_public timeline + public runtime intros)
- Foreshadowing scene reference checking against declared scenes/chapters
- Clear boundary notice: structural PASS != actual human/independent craft review
"""

import json
import sys
from pathlib import Path

VALID_GENRES = {"game", "trpg", "murder-mystery"}
VALID_VISIBILITY = {"creator_only", "gm_only", "player_public"}
VALID_REL_STAGES = {"초면", "안면", "신뢰", "경계", "적대"}
META_LEAK_TERMS = ["세력 구도", "괴이 법칙", "괴이의 법칙", "법칙을 실험", "법칙 ②", "법칙 ①", "클라이맥스", "복선 회수", "엔딩 분기"]


def is_nonempty_str(val) -> bool:
    return isinstance(val, str) and bool(val.strip())


def type_name(val) -> str:
    return type(val).__name__


def scan_spoilers(text: str, forbidden: list[str], location: str, errors: list[str]) -> None:
    if not isinstance(text, str) or not text:
        return
    for term in forbidden:
        if is_nonempty_str(term) and term in text:
            errors.append(f"[COHERENCE-C3] {location}에 금지 스포일러 어휘가 노출됨: '{term}'")


def scene_matches(ref: str, known_scenes: list[str]) -> bool:
    """True if ref matches or is a substring/prefix of any declared scene/chapter title."""
    ref_norm = ref.strip().lower()
    for sc in known_scenes:
        sc_norm = sc.strip().lower()
        if ref_norm == sc_norm or ref_norm in sc_norm or sc_norm in ref_norm:
            return True
    return False


def validate_scenario(data) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(data, dict):
        errors.append(f"[ROOT] 최상위 JSON은 객체(dict)여야 합니다. (현재: {type_name(data)})")
        return errors, warnings

    # 1. Required metadata
    for key in ["schemaVersion", "id", "title", "genreModule", "theme", "targetEmotion", "publicSummary"]:
        if not is_nonempty_str(data.get(key)):
            errors.append(f"[META] 필수 문자열 필드 누락 또는 형식 오류: '{key}' (현재: {type_name(data.get(key))})")

    genre = data.get("genreModule")
    if genre not in VALID_GENRES:
        errors.append(f"[META] genreModule은 {sorted(VALID_GENRES)} 중 하나여야 합니다. (현재: {genre!r})")

    # Collect forbidden spoiler terms safely
    raw_forbidden = data.get("forbiddenSpoilerTerms", [])
    forbidden: list[str] = []
    if raw_forbidden is None:
        warnings.append("[COHERENCE-C3] forbiddenSpoilerTerms가 null입니다. 빈 배열([]) 또는 스포일러 목록으로 지정하세요.")
    elif not isinstance(raw_forbidden, list):
        errors.append(f"[COHERENCE-C3] forbiddenSpoilerTerms는 배열(list)이어야 합니다. (현재: {type_name(raw_forbidden)})")
    else:
        for idx, term in enumerate(raw_forbidden):
            if not is_nonempty_str(term):
                errors.append(f"[COHERENCE-C3] forbiddenSpoilerTerms[{idx}]는 비어 있지 않은 문자열이어야 합니다.")
            else:
                forbidden.append(term.strip())

    # 2. Motif reframing (Craft M4)
    motif = data.get("motifReframing")
    if motif is None:
        warnings.append("[CRAFT-M4] motifReframing(모티프 의미 전복)이 정의되지 않았습니다.")
    elif not isinstance(motif, dict):
        errors.append(f"[CRAFT-M4] motifReframing은 객체(dict)여야 합니다. (현재: {type_name(motif)})")
    else:
        for mk in ["motif", "earlyMeaning", "lateMeaning"]:
            if not is_nonempty_str(motif.get(mk)):
                errors.append(f"[CRAFT-M4] motifReframing.{mk} 값이 비어 있거나 문자열이 아닙니다.")
        if is_nonempty_str(motif.get("earlyMeaning")) and motif.get("earlyMeaning") == motif.get("lateMeaning"):
            warnings.append("[CRAFT-M4] earlyMeaning과 lateMeaning이 동일합니다. 정서 변주를 검토하세요.")

    # 3. Public summary spoiler scan
    if isinstance(data.get("publicSummary"), str):
        scan_spoilers(data["publicSummary"], forbidden, "publicSummary", errors)

    # 4. Canon & Timeline (Coherence C1 & C3)
    canon = data.get("canon")
    if not isinstance(canon, list) or len(canon) == 0:
        errors.append(f"[COHERENCE-C1] 확정 설정(canon)은 1개 이상의 문자열 배열이어야 합니다. (현재: {type_name(canon)})")
    else:
        for idx, item in enumerate(canon):
            if not is_nonempty_str(item):
                errors.append(f"[COHERENCE-C1] canon[{idx}]는 비어 있지 않은 문자열이어야 합니다.")

    timeline = data.get("timeline")
    event_ids: set[str] = set()
    if not isinstance(timeline, list) or len(timeline) == 0:
        errors.append(f"[COHERENCE-C1] 사건 시간선(timeline)은 1개 이상의 객체 배열이어야 합니다. (현재: {type_name(timeline)})")
    else:
        prev_order = -1
        for idx, ev in enumerate(timeline):
            if not isinstance(ev, dict):
                errors.append(f"[COHERENCE-C1] timeline[{idx}]는 객체(dict)여야 합니다. (현재: {type_name(ev)})")
                continue
            eid = ev.get("id")
            order = ev.get("order")
            vis = ev.get("visibility")
            ev_text = ev.get("event")
            if not is_nonempty_str(eid):
                errors.append(f"[COHERENCE-C1] timeline[{idx}].id 누락 또는 문자열 아님")
            elif eid in event_ids:
                errors.append(f"[COHERENCE-C1] timeline[{idx}].id 중복: '{eid}'")
            else:
                event_ids.add(eid)

            if not isinstance(order, int) or isinstance(order, bool) or order <= prev_order:
                errors.append(f"[COHERENCE-C1] timeline[{idx}].order는 오름차순 정수여야 합니다. (현재: {order!r})")
            else:
                prev_order = order

            if not is_nonempty_str(ev_text):
                errors.append(f"[COHERENCE-C1] timeline[{idx}].event 내용이 비어 있습니다.")

            if not (vis in VALID_VISIBILITY or (isinstance(vis, str) and vis.startswith("character:") and len(vis) > len("character:"))):
                errors.append(f"[COHERENCE-C3] timeline[{idx}].visibility 값 오류: {vis!r}")
            elif vis == "player_public" and isinstance(ev_text, str):
                # Scan player_public timeline events for forbidden spoiler leaks!
                scan_spoilers(ev_text, forbidden, f"timeline[{idx}]({eid}, player_public).event", errors)

    # Collect declared scenes/chapters from runtimes so foreshadowing references can be checked!
    declared_scenes: list[str] = []
    rt = data.get("talemoaRuntime")
    if isinstance(rt, dict):
        scenes = rt.get("scenes")
        if isinstance(scenes, list):
            for sc in scenes:
                if isinstance(sc, dict) and is_nonempty_str(sc.get("name")):
                    declared_scenes.append(sc["name"])
    grt = data.get("gameRuntime")
    if isinstance(grt, dict):
        chapters = grt.get("chapters")
        if isinstance(chapters, list):
            for ch in chapters:
                if isinstance(ch, dict):
                    if is_nonempty_str(ch.get("title")):
                        declared_scenes.append(ch["title"])
                    if is_nonempty_str(ch.get("id")):
                        declared_scenes.append(ch["id"])

    # 5. Foreshadowing payoff & scene reference check (Coherence C4)
    foreshadowing = data.get("foreshadowing")
    if foreshadowing is None or (isinstance(foreshadowing, list) and len(foreshadowing) == 0):
        warnings.append("[COHERENCE-C4] 복선(foreshadowing) 항목이 비어 있습니다.")
    elif not isinstance(foreshadowing, list):
        errors.append(f"[COHERENCE-C4] foreshadowing은 배열(list)이어야 합니다. (현재: {type_name(foreshadowing)})")
    else:
        for idx, fs in enumerate(foreshadowing):
            if not isinstance(fs, dict):
                errors.append(f"[COHERENCE-C4] foreshadowing[{idx}]는 객체(dict)여야 합니다. (현재: {type_name(fs)})")
                continue
            setup = fs.get("setupScene")
            payoff = fs.get("payoffScene")
            if not is_nonempty_str(setup):
                errors.append(f"[COHERENCE-C4] foreshadowing[{idx}].setupScene이 비어 있습니다.")
            elif declared_scenes and not scene_matches(setup, declared_scenes):
                errors.append(f"[COHERENCE-C4] foreshadowing[{idx}].setupScene '{setup}'이(가) 정의된 장면/챕터 목록에 없습니다.")
            if not is_nonempty_str(payoff):
                errors.append(f"[COHERENCE-C4] foreshadowing[{idx}].payoffScene이 비어 있습니다.")
            elif declared_scenes and not scene_matches(payoff, declared_scenes):
                errors.append(f"[COHERENCE-C4] foreshadowing[{idx}].payoffScene '{payoff}'이(가) 정의된 장면/챕터 목록에 없습니다.")

    # 6. Character memories & relationships (Coherence C2 + Craft M1)
    chars = data.get("characterMemories")
    char_ids: set[str] = set()
    valid_chars: list[dict] = []
    if not isinstance(chars, list) or len(chars) == 0:
        errors.append(f"[COHERENCE-C2] characterMemories(인물 기억 원장)는 1명 이상의 객체 배열이어야 합니다. (현재: {type_name(chars)})")
    else:
        for idx, ch in enumerate(chars):
            if not isinstance(ch, dict):
                errors.append(f"[COHERENCE-C2] characterMemories[{idx}]는 객체(dict)여야 합니다. (현재: {type_name(ch)})")
                continue
            valid_chars.append(ch)
            cid = ch.get("characterId")
            if not is_nonempty_str(cid):
                errors.append(f"[COHERENCE-C2] characterMemories[{idx}].characterId 누락 또는 문자열 아님")
            elif cid in char_ids:
                errors.append(f"[COHERENCE-C2] characterMemories[{idx}].characterId 중복: '{cid}'")
            else:
                char_ids.add(cid)
            if not is_nonempty_str(ch.get("desire")):
                errors.append(f"[CRAFT-M1] 인물 '{cid}'의 핵심 욕망(desire)이 비어 있습니다.")

        for ch in valid_chars:
            cid = ch.get("characterId", "<unknown>")
            known_facts = ch.get("knownFacts", [])
            if not isinstance(known_facts, list):
                errors.append(f"[COHERENCE-C2] 인물 '{cid}'의 knownFacts는 배열(list)이어야 합니다.")
            else:
                for fid in known_facts:
                    if not isinstance(fid, str) or fid not in event_ids:
                        errors.append(f"[COHERENCE-C2] 인물 '{cid}'의 knownFacts '{fid}'가 timeline에 없습니다.")

            rels = ch.get("relationships", [])
            if not isinstance(rels, list):
                errors.append(f"[COHERENCE-C2] 인물 '{cid}'의 relationships는 배열(list)이어야 합니다.")
            else:
                for ridx, rel in enumerate(rels):
                    if not isinstance(rel, dict):
                        errors.append(f"[COHERENCE-C2] 인물 '{cid}'의 relationships[{ridx}]는 객체(dict)여야 합니다. (현재: {type_name(rel)})")
                        continue
                    tid = rel.get("targetId")
                    if not isinstance(tid, str) or tid not in char_ids:
                        errors.append(f"[COHERENCE-C2] 인물 '{cid}'의 관계 대상 '{tid}'가 characterMemories에 없습니다.")
                    if rel.get("stage") not in VALID_REL_STAGES:
                        errors.append(f"[COHERENCE-C2] 인물 '{cid}'→'{tid}' 관계 단계 오류: {rel.get('stage')!r}")
                    lev = rel.get("lastEventId")
                    if lev is not None and (not isinstance(lev, str) or lev not in event_ids):
                        errors.append(f"[COHERENCE-C2] 인물 '{cid}'→'{tid}' lastEventId '{lev}'가 timeline에 없습니다.")

    # 7. Independent review status (defensive null check + honesty warning)
    rev = data.get("reviewStatus")
    if not isinstance(rev, dict):
        errors.append(f"[REVIEW] reviewStatus는 객체(dict)여야 합니다. (현재: {type_name(rev)})")
    else:
        if rev.get("reviewerIndependent") is not True:
            errors.append("[REVIEW] 독립 서사 검수(reviewStatus.reviewerIndependent=true)가 완료되지 않았습니다.")
        if rev.get("coherencePassed") is not True:
            errors.append("[REVIEW] 축 1(빈틈없는가: coherencePassed=true)이 통과 상태가 아닙니다.")
        if rev.get("craftPassed") is not True:
            errors.append("[REVIEW] 축 2(맛있는가: craftPassed=true)가 통과 상태가 아닙니다.")
        if not is_nonempty_str(rev.get("notes")):
            warnings.append("[REVIEW] reviewStatus.notes에 실제 검수 근거 요약을 남기는 것을 권장합니다.")

    # 8. Optional TaleMoa playable runtime validation
    if rt is not None and not isinstance(rt, dict):
        errors.append(f"[RUNTIME] talemoaRuntime은 객체(dict)여야 합니다. (현재: {type_name(rt)})")
    elif isinstance(rt, dict):
        mode = rt.get("mode")
        if is_nonempty_str(rt.get("intro")):
            scan_spoilers(rt["intro"], forbidden, "talemoaRuntime.intro", errors)
        if mode == "TRPG":
            roles = rt.get("roles")
            scenes = rt.get("scenes")
            if not isinstance(roles, list) or len(roles) < 3:
                errors.append("[TRPG] talemoaRuntime.roles는 최소 3종 이상의 배열이 필요합니다.")
            if not isinstance(scenes, list) or len(scenes) < 3:
                errors.append("[TRPG] talemoaRuntime.scenes는 최소 3장 이상의 배열이 필요합니다.")
            else:
                for idx, sc in enumerate(scenes):
                    if not isinstance(sc, dict):
                        errors.append(f"[TRPG] scenes[{idx}]는 객체(dict)여야 합니다. (현재: {type_name(sc)})")
                        continue
                    choices = sc.get("choices")
                    if not is_nonempty_str(sc.get("clue")) or not isinstance(choices, list) or len(choices) < 3:
                        errors.append(f"[TRPG] scenes[{idx}]에 clue 또는 3개 이상의 choices가 필요합니다.")
                    if isinstance(choices, list):
                        for cidx, ch_txt in enumerate(choices):
                            if isinstance(ch_txt, str):
                                for mterm in META_LEAK_TERMS:
                                    if mterm in ch_txt:
                                        errors.append(f"[COHERENCE-C3] scenes[{idx}].choices[{cidx}]에 GM 메타 용어 노출: '{mterm}'")
            for ek in ["endingTrue", "endingNormal", "endingBad"]:
                if not is_nonempty_str(rt.get(ek)):
                    errors.append(f"[TRPG] 필수 엔딩 누락: '{ek}'")
        elif mode == "MM":
            clues = rt.get("clues")
            suspects = rt.get("suspects")
            if not isinstance(clues, list) or len(clues) < 3:
                errors.append("[MM] talemoaRuntime.clues는 최소 3개 이상의 배열이 필요합니다.")
            if not isinstance(suspects, list) or len(suspects) < 3:
                errors.append("[MM] talemoaRuntime.suspects는 최소 3명 이상의 배열이 필요합니다.")
            else:
                culprits = []
                for idx, sp in enumerate(suspects):
                    if not isinstance(sp, dict):
                        errors.append(f"[MM] suspects[{idx}]는 객체(dict)여야 합니다. (현재: {type_name(sp)})")
                        continue
                    if sp.get("isCulprit") is True:
                        culprits.append(sp.get("name"))
                    if not is_nonempty_str(sp.get("alibi")) or not is_nonempty_str(sp.get("confront")):
                        errors.append(f"[MM] 용의자 '{sp.get('name')}'에 alibi 또는 confront가 누락되었습니다.")
                if len(culprits) != 1:
                    errors.append(f"[MM] 진범(isCulprit=true)은 정확히 1명이어야 합니다. (현재: {culprits})")
            if not is_nonempty_str(rt.get("truth")):
                errors.append("[MM] truth(진상 공개)가 비어 있습니다.")

    # 9. Optional Game runtime validation
    if grt is not None and not isinstance(grt, dict):
        errors.append(f"[GAME] gameRuntime은 객체(dict)여야 합니다. (현재: {type_name(grt)})")
    elif isinstance(grt, dict):
        chapters = grt.get("chapters")
        endings = grt.get("endings")
        if not isinstance(chapters, list) or len(chapters) < 2:
            errors.append("[GAME] gameRuntime.chapters는 최소 2장 이상의 배열이 필요합니다.")
        else:
            for idx, ch in enumerate(chapters):
                if not isinstance(ch, dict):
                    errors.append(f"[GAME] chapters[{idx}]는 객체(dict)여야 합니다. (현재: {type_name(ch)})")
                    continue
                if not is_nonempty_str(ch.get("playGoal")) or not is_nonempty_str(ch.get("narrativeGoal")):
                    errors.append(f"[GAME] chapters[{idx}]에 playGoal 또는 narrativeGoal이 누락되었습니다.")
        if not isinstance(endings, list) or len(endings) < 2:
            errors.append("[GAME] gameRuntime.endings는 최소 2개 이상의 배열이 필요합니다.")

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

    if exit_code == 0:
        print("※ 참고: 자동 검증 통과는 구조·스포일러·참조 무결성 확인이며, 실제 독립 서사 검수(맛·연출)와 창작자 게이트 승인을 대신하지 않습니다.")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
