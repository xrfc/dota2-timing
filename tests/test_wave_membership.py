"""Synthetic observer and owner perspectives. No archive reader or fit."""

import json
from copy import deepcopy

import pytest
from test_whole_wave_review import frame, original, unit

from dota_items.data import whole_wave_review as wave
from dota_items.data.wave import forecast as wave_forecast
from dota_items.data.wave import history as wave_history
from dota_items.data.wave import tracks as members
from dota_items.data.wave import tracks as wave_tracks
from dota_items.workflow import lane_forecast_cases as cases
from dota_items.workflow import wave_geometry as workflow


def index(views):
    return members._index(views)[0]


def check(frames, packet, after):
    return {group: stats for _, group, stats in members._wave(frames, packet, after)}


@pytest.mark.parametrize("lane,owner", [("bot", 2), ("bot", 3), ("top", 2), ("top", 3)])
def test_independent_gate_matches_original_on_both_axes_and_at_all_missing_samples(lane, owner):
    x, y = wave.ORIGINS[owner, lane]
    direction = 1 if owner == 2 else -1
    before = {"t": 40, "team": 2 if lane == "bot" else 3, "launch": 30, "lane": lane}
    for initial in [519.999, 520, 520.001]:
        for end in [849.999, 850, 850.001]:
            for missing in [None, *range(30, 41)]:
                frames = {}
                observer = {}
                for t in range(30, 41):
                    offset = initial if t == 30 else end / 2
                    point = unit(
                        "new",
                        owner,
                        x + direction * offset,
                        y + (direction * offset if t > 30 else 0),
                    )
                    frames[t] = {"creeps": [] if t == missing else [point]}
                    observer[t] = {} if t == missing else {"new": point}
                _, reference = wave_forecast._reinforcement(frames, before, owner, [])
                found = members._visible(observer, owner, 30, lane)
                assert (
                    len(found)
                    == reference["tracked"]
                    == int(missing is None and initial <= 520 and end >= 850)
                )
                assert found.get("new") == reference["progress"]


def projected():
    radiant = original()
    dire = [frame(t) for t in range(90)]
    ax, ay = wave.ORIGINS[2, "bot"]
    bx, by = wave.ORIGINS[3, "bot"]
    for f in radiant:
        f["creeps"] = [c for c in f["creeps"] if c["id"].startswith("old_")]
        s = f["t"] - 30
        if not 0 <= s <= 10:
            continue
        own = {
            "late": 75 * s if s < 10 else 900,
            "both": 110 * s,
            "both2": 125 * s,
            "back": 100 * s if s < 10 else 800,
        }
        f["creeps"].extend(unit(k, 2, ax + x, ay) for k, x in own.items())
        dire[f["t"]]["creeps"] = [unit("e1", 3, bx, by - 100 * s), unit("e2", 3, bx, by - 110 * s)]
    return {2: radiant, 3: dire}


def freeze(views):
    packets, _ = cases.blind_wave(1, views)
    return next(p for p in packets if p["t"] == 40)


def grade(views, p):
    b = p["before"]
    after = wave.grade_wave(b, views[2], views[3])
    return {**after, "before_sha256": b["fingerprint"]}


def test_equal_counts_and_equal_progress_do_not_certify_identical_members():
    views = projected()
    packet = freeze(views)
    after = grade(views, packet)
    assert set(after["cohorts"]["own"]) == {"both", "both2", "back"}
    m = packet["features"]["mechanism"]
    own, enemy = wave_tracks.trajectories(views, [after])
    assert own["tracked"] == m["mechanism_own_tracked"] == 3
    assert m["mechanism_own_progress"] == 1100
    assert own["early"]["axis_minus_march"] + 3250 == pytest.approx(1100)
    result = check(index(views), packet, after)
    assert not result["own"]["same_nonempty"]
    assert result["own"]["common"] == 2
    assert result["own"]["equal_counts"] == result["own"]["equal_progress"] == 1
    assert result["own"]["decision_only"] == result["own"]["continuous_below_axis_gate"] == 1
    assert not m["mechanism_enemy_tracked"] and m["mechanism_enemy_progress"] is None
    assert enemy["tracked"] == result["enemy"]["missing_at_launch"] == 2
    assert enemy["early"]["axis_minus_march"] == pytest.approx(-2200)


def test_identical_legacy_fingerprint_does_not_bind_distant_reinforcement_but_reveal_does():
    old = projected()
    packets, _ = cases.blind_wave(1, old)
    packet = freeze(old)
    views = deepcopy(old)
    far = next(c for c in views[2][40]["creeps"] if c["id"] == "both")
    far["x"] += 100
    another = freeze(views)
    assert packet["before"] == another["before"]
    assert packet["features"]["mechanism"]["mechanism_own_progress"] == 1100
    assert another["features"]["mechanism"]["mechanism_own_progress"] == 1200
    with pytest.raises(ValueError, match="complete blind"):
        cases.reveal_wave(1, views, packets, set())
    with pytest.raises(ValueError, match="recorded progress"):
        check(index(views), packet, grade(views, another))


def test_missing_in_observer_must_not_be_backfilled_from_owners():
    views = projected()
    for t in range(30, 41):
        if t != 35:
            views[2][t]["creeps"].extend(deepcopy(views[3][t]["creeps"]))
    p = freeze(views)
    outcome = grade(views, p)
    report = check(index(views), p, outcome)
    assert report["enemy"]["decision_count"] == 0
    assert report["enemy"]["missing_between"] == 2
    assert report["enemy"]["complete_count"] == 2
    partial = deepcopy(views)
    partial[2][40]["creeps"] = [c for c in partial[2][40]["creeps"] if c["id"] not in ("e1", "e2")]
    frozen = freeze(partial)
    report = check(index(partial), frozen, grade(partial, frozen))
    assert report["enemy"]["missing_at_anchor"] == 2
    assert report["enemy"]["missing_between"] == 0
    views[3][33]["creeps"][0]["x"] += 1
    with pytest.raises(ValueError, match="shared native"):
        check(index(views), p, outcome)
    views[3][33]["tick"] += 1
    with pytest.raises(ValueError, match="native ticks"):
        index(views)


def test_before_views_with_same_history_summary_can_change_candidate_identity():
    views = projected()
    packet = freeze(views)
    old = grade(views, packet)
    signature = members.views_digest(views)
    c = next(c for c in views[2][40]["creeps"] if c["id"] == "back")
    c["x"] += 100  # Cross the inclusive +850 gate.
    del views[2][35]["creeps"][2]  # Delete 'late' on one sample.
    other = freeze(views)
    new = grade(views, other)
    assert old == new
    pairs = {packet["id"]: (packet["before"], new)}
    with pytest.raises(ValueError, match="between replay"):
        list(members.compare(views, [packet], pairs, signature))
    assert len(list(members.compare(views, [packet], pairs, members.views_digest(views)))) == 2
    assert packet == other
    assert wave_history.summarize([(packet["before"], old, packet)]) == wave_history.summarize(
        [(other["before"], new, other)]
    )
    assert check(index(views), other, new)["own"]["same_nonempty"]


def test_registration_does_not_accept_a_different_launch():
    views = projected()
    packet = freeze(views)
    after = grade(views, packet)
    after["cohorts"]["launch"] += 1
    with pytest.raises(ValueError, match="registered anchor"):
        check(index(views), packet, after)


def test_unconfirmed_cohort_and_incomplete_owner_chain_are_distinct():
    views = projected()
    p = freeze(views)
    views[3][36]["creeps"].pop()
    result = check(index(views), p, grade(views, p))["enemy"]
    assert result["cohort_count"] == 2 and result["complete_count"] == 1
    assert result["owner_incomplete"] == 1 and result["missing_at_launch"] == 1
    views[3][30]["creeps"].pop()
    result = check(index(views), p, grade(views, p))["enemy"]
    assert result["no_owner_cohort"] and result["complete_count"] == 0
    assert result["owner_incomplete"] == result["missing_at_launch"] == 0


def test_the_850_departure_test_and_terminal_axis_gate_are_different():
    views = projected()
    origin = wave.ORIGINS[2, "bot"]
    for t in range(30, 41):
        # A single member reaches +850 in x+y while still inside the 850 radius.
        delta = (t - 30) * 42.5
        views[2][t]["creeps"].append(unit("diagonal", 2, origin[0] + delta, origin[1] + delta))
    p = freeze(views)
    after = grade(views, p)
    assert "diagonal" not in after["cohorts"]["own"]
    report = check(index(views), p, after)
    assert report["own"]["decision_count"] == 4
    assert report["own"]["decision_only"] == 2


@pytest.mark.parametrize("bad", ["duplicate", "side", "nan", "team", "order", "tick"])
def test_invalid_identity_or_order_is_rejected(bad):
    v = projected()
    row = v[2][40]
    point = row["creeps"][0]
    if bad == "duplicate":
        row["creeps"].append(dict(point))
    elif bad == "side":
        point["team"] = 4
    elif bad == "nan":
        point["x"] = float("nan")
    elif bad == "team":
        point["team"] = 2.0
    elif bad == "order":
        v[2].reverse()
    else:
        row["tick"] += 1
    with pytest.raises(ValueError):
        members.views_digest(v)


def test_only_reveal_can_trigger_identity_comparison(monkeypatch):
    marks = []

    def record(label, ret):
        def call(*args, **kwargs):
            marks.append(label)
            return ret

        return call

    v = projected()
    p = freeze(v)
    registered = {p["id"]: (p["before"], grade(v, p))}
    monkeypatch.setattr(
        workflow.archive, "wave", lambda mid, followup: (v, {"source": 1}, registered, set())
    )
    monkeypatch.setattr(workflow.cases, "blind_wave", record("blind", ([p], {"eligible": 1})))
    monkeypatch.setattr(members, "views_digest", record("snapshot", "x"))
    monkeypatch.setattr(
        workflow.cases, "reveal_wave", record("reveal", {p["id"]: {"meeting": {"reason": "test"}}})
    )
    monkeypatch.setattr(members, "compare", record("compare", []))
    workflow._match(1, members=True)
    assert marks == ["blind", "snapshot", "reveal", "compare"]
    marks.clear()
    workflow._match(1)
    assert marks == ["blind", "reveal"]


def test_changed_history_cannot_publish_an_overlap(monkeypatch):
    monkeypatch.setattr(workflow, "_replay", lambda workers, member_rows: ({}, []))
    monkeypatch.setattr(workflow, "verify", lambda name, report: {"sha256": "a" * 64})
    monkeypatch.setattr(members, "summarize", lambda *a: pytest.fail("changed baseline"))
    with pytest.raises(ValueError, match="original"):
        workflow.members()


def test_publication_reconciles_frozen_trajectory_and_progress_totals():
    root = workflow.ROOT / "docs/acceptance"
    baseline = json.loads((root / "wave-history-003.json").read_bytes())
    report = json.loads((root / "wave-members-003.json").read_bytes())
    assert workflow.verify("members", report)["matches"] == 140
    assert workflow.verify("historical", baseline)["sha256"] == report["historical_sha256"]
    assert report["sources"] == baseline["sources"] and report["real_fits"] == 0
    assert report["development_only"] is True and report["build"] == 6999
    for lane, groups in report["lanes"].items():
        for side, row in groups.items():
            waves, units = row["waves"], row["units"]
            original = baseline["trajectories"][lane][side]
            assert waves["selected"] == original["selected"]
            assert units["complete_count"] == original["tracked_members"]
            assert units["cohort_count"] == original["members"]
            assert units["cohort_count"] == sum(units[k] for k in members._SOURCES)
            assert units["common"] + units["decision_only"] == units["decision_count"]
            assert waves["same_nonempty"] <= waves["equal_progress"] <= waves["nonempty_both"]
            assert (
                units["common"]
                <= units["seen_all"]
                <= units["seen_at_end"]
                <= units["seen_somewhere"]
            )
            assert units["seen_somewhere"] <= units["cohort_count"]
