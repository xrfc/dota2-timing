"""Synthetic timing boundaries and cross-checks of published clock aggregates."""

import json
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

import pytest
from test_wave_stops import scene

from dota_items.data import whole_wave_review as wave
from dota_items.data.wave import forecast as wave_forecast
from dota_items.data.wave import history as wave_history
from dota_items.workflow import wave_geometry as flow


def test_timeout_is_not_contact_and_unknown_followups_never_enter_timing_errors():
    contact = scene(555, 96)
    timeout = scene(555, 99)
    saved = deepcopy(contact)
    at_deadline = wave_history.summarize_clocks(iter([contact]))
    assert contact == saved
    assert at_deadline["counts"]["contact_at_deadline"]["observed"] == 1
    pair = at_deadline["comparable"]
    assert pair["cases"] == pair["matches"] == 1
    assert pair["errors_seconds"]["stop"]["signed_mean"] == 29
    assert pair["observed_mean"] == 20
    assert pair["step_added_mean"] + pair["wait_added_mean"] + pair["errors_seconds"]["free"][
        "signed_mean"
    ] == pytest.approx(29)
    assert at_deadline["later_than_grid"] == pair
    expires = wave_history.summarize_clocks([timeout])
    assert expires["counts"]["deadline_without_contact"]["observed"] == 1
    assert expires["comparable"] == {"cases": 0, "matches": 0}
    for trial in [contact, timeout]:
        before, after, _ = trial
        after["meeting"] = None
        after["checks"][0] = wave._check(before["claims"][0], None, "")
        unknown = wave_history.summarize_clocks([trial])
        assert not unknown["comparable"]["cases"]
        assert sum(r["unconfirmed"] for r in unknown["counts"].values()) == 1


@pytest.mark.parametrize("invalid", [None, True, -1, 0, 49, "1", float("nan")])
def test_clock_binds_free_time_to_initial_separation(invalid):
    row = scene(555, 96)
    row[2]["features"]["mechanism"]["mechanism_free_eta"] = invalid
    with pytest.raises(ValueError):
        wave_history.summarize_clocks([row])


def test_change_in_absolute_error_is_paired_before_averaging_by_match():
    # One match with two delays that help, one with a delay that hurts.
    clock = wave_history._Clock
    rows = [clock(1, 9.8, 10, 13, 15, False, 0)] * 2 + [clock(2, 9.8, 10, 14, 10, False, 0)]
    values = wave_history._timing_pair(rows)
    assert values == wave_history._timing_pair(list(reversed(rows)))
    by = values["absolute_change_from_grid"]
    assert by["by_case"]["smaller"] == 2
    assert by["by_case"]["mean_change"] == pytest.approx(-2 / 3)
    assert by["by_match"]["mean_change"] == 0.5
    assert by["by_match"]["larger"] == by["by_match"]["smaller"] == 1


def test_unverified_stop_report_stops_the_clock_check(monkeypatch):
    monkeypatch.setattr(flow, "_replay", lambda workers: ({}, [scene(555, 96)]))
    monkeypatch.setattr(flow, "_verified_history", lambda report: {})
    monkeypatch.setattr(flow, "verify", lambda *a: {"sha256": "0" * 64})
    monkeypatch.setattr(wave_history, "summarize_clocks", lambda _: pytest.fail("unchecked"))
    with pytest.raises(ValueError, match="Original stop"):
        flow.clocks()


def test_unmixed_public_summary_agrees_with_all_denominators():
    reports = Path(__file__).resolve().parents[1] / "docs/acceptance"
    result = json.loads((reports / "wave-clocks-003.json").read_bytes())
    assert (
        sha256((reports / "wave-stops-003.json").read_bytes()).hexdigest() == result["stops_sha256"]
    )
    assert result["matches"] == 140 and result["real_fits"] == 0
    counts = result["counts"]
    assert sum(c["observed"] for c in counts.values()) == 2268
    assert sum(c["unconfirmed"] for c in counts.values()) == 459
    assert counts["deadline_without_contact"]["observed"] == 40
    assert counts["deadline_without_contact"]["unconfirmed"] == 7
    assert counts["contact_at_deadline"]["observed"] == 1
    for c in counts.values():
        assert sum(c["waits_at_horizon"].values()) == c["observed"] + c["unconfirmed"]
    paired = result["comparable"]
    assert (
        paired["cases"]
        == 2228
        == result["later_than_grid"]["cases"] + result["same_as_grid"]["cases"]
    )
    assert sum(paired["predicted_contact"].values()) == 2228
    errors = paired["errors_seconds"]
    assert errors["free"]["signed_mean"] + paired["step_added_mean"] + paired[
        "wait_added_mean"
    ] == pytest.approx(errors["stop"]["signed_mean"])
    for level, key in (("by_case", "absolute_mean"), ("by_match", "match_mean_absolute")):
        change = paired["absolute_change_from_grid"][level]
        assert change["mean_change"] == pytest.approx(errors["stop"][key] - errors["grid"][key])
        assert (
            change["smaller"] + change["unchanged"] + change["larger"]
            == paired["cases" if level == "by_case" else "matches"]
        )


def test_deadline_contact_agrees_with_first_contact_and_timeout():
    # Changing a, b independently includes a start beyond the opposite barrier.
    waits = [None, 0, 47.49, 47.5, 47.99, 48, 48.49, 48.5, 48.99, 49]
    for a in (-100, 0, 0.125, 325, 325.125, 480, 6590, 16000):
        for gap in (480.125, 805, 805.125, 13180, 15580):
            b = gap - a
            for own in waits:
                for foe in waits:
                    _, eta, censored = wave_forecast._propagate(-a, b, 0, own, foe)
                    args = (a, b, own, foe)
                    assert wave_history._deadline_contact(*args, 48.5) is (eta < 49)
                    assert wave_history._deadline_contact(*args, 49) is (not censored)
                    if eta == 49:
                        assert min(own, foe) >= 47.5 and max(own, foe) >= 48
                    if censored:
                        assert min(own, foe) >= 48 and max(own, foe) >= 48.5


@pytest.mark.parametrize(
    ("own", "foe", "contact_by_49"),
    [(47.5, 48.5, True), (48, 48, True), (48, 49, False), (48.5, 48.5, False)],
)
def test_deadline_wait_bounds_are_sharp(own, foe, contact_by_49):
    args = (6590, 6590, own, foe)
    assert not wave_history._deadline_contact(*args, 48.5)
    assert wave_history._deadline_contact(*args, 49) is contact_by_49


def test_released_steps_are_necessary_but_not_sufficient():
    # Two half-steps released. With an initial room of 325, the remaining
    # gap is EXACTLY 480. An eighth of a unit more means no contact.
    assert wave_history._deadline_contact(325, 6590, 48, 49, 49)
    assert not wave_history._deadline_contact(325.125, 6590, 48, 49, 49)


@pytest.mark.parametrize("seconds", [48.5, 49])
def test_one_free_side_must_suffice_for_the_deadline_shortcut(seconds):
    # No opposing wait, the other side remains at its barrier. Outside
    # the bound the shortcut would falsely claim contact by this step.
    limit = seconds * 325
    assert wave_history._deadline_contact(limit, 480, 49, None, seconds)
    assert wave_forecast._propagate(-limit, 480, 0, 49, None)[1:] == (seconds, 0)
    _, eta, censored = wave_forecast._propagate(-limit - 0.125, 480, 0, 49, None)
    assert censored or eta > seconds
    with pytest.raises(ValueError):
        wave_history._deadline_contact(limit + 0.125, 480, 49, None, seconds)


@pytest.mark.parametrize(
    "args",
    [
        (0, 480, 49, 49, 49),
        (6590, 6590, 49, 49, 48),
        (6590, 6590, 49, 49, 48.75),
        (6590, 6590, -0.5, 49, 49),
        (6590, 6590, 49, 49.5, 49),
        (6590, 6590, False, None, 49),
        (6590, float("nan"), 49, 49, 49),
    ],
)
def test_invalid_deadline_inputs(args):
    with pytest.raises(ValueError):
        wave_history._deadline_contact(*args)
