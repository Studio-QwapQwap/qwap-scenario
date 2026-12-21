#!/usr/bin/env python3
"""
sim_lab/sandbox.py — Isolated Training Sandbox
Executes single-player, multi-player, batch, and counterfactual-branching simulations
completely in-memory, isolated from any live production save files or player profiles.
Also exports SFT/DPO-ready JSONL trace logs for future small-model (SLM) training.
"""

from __future__ import annotations

import copy
import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT_DIR / "scripts"))

from runtime_engine import ScenarioRuntime
from standalone_runner import StandaloneRunner
from virtual_players import VirtualPlayer


class TrainingSandbox:
    """Physically isolated, deterministic simulation runner for Zero-LLM & Hybrid evaluation."""

    def __init__(self, knowledge_pkg: dict[str, Any] | None = None) -> None:
        self.knowledge_pkg = copy.deepcopy(knowledge_pkg) if isinstance(knowledge_pkg, dict) else None

    def run_session(
        self,
        scenario: dict[str, Any],
        player: VirtualPlayer,
        *,
        max_turns: int = 14,
        capture_checkpoints: bool = False,
    ) -> dict[str, Any]:
        """Run one complete isolated single-player simulation and return full trace + timings."""
        t0 = time.perf_counter()
        rt = ScenarioRuntime(
            copy.deepcopy(scenario),
            rng_seed=f"sim:{scenario.get('id')}:{player.name}:{player.seed}",
        )
        canon_snapshot = copy.deepcopy(rt.scenario.get("canon"))
        runner = StandaloneRunner(rt, learning=None, knowledge_pkg=self.knowledge_pkg)

        turns: list[dict[str, Any]] = []
        checkpoints: list[dict[str, Any]] = []
        exceptions: list[str] = []

        try:
            cur = runner.step({"type": "start", "viewer": player.viewer})
            turns.append({"turn": 0, "action": {"type": "start"}, "result": cur, "archetype": player.active_archetype})

            for step_i in range(1, max_turns + 1):
                if cur.get("isFinished"):
                    break
                if capture_checkpoints:
                    checkpoints.append({"beforeTurn": step_i, "state": rt.export_state()})
                act = player.decide_action(cur.get("availableActions", []), rt.scenario, step_i)
                cur = runner.step(act)
                player.observe_result(cur)
                turns.append(
                    {
                        "turn": step_i,
                        "action": act,
                        "result": cur,
                        "archetype": player.active_archetype,
                    }
                )
        except Exception as exc:
            exceptions.append(f"{type(exc).__name__}: {exc}")

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return {
            "scenarioId": scenario.get("id"),
            "genreModule": scenario.get("genreModule"),
            "tone": runner.tone,
            "split": (scenario.get("simMeta") or {}).get("split", "unknown"),
            "family": (scenario.get("simMeta") or {}).get("family", scenario.get("genreModule")),
            "playerName": player.name,
            "playerArchetype": player.archetype,
            "pinnedRuleVersion": rt.state.get("pinnedRuleVersion"),
            "completed": bool(turns and turns[-1]["result"].get("isFinished")),
            "turnCount": len(turns),
            "elapsedMs": elapsed_ms,
            "canonIntact": rt.scenario.get("canon") == canon_snapshot,
            "exceptions": exceptions,
            "finalState": rt.export_state(),
            "turns": turns,
            "checkpoints": checkpoints,
        }

    def run_multiplayer_session(
        self,
        scenario: dict[str, Any],
        players: list[VirtualPlayer],
        *,
        max_rounds: int = 6,
    ) -> dict[str, Any]:
        """Run a shared isolated session with multiple virtual players taking turns with per-viewer firewalls."""
        t0 = time.perf_counter()
        mp_seed = "-".join(str(p.seed) for p in players)
        rt = ScenarioRuntime(
            copy.deepcopy(scenario),
            rng_seed=f"sim-mp:{scenario.get('id')}:{mp_seed}",
        )
        canon_snapshot = copy.deepcopy(rt.scenario.get("canon"))
        runner = StandaloneRunner(rt, learning=None, knowledge_pkg=self.knowledge_pkg)

        turns: list[dict[str, Any]] = []
        exceptions: list[str] = []
        try:
            cur = runner.step({"type": "start", "viewer": players[0].viewer})
            turns.append({"turn": 0, "player": players[0].name, "action": {"type": "start"}, "result": cur})
            step_num = 0
            for _ in range(max_rounds):
                for pl in players:
                    if cur.get("isFinished"):
                        break
                    step_num += 1
                    avail = runner.available_actions(viewer=pl.viewer)
                    act = pl.decide_action(avail, rt.scenario, step_num)
                    cur = runner.step(act)
                    pl.observe_result(cur)
                    turns.append(
                        {
                            "turn": step_num,
                            "player": pl.name,
                            "archetype": pl.active_archetype,
                            "viewer": pl.viewer,
                            "action": act,
                            "result": cur,
                        }
                    )
                if cur.get("isFinished"):
                    break
        except Exception as exc:
            exceptions.append(f"{type(exc).__name__}: {exc}")

        return {
            "scenarioId": scenario.get("id"),
            "genreModule": scenario.get("genreModule"),
            "tone": runner.tone,
            "multiplayer": True,
            "playerCount": len(players),
            "completed": bool(turns and turns[-1]["result"].get("isFinished")),
            "turnCount": len(turns),
            "elapsedMs": round((time.perf_counter() - t0) * 1000.0, 2),
            "canonIntact": rt.scenario.get("canon") == canon_snapshot,
            "exceptions": exceptions,
            "finalState": rt.export_state(),
            "turns": turns,
        }

    def run_counterfactual(
        self,
        scenario: dict[str, Any],
        checkpoint_state: dict[str, Any],
        branch_actions: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Replay the exact same checkpoint state under different actions or forced dice outcomes."""
        branches: list[dict[str, Any]] = []
        for idx, act in enumerate(branch_actions):
            rt = ScenarioRuntime(copy.deepcopy(scenario), state=copy.deepcopy(checkpoint_state))
            runner = StandaloneRunner(rt, learning=None, knowledge_pkg=self.knowledge_pkg)
            res = runner.step(copy.deepcopy(act))
            branches.append(
                {
                    "branchIndex": idx,
                    "action": act,
                    "result": res,
                    "resultingState": rt.export_state(),
                }
            )
        return branches

    def run_batch(
        self,
        scenarios: list[dict[str, Any]],
        players: list[VirtualPlayer],
        *,
        max_runs: int = 100,
        max_turns_per_run: int = 14,
        max_wall_seconds: float = 30.0,
    ) -> list[dict[str, Any]]:
        """Execute reproducible batch simulations with hard run-count and wall-time caps."""
        t_start = time.perf_counter()
        traces: list[dict[str, Any]] = []
        run_idx = 0
        for sc in scenarios:
            for pl in players:
                if run_idx >= max_runs:
                    return traces
                if (time.perf_counter() - t_start) >= max_wall_seconds:
                    return traces
                # Clone fresh seeded player per run for reproducibility
                pl_copy = VirtualPlayer(
                    pl.name,
                    pl.archetype,
                    weights=dict(pl.weights),
                    shift_after_misses=pl.shift_after_misses,
                    seed=1000 + run_idx * 17,
                    use_test_vocab=pl.use_test_vocab,
                    viewer=pl.viewer,
                )
                traces.append(self.run_session(sc, pl_copy, max_turns=max_turns_per_run))
                run_idx += 1
        return traces

    @staticmethod
    def export_slm_jsonl(traces: list[dict[str, Any]], out_path: str | Path) -> int:
        """Export anonymized, spoiler-safe turn tuples to JSONL for future SFT/DPO small-model training."""
        out = Path(out_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        count = 0
        with out.open("w", encoding="utf-8") as fh:
            for tr in traces:
                for t in tr.get("turns", []):
                    res = t.get("result", {})
                    if not (res.get("guard") or {}).get("ok", True):
                        continue  # Never export spoiler/meta-leaking outputs to training data!
                    record = {
                        "scenarioId": tr.get("scenarioId"),
                        "genre": tr.get("genreModule"),
                        "tone": tr.get("tone"),
                        "split": tr.get("split"),
                        "archetype": t.get("archetype"),
                        "action": t.get("action"),
                        "resolutionSource": res.get("resolutionSource"),
                        "detectedIntent": res.get("detectedIntent"),
                        "narration": res.get("narration"),
                        "diceRoll": res.get("diceRoll"),
                        "guardPassed": True,
                    }
                    fh.write(json.dumps(record, ensure_ascii=False) + "\n")
                    count += 1
        return count
