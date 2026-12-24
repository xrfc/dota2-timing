"""Synthetic end-to-end checks for the two-pass lane packet adapters."""

from copy import deepcopy

import pytest
from test_lane_forecast import decision, followup, seal
from test_whole_wave_review import original

from dota_items.data import whole_wave_review as wave
from dota_items.data.wave import forecast as wave_forecast
from dota_items.workflow.lane_forecast_cases import (
    blind_knife,
    blind_wave,
    reveal_knife,
    reveal_wave,
)


def publication(views):
    cases = {}
    for team in (2, 3):
        for before in wave.freeze_match(1, team, views[team]):
            after = wave.grade_wave(before, views[team], views[5 - team])
            cases[before["id"]] = before, {**after, "before_sha256": before["fingerprint"]}
    return cases


def test_knife_packet_contains_only_decision_information():
    before = seal(decision())
    packet = blind_knife(before)
    assert set(packet) == {"id", "match", "team", "t", "features", "guesses"}
    assert (packet["id"], packet["match"], packet["team"], packet["t"]) == (
        "100-2-125",
        100,
        2,
        125,
    )
    assert packet["guesses"]["partner_alive"] == {"mechanism": 1}
    labels = reveal_knife(before, followup(before))
    assert labels["partner_alive"] == {"expected": 0, "observed": 1, "reason": None, "flags": []}


def test_each_visible_prefix_and_full_historical_inventory(monkeypatch):
    views = {2: original(), 3: original()}
    views[2][70]["creeps"] = []
    cases = publication(views)
    called = []
    predict = wave_forecast.predict

    def verify(before, frames):
        assert before["team"] == 2
        assert len(frames) == 30
        for t, frame in enumerate(frames, start=before["t"] - 29):
            assert frame is views[2][t]
        called.append(before["id"])
        return predict(before, frames)

    monkeypatch.setattr(wave_forecast, "predict", verify)
    # Deliberately omit even the second slot to detect premature outcome access.
    frozen = {key: [row[0]] for key, row in cases.items()}
    packets, stats = blind_wave(1, views, frozen)
    assert called == ["1-2-40"]
    assert stats == {"considered": 36, "eligible": 1, "no_actor": 34, "no_front": 1}
    assert "oracle" not in packets[0]["guesses"]["access"]
    assert packets[0]["before"] == frozen["1-2-40"][0]
    with pytest.raises(ValueError, match="historical freeze"):
        blind_wave(1, views, {})
    with pytest.raises(ValueError, match="inventory"):
        blind_wave(1, views, {**frozen, "1-3-40": (None, None)})
    frozen["1-2-40"][0]["actor_lh"] += 1
    with pytest.raises(ValueError, match="historical freeze"):
        blind_wave(1, views, frozen)


@pytest.mark.parametrize("dx,code", ((0, 0), (1500, 1), (-1500, 2)))
def test_true_meeting_is_only_used_after_freeze(dx, code):
    views = {2: original(), 3: original()}
    blind, _ = blind_wave(1, views)
    for frame in views[2][52:]:
        for creep in frame["creeps"][2:]:
            creep["x"] += dx
    packets, _ = blind_wave(1, views)
    assert packets[0] == blind[0]
    snapshot = deepcopy(packets)
    result = reveal_wave(1, views, packets, None, publication(views))
    assert packets == snapshot
    meeting = result["1-2-40"]["meeting"]
    assert meeting == {"expected": 0, "observed": code, "flags": [], "reason": None}
    access = result["1-2-40"]["access"]
    assert access["expected"] == 1 and access["observed"] == int(dx == 0)
    assert access["oracle"] == {"static": int(dx == 0), "reach": 1}
    assert access["complete"] and access["window_seconds"] == 12
    assert result["1-2-70"]["access"]["oracle"] is None


def test_opposing_source_and_deaths_cannot_change_predecision_guesses():
    views = {2: original(), 3: original()}
    views[2][60]["heroes"] = []
    packets, _ = blind_wave(1, views)
    result = reveal_wave(1, views, packets, {(60, "core")})["1-2-40"]["access"]
    assert result["flags"] == ["actor_dead"]
    assert result["observed"] == 1 and result["reason"] is None
    views[3][30]["creeps"] = []
    assert blind_wave(1, views)[0] == packets
    result = reveal_wave(1, views, packets, None)["1-2-40"]
    assert result["meeting"]["reason"] == "enemy_cohort_unverified"
    assert result["access"]["observed"] is None and result["access"]["oracle"] is None


def test_reveal_rejects_missing_duplicated_or_changed_records():
    views = {2: original(), 3: original()}
    cases = publication(views)
    packets, _ = blind_wave(1, views)
    for wrong in (packets[:-1], [packets[0], packets[0]]):
        with pytest.raises(ValueError, match="blind predictions"):
            reveal_wave(1, views, wrong, None)
    cases["1-2-40"][1]["before_sha256"] = "wrong"
    with pytest.raises(ValueError, match="historical follow-up"):
        reveal_wave(1, views, packets, None, cases)
    packets[0]["geometry"]["actor"]["x"] += 1
    with pytest.raises(ValueError, match="blind predictions"):
        reveal_wave(1, views, packets, None)
