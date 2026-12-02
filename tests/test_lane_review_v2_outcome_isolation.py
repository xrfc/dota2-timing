"""Paired synthetic replays exercise the real B5 selection and report builder.

Provenance is isolated here (covered by the input-preflight tests), but projection,
case selection, decision evidence, action assessment and publication are real.
The pair has identical observations through the full six-second action window;
only a later death and its corresponding life-state rows differ.
"""

import importlib
import json
import sys
from copy import deepcopy
from functools import lru_cache
from pathlib import Path

import pytest
from test_replay_review_input import combat, frame, parsed, visibility

ROOT = Path(__file__).resolve().parents[1]
MID = 9081264566
DEATH_SECOND = 915
DURATION = 930


class SyntheticInput:
    def __init__(self, *, dies):
        self.parsed = parsed(DURATION)
        self.parsed["match_id"] = MID
        channels = self.parsed["context"]["channels"]
        channels["wards"] = []
        channels["hero_visibility_events"] = [visibility(890)]
        channels["combat_log"] = [
            combat(second, "DEATH", target_name=unit)
            for second in (901, 903)
            for unit in ("npc_dota_creep_badguys_melee", "npc_dota_neutral_kobold")
        ]
        if dies:
            channels["combat_log"].append(
                combat(DEATH_SECOND, "DEATH", attacker_name="hero5", target_name="hero0")
            )
        self.state = [frame(second) for second in range(DURATION + 1)]
        for row in self.state:
            for hero in row["heroes"]:
                hero.update(
                    items={},
                    abilities=[],
                    hp=1000,
                    max_hp=1000,
                    mana=500,
                    move_speed=300,
                    unit_state_raw=0,
                )
                if dies and row["t"] >= DEATH_SECOND and hero["hero"] == "hero0":
                    hero.update(life_state=2, hp=0)
        self.extras = [
            {"t": second, "creeps": [[3, 22384, 10384]], "watchers": []}
            for second in range(DURATION + 1)
        ]

    def metadata(self):
        return {"match_id": MID, "patch": 60, "start_time": 1794102760}

    def receipt(self):
        return {
            "schema": "replay-consumer-input/1",
            "reference": {"match_id": MID, "patch": "7.41f"},
            "training_allowed": False,
        }

    def normalized(self):
        return deepcopy(self.parsed)

    def rows(self, role):
        return iter(deepcopy(self.state if role == "state" else self.extras))

    def verify(self):
        return self.receipt()


@pytest.mark.parametrize("mode,second", [("lane", 901), ("wave", 900), ("jungle", 901)])
def test_later_death_changes_only_the_outcome_partition(tmp_path, monkeypatch, mode, second):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    review = importlib.import_module("lane_decision_review_v2")
    alive, dead = SyntheticInput(dies=False), SyntheticInput(dies=True)
    # Both the decision-time observations and the complete actual action are fixed.
    assert alive.state[: second + 7] == dead.state[: second + 7]
    assert alive.extras == dead.extras
    assert alive.parsed["players"] == dead.parsed["players"]
    alive_channels = alive.parsed["context"]["channels"]
    dead_channels = dead.parsed["context"]["channels"]
    assert alive_channels["combat_log"] == dead_channels["combat_log"][:-1]
    assert alive_channels["hero_visibility_events"] == dead_channels["hero_visibility_events"]

    # Supply a synthetic flat map while retaining the real visibility calculations.
    terrain = review.Terrain([[0] * 327 for _ in range(327)], [])
    monkeypatch.setattr(review, "terrain_map", lambda: terrain)
    # A fixture-local cache avoids contaminating the process-wide real-map cache.
    monkeypatch.setattr(
        review, "source_cells", lru_cache(maxsize=128)(review.source_cells.__wrapped__)
    )
    background = tmp_path / "synthetic-map.jpg"
    background.write_bytes(b"synthetic static map")
    monkeypatch.setattr(review, "MAP", background)
    monkeypatch.setattr(review, "names", lambda: {"hero0": "Synthetic carry"})
    producer = {"schema": "synthetic-producer/1"}
    monkeypatch.setattr(review, "current_producer", lambda compat: producer)
    monkeypatch.setattr(review, "consumer_identity", lambda: {"schema": "synthetic-consumer/1"})

    generated = []
    for label, source in (("alive", alive), ("dead", dead)):
        folder = tmp_path / label
        monkeypatch.setattr(
            review, "open_review_sources", lambda *args, source=source: ({MID: source}, producer)
        )
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "lane_decision_review_v2.py",
                "--bundle-reference",
                "synthetic-reference.json",
                "--matches",
                str(MID),
                "--mode",
                mode,
                "--out",
                str(folder),
            ],
        )
        review.main()
        generated.append(folder)

    alive_report, dead_report = generated
    # This compares the actual published IDs, selection, all evidence and prompts.
    assert (alive_report / "cases.json").read_bytes() == (dead_report / "cases.json").read_bytes()
    packet = json.loads((alive_report / "cases.json").read_text())
    assert len(packet["cases"]) == 1
    case = packet["cases"][0]
    key = f"{'' if mode == 'lane' else mode + '-'}{MID}-hero0-{second}"
    assert (case["id"], case["t"], case["hero"]) == (key, second, "hero0")
    assert max(row["t"] for row in case["history"]) == second
    assert case["farm_value"]["summary"] and case["catch"]["summary"]
    for partition in ("actions", "outcomes"):
        assert [path.name for path in (alive_report / partition).iterdir()] == [f"{key}.json"]
        assert [path.name for path in (dead_report / partition).iterdir()] == [f"{key}.json"]

    action_path = Path("actions") / f"{key}.json"
    assert (alive_report / action_path).read_bytes() == (dead_report / action_path).read_bytes()
    action = json.loads((alive_report / action_path).read_text())
    assert action["reason"] and action["detail"]
    if mode != "jungle":
        assert action["action"] == "farm"

    outcome_path = Path("outcomes") / f"{key}.json"
    survived = json.loads((alive_report / outcome_path).read_text())
    died = json.loads((dead_report / outcome_path).read_text())
    assert survived["complete"] is True
    assert survived["death_seconds"] == []
    assert died["death_seconds"] == [DEATH_SECOND]
    assert survived | {"death_seconds": [DEATH_SECOND]} == died
