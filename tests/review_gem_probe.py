"""Probe v2's private Gem interfaces in a fresh process using two synthetic seconds."""

import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import gem
from gem import parser
from gem.extractors import _snapshots, players

from dota_items.sources.gem_capture_v3_review_v2 import capture_state_v3


class Entity(dict):
    def _resolve_fields(self, plan):
        return plan.names

    _get_uint32_resolved = dict.get
    _get_float32_resolved = dict.get

    def get_class_name(self):
        return self["class"]

    def get_index(self):
        return self["index"]


resource = Entity(
    {
        "m_vecPlayerTeamData.0011.m_hSelectedHero": 17,
        "m_vecPlayerTeamData.0011.m_iRespawnSeconds": 8,
    }
)


class Slots(players.PlayerExtractor):
    def __init__(self):
        super().__init__()
        self._controllers[2] = Entity(m_hAssignedHero=21)
        self._resource_index_by_id[7] = 11
        self._player_team_slot[7] = 4
        self._player_resource = resource


class Ticks(parser.ReplayParser):
    def __init__(self, source):
        assert source == "synthetic"
        super().__init__(b"")

    def on_tick_start(self, callback):
        super().on_tick_start(callback)
        self.sample = callback

    def parse(self):
        # The real extractor registers before the entity manager is available.
        hero = Entity(
            {
                "class": "CDOTA_Unit_Hero_Fixture",
                "index": 17,
                "m_iTeamNum": 3,
                "CBodyComponent.m_cellX": 130,
                "CBodyComponent.m_cellY": 122,
                "CBodyComponent.m_vecX": 12.7,
                "CBodyComponent.m_vecY": 4.1,
            }
        )
        handles = {17: hero, 21: Entity({"class": "CDOTA_Unit_Courier"})}
        entities = {
            "CDOTA_PlayerResource": resource,
            "CDOTA_DataDire": {"m_vecDataTeam.0004.m_iReliableGold": 32},
        }
        self.entity_manager = SimpleNamespace(
            find_by_handle=handles.get, find_by_class_name=entities.get, all_active=lambda: ()
        )

        for tick, second in enumerate((1.2, 1.8, 2.1)):
            if tick == 2:
                del hero["CBodyComponent.m_vecY"]
            self.game_time_s = second
            self.sample(tick)


if __name__ == "__main__":
    package = Path(sys.argv[1]).resolve() / "gem"
    for module in (gem, parser, players, _snapshots):
        assert Path(module.__file__).resolve().is_relative_to(package), module.__file__
    with (
        patch.object(parser, "ReplayParser", Ticks),
        patch.object(players, "PlayerExtractor", Slots),
    ):
        header, rows = capture_state_v3("synthetic")
    assert header["seconds"] == 2 and [row["t"] for row in rows] == [1, 2]
    for row, position in zip(rows, ([16653, 15620], None), strict=True):
        assert [h["player_id"] for h in row["heroes"]] == [7], row["heroes"]
        sample = row["heroes"][0]
        assert sample["team"] == 3
        assert sample["pos"] == position
        assert sample["reliable_gold"] == 32 and sample["respawn_seconds"] == 8
