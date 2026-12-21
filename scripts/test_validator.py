#!/usr/bin/env python3
"""Regression & QA tests for validate_scenario.py covering all examples, spoiler/meta leaks,
structured canon visibility, self-relationships, runtimeConfig, and null inputs."""

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent))
from validate_scenario import validate_scenario

EXAMPLES = Path(__file__).parent.parent / "examples"


def load(name: str) -> dict:
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


def test_all_valid_examples_pass():
    for fname in [
        "game_sample.json",
        "trpg_sample.json",
        "trpg_submerged4.json",
        "mm_sample.json",
        "mm_musicbox_sample.json",
        "comedy_fantasy_bakery.json",
        "slice_of_life_cafe.json",
    ]:
        errs, warns = validate_scenario(load(fname))
        assert not errs, f"{fname} should pass, got errors: {errs}"
        assert not warns, f"{fname} should have 0 warnings, got: {warns}"


def test_player_public_timeline_and_spacing_spoiler_caught():
    d = load("game_sample.json")
    d["timeline"][0]["event"] += " 사실 이곳은 관측   수조이다."
    errs, _ = validate_scenario(d)
    assert any("timeline[0]" in e and "관측 수조" in e for e in errs), f"Missed timeline spoiler: {errs}"


def test_nonexistent_payoff_scene_caught():
    d = load("trpg_sample.json")
    d["foreshadowing"][0]["payoffScene"] = "99장 · 존재하지 않는 장면"
    errs, _ = validate_scenario(d)
    assert any("payoffScene" in e and "99장" in e for e in errs), f"Missed nonexistent payoffScene: {errs}"


def test_scene_desc_roles_intro_and_alibi_leaks_caught():
    t = load("trpg_submerged4.json")
    t["talemoaRuntime"]["scenes"][0]["desc"] += " 여기서 괴이 법칙을 실험한다."
    t["talemoaRuntime"]["roles"][0]["desc"] += " 세력 구도를 파악함"
    errs_t, _ = validate_scenario(t)
    assert any("scenes[0].desc" in e and "메타 용어" in e for e in errs_t), errs_t
    assert any("roles[0].desc" in e and "메타 용어" in e for e in errs_t), errs_t

    m = load("mm_musicbox_sample.json")
    m["talemoaRuntime"]["suspects"][0]["alibi"] += " 사실 5분 늦춰 조작했다."
    errs_m, _ = validate_scenario(m)
    assert any("suspects[0].alibi" in e and "5분 늦춰" in e for e in errs_m), errs_m


def test_structured_canon_and_self_relationship_checks():
    d = load("game_sample.json")
    d["canon"] = [
        {"fact": "에텔리아는 매일 07:00 인공 태양이 뜬다.", "visibility": "player_public"},
        {"fact": "에텔리아는 사실 관측 수조이다.", "visibility": "player_public"},
        {"fact": "종소리는 기억을 지운다.", "visibility": "gm_only"},
    ]
    d["characterMemories"][0]["relationships"].append(
        {"targetId": "char-protag", "stage": "신뢰", "lastEventId": "ev-d1-01", "toneNote": "self"}
    )
    errs, _ = validate_scenario(d)
    assert any("canon[1]" in e and "관측 수조" in e for e in errs), errs
    assert any("자기 자신" in e for e in errs), errs


def test_runtime_config_and_genre_fit_validation():
    d = load("game_sample.json")
    d["reviewStatus"]["genreFitPassed"] = False
    d["runtimeConfig"] = {"doomClockMax": 0, "realtimeModes": ["invalid_mode"]}
    errs, _ = validate_scenario(d)
    assert any("genreFitPassed" in e for e in errs), errs
    assert any("doomClockMax" in e for e in errs), errs
    assert any("invalid_mode" in e for e in errs), errs


def test_null_entries_do_not_crash():
    errs, _ = validate_scenario(None)
    assert any("[ROOT]" in e for e in errs)

    d = load("trpg_sample.json")
    d["timeline"].append(None)
    d["reviewStatus"] = None
    d["characterMemories"].append(None)
    d["foreshadowing"].append(None)
    errs, _ = validate_scenario(d)
    assert any("timeline[2]" in e for e in errs), errs
    assert any("[REVIEW]" in e for e in errs), errs
    assert any("characterMemories[2]" in e for e in errs), errs
    assert any("foreshadowing[1]" in e for e in errs), errs


if __name__ == "__main__":
    test_all_valid_examples_pass()
    test_player_public_timeline_and_spacing_spoiler_caught()
    test_nonexistent_payoff_scene_caught()
    test_scene_desc_roles_intro_and_alibi_leaks_caught()
    test_structured_canon_and_self_relationship_checks()
    test_runtime_config_and_genre_fit_validation()
    test_null_entries_do_not_crash()
    print("ALL VALIDATOR REGRESSION TESTS PASSED (7/7)")
