from types import SimpleNamespace

import pytest

from dota_items.sources import carry_heroes


class Entity:
    def __init__(self, index, serial=1, fields=None):
        self.index = index
        self.serial = serial
        self.fields = fields or {}

    def get(self, key):
        return self.fields.get(key)

    def get_index(self):
        return self.index

    def get_serial(self):
        return self.serial


def test_controller_requires_same_human_account_slot_identity_team_and_unique_assignment():
    h = Entity(60, fields={"m_iPlayerID": 18, "m_iTeamNum": 3})
    c = Entity(7, fields={"m_nPlayerID": 18, "m_iTeamNum": 3, "m_steamID": 123})
    p = Entity(
        99,
        fields={
            "m_vecPlayerData.0009.m_iPlayerSteamID": 123,
            "m_vecPlayerData.0009.m_bIsBot": False,
        },
    )
    binding = carry_heroes._controller_binding
    assert binding(h, p, 9, [c]) == (c, True)
    assert binding(h, p, 9, [c, c]) == (None, None)
    c.fields["m_nPlayerID"] = 9
    assert binding(h, p, 9, [c]) == (c, None)
    p.fields["m_vecPlayerData.0009.m_bIsBot"] = True
    assert binding(h, p, 9, [c]) == (c, False)


def test_visibility_requires_correct_team_word_and_entity_bit():
    h = Entity(77)
    left = Entity(3, fields={"m_bNPCVisibleState.0001": 1 << 13})
    right = Entity(4, fields={"m_bNPCVisibleState.0001": 1 << 14})
    assert carry_heroes._visibility(h, {2: left, 3: right}) == ([2], [])
    assert carry_heroes._visibility(h, {2: left, 3: None}) == ([2], [3])
    assert carry_heroes._counter(None, 0, "m_iDenyCount") is None


def test_role_uses_only_past_presence_and_two_last_hit_margin(monkeypatch):
    state = {"leader": 5, "second": 4, "xy": [3001, 0]}

    def team(_parser):
        return [
            {"id": name, "xy": list(state["xy"]), "team": t, "human": human, "lh": lh}
            for name, t, human, lh in (
                ("carry", 2, True, state["leader"]),
                ("support", 2, True, state["second"]),
                ("bot", 2, False, 40),
                ("other", 3, True, 20),
            )
        ]

    monkeypatch.setattr(carry_heroes, "_heroes", team)
    tracker = carry_heroes.HeroTracker(SimpleNamespace())
    for raw in range(0, 8 * 30, 2):
        tracker.sample(raw + 700, raw)
    assert len(tracker.finish()) == 40
    previous = tracker.finish()[-1]
    assert previous["heroes"][0]["safe_side_observations"] == 8
    assert all(h["carry"] is None for h in previous["heroes"])
    state["leader"] += 1
    tracker.sample(940, 240)
    assert [h["carry"] for h in tracker.finish()[-1]["heroes"]] == [True, False, None, None]
    assert previous["heroes"][0]["carry"] is None  # No future counter used in the prior frame.
    tracker.sample(941, 240)
    assert len(tracker.finish()) == 41
    state["xy"] = [0, 0]
    tracker.sample(1700, 1200)
    assert all(h["carry"] is None for h in tracker.finish()[-1]["heroes"])
    with pytest.raises(ValueError, match="backwards"):
        tracker.sample(1701, 1199)


def test_dire_safe_side_is_negative_diagonal(monkeypatch):
    def team(_parser):
        return [
            dict(id=str(i), team=3, xy=[-4000, 0], lh=lh, human=True) for i, lh in enumerate([0, 6])
        ]

    monkeypatch.setattr(carry_heroes, "_heroes", team)
    tracker = carry_heroes.HeroTracker(SimpleNamespace())
    for raw in range(0, 240, 30):
        tracker.sample(raw, raw)
    assert [h["carry"] for h in tracker.finish()[-1]["heroes"]] == [False, True]
