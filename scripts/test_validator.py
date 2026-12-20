#!/usr/bin/env python3
"""Regression tests for validate_scenario.py covering spoiler leaks, missing scenes, and null inputs."""

import copy
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent))
from validate_scenario import validate_scenario

EXAMPLES = Path(__file__).parent.parent / "examples"


def load(name: str) -> dict:
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


def test_valid_examples_pass():
    for fname in ["game_sample.json", "trpg_sample.json", "mm_sample.json"]:
        errs, _ = validate_scenario(load(fname))
        assert not errs, f"{fname} should pass, got: {errs}"


def test_player_public_timeline_spoiler_caught():
    d = load("game_sample.json")
    d["timeline"][0]["event"] += " 사실 이곳은 관측 수조이다."
    errs, _ = validate_scenario(d)
    assert any("timeline[0]" in e and "관측 수조" in e for e in errs), f"Missed timeline spoiler: {errs}"


def test_nonexistent_payoff_scene_caught():
    d = load("trpg_sample.json")
    d["foreshadowing"][0]["payoffScene"] = "99장 · 존재하지 않는 장면"
    errs, _ = validate_scenario(d)
    assert any("payoffScene" in e and "99장" in e for e in errs), f"Missed nonexistent payoffScene: {errs}"


def test_null_entries_do_not_crash():
    # Root null
    errs, _ = validate_scenario(None)
    assert any("[ROOT]" in e for e in errs)

    # Null in timeline, reviewStatus, characterMemories, foreshadowing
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
    test_valid_examples_pass()
    test_player_public_timeline_spoiler_caught()
    test_nonexistent_payoff_scene_caught()
    test_null_entries_do_not_crash()
    print("ALL REGRESSION TESTS PASSED (4/4)")
