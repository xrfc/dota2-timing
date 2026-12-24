"""Agreement on member identities, unit conventions, and distinct averaging schemes."""

import json
import math
from statistics import median

import pytest
from test_wave_membership import freeze, grade, projected

from dota_items.data import whole_wave_review as wave
from dota_items.data.wave import tracks as axis
from dota_items.data.wave import tracks as members
from dota_items.data.wave import tracks as wave_tracks
from dota_items.workflow import wave_geometry as run


def measured(owner, lane, start, delta):
    x, y = wave.ORIGINS[owner, lane]
    sign = 1 if owner == 2 else -1
    path = {
        t: {
            "k": {
                "team": owner,
                "x": x + sign * (start[0] + t * delta[0]),
                "y": y + sign * (start[1] + t * delta[1]),
            }
        }
        for t in range(11)
    }
    track = wave_tracks.track({owner: path}, owner, lane, "k", 0, 10)
    return axis.measure(owner, lane, path[0]["k"], track)


@pytest.mark.parametrize("lane,owner", [("bot", 2), ("bot", 3), ("top", 3), ("top", 2)])
@pytest.mark.parametrize("delta", [(300, 0), (200, 200), (0, 0), (-325, 0), (100, -100)])
def test_signed_origin_offset_and_axis_convention(lane, owner, delta):
    result = measured(owner, lane, (3, -4), delta)
    length = 10 * math.hypot(*delta)
    d = 10 * sum(delta)
    assert result == pytest.approx(
        {
            "start_axis": -1,
            "axis_displacement": d,
            "sampled_length": length,
            "axis_minus_length": d - length,
            "length_minus_march": length - 3250,
            "endpoint_minus_march": d - 3251,
        },
        abs=1e-8,
    )


def compare(views):
    packet = freeze(views)
    after = grade(views, packet)
    registered = {packet["id"]: (packet["before"], after)}
    rows = []
    totals = list(
        members.compare(views, [packet], registered, members.views_digest(views), axis_rows=rows)
    )
    baseline = wave_tracks.summarize(wave_tracks.trajectories(views, [after]))
    counts = members.summarize_membership(totals, baseline)
    return rows, baseline, counts


def test_owner_members_and_identity_intersection_are_different_pools():
    rows, baseline, counts = compare(projected())
    result = axis.summarize_axis(iter(rows), baseline, counts)
    own = result["bot"]["own"]
    assert own["common"]["members"] == 2
    assert own["complete"]["members"] == 3
    assert own["common"]["member_means"]["endpoint_minus_march"] == pytest.approx(-2075)
    assert own["complete"]["member_means"]["endpoint_minus_march"] == pytest.approx(-2200)
    assert own["complete"]["mean_wave_median_error"] == pytest.approx(-2150)
    assert own["complete"]["mae_wave_median"] == pytest.approx(2150)
    assert result["bot"]["enemy"]["complete"]["members"] == 2
    for empty in (result["bot"]["enemy"]["common"], result["top"]["own"]["complete"]):
        assert empty["waves"] == empty["members"] == 0
        assert empty["mae_wave_median"] is empty["mean_wave_median_error"] is None
        assert all(v is None for v in empty["member_means"].values())


def test_missing_owner_frame_has_no_imputed_terms():
    views = projected()
    views[3][36]["creeps"].pop()
    rows, baseline, counts = compare(views)
    result = axis.summarize_axis(rows, baseline, counts)["bot"]["enemy"]
    assert result["complete"]["members"] == 1
    assert result["complete"]["member_means"]["sampled_length"] == pytest.approx(1000)


def test_median_of_sums_is_not_sum_of_medians():
    # Signed origin offset, difference in axes and length account for
    # the same positive endpoint difference on three distinct paths.
    second_y = (335 - math.sqrt(2 * 325**2 - 335**2)) / 2
    rows = [
        measured(2, "bot", (100, 0), (325, 0)),
        measured(2, "bot", (0, 0), (335 - second_y, second_y)),
        measured(2, "bot", (0, 0), (335, 0)),
    ]
    assert sum(
        median(r[k] for r in rows)
        for k in ("start_axis", "axis_minus_length", "length_minus_march")
    ) == pytest.approx(0, abs=1e-8)
    result = axis._pool([rows])
    assert result["mean_wave_median_error"] == pytest.approx(100)
    assert result["member_means"]["endpoint_minus_march"] == pytest.approx(100)
    uneven = axis._pool([rows, [measured(2, "bot", (0, 0), (315, 0))]])
    assert uneven["mean_wave_median_error"] == pytest.approx(0, abs=1e-8)
    assert uneven["mae_wave_median"] == pytest.approx(100)
    assert uneven["member_means"]["endpoint_minus_march"] == pytest.approx(50)


@pytest.mark.parametrize(
    "bad",
    [
        "selected",
        "tracked_members",
        "tracked_at_anchor",
        "mean_10s_axis_error",
        "mae_10s_axis",
        "common",
        "complete_count",
        "length",
    ],
)
def test_denominator_or_scale_drift_cannot_be_published(bad):
    rows, baseline, counts = compare(projected())
    if bad == "length":
        rows[0][2][0][1]["sampled_length"] += 1
    elif bad in ("common", "complete_count"):
        counts["bot"]["own"]["units"][bad] += 1
    else:
        baseline["bot"]["own"][bad] += 1
    with pytest.raises(ValueError):
        axis.summarize_axis(rows, baseline, counts)


def test_old_membership_mode_does_not_request_new_measurement(monkeypatch):
    views = projected()
    packet = freeze(views)
    pairs = {packet["id"]: (packet["before"], grade(views, packet))}
    monkeypatch.setattr(axis, "measure", lambda *a: pytest.fail("unexpected new measurement"))
    assert len(list(members.compare(views, [packet], pairs, members.views_digest(views)))) == 2


def test_different_membership_blocks_axis_publication(monkeypatch):
    monkeypatch.setattr(run, "_replay", lambda *a, **kw: ({}, []))
    monkeypatch.setattr(run, "_member_report", lambda *a: {})
    monkeypatch.setattr(run, "verify", lambda *a: {"sha256": "0" * 64})
    monkeypatch.setattr(axis, "summarize", lambda *a: pytest.fail("unverified"))
    with pytest.raises(ValueError, match="membership"):
        run.axis()


def test_published_axis_data_reconciles_both_inputs():
    def load(name):
        return json.loads((run.ROOT / f"docs/acceptance/wave-{name}-003.json").read_bytes())

    baseline, groups, report = map(load, ("history", "members", "axis"))
    assert run.verify("axis", report)["matches"] == 140
    assert report["historical_sha256"] == run.verify("historical", baseline)["sha256"]
    assert report["membership_sha256"] == run.verify("members", groups)["sha256"]
    assert report["sources"] == groups["sources"]
    assert report["nominal_10s"] == 3250 and report["real_fits"] == 0
    assert report["development_only"] is True and report["build"] == 6999
    for lane, both in report["lanes"].items():
        for side, pools in both.items():
            full = pools["complete"]
            base = baseline["trajectories"][lane][side]
            assert full["waves"] == base["selected"]
            assert full["members"] == base["members"]
            assert full["mean_wave_median_error"] == pytest.approx(base["mean_10s_axis_error"])
            assert full["mae_wave_median"] == pytest.approx(base["mae_10s_axis"])
            m = full["member_means"]
            assert m["endpoint_minus_march"] == pytest.approx(
                m["start_axis"] + m["axis_minus_length"] + m["length_minus_march"]
            )
            assert m["axis_minus_length"] == pytest.approx(
                m["axis_displacement"] - m["sampled_length"]
            )
            if side == "own":
                assert pools["common"] == full
            else:
                assert pools["common"]["members"] == 0
                assert pools["common"]["member_means"]["endpoint_minus_march"] is None
