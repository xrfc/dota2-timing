"""U8 selection and native time boundaries. Invented heroes and packets only."""

import json
import sys
from types import SimpleNamespace

import pytest
from test_carry_macro import _frame
from test_carry_macro_replay import _Parser

from dota_items.data import carry_journey_role as role
from dota_items.data.carry_macro_evidence import Player
from dota_items.sources import carry_journey_replay as source


def _role_inputs():
    snapshots = {t: _frame(t)["heroes"] for t in (*range(60, 601), 900)}
    for t, rows in snapshots.items():
        for i, r in enumerate(rows.values()):
            r["x"] = 16384 + ([4100, 4100, 0, 0, -5000, -4100, -4100, 0, 0, 5000][i])
            if t == 900:
                r["counters"]["last_hits"] = [65, 40, 120, 80, 110, 39, 63, 100, 63, 110][i]
    frames = {s: dict(heroes=snapshots.pop(s)) for s in (600, 900)}
    roster = {k: Player.identify(r) for k, r in snapshots[60].items()}
    return snapshots, frames, roster


def test_recount_uses_the_prior_cutoffs_and_not_gold_or_team_leader():
    history, frames, roster = _role_inputs()
    proofs, choices = role.identify(history, frames, roster)
    assert choices == ["fake-0", None]
    assert proofs[0]["lane_seconds"] == proofs[0]["alive_seconds"] == 541
    assert [p["gap"] for p in proofs] == [25, 24]
    assert proofs[1]["status"] == "small_gap"
    last = frames[900]["heroes"]["fake-6"]["counters"]
    last["last_hits"] += 1
    assert role.identify(history, frames, roster)[1] == ["fake-0", "fake-6"]
    assert "fake" not in json.dumps(proofs)


def test_missing_non_candidate_and_lane_tie_stop_only_one_side():
    h, f, r = _role_inputs()
    f[900]["heroes"]["fake-6"]["counters"]["last_hits"] += 1
    h[99].pop("fake-3")
    assert role.identify(h, f, r)[1] == [None, "fake-6"]
    for t in range(60, 330):
        h[t]["fake-7"]["x"] = 16384 + 3001
    h[550]["fake-7"]["life_state"] = 2
    proofs, actors = role.identify(h, f, r)
    assert actors == [None, None]
    assert [x["status"] for x in proofs] == ["incomplete_lane", "ambiguous_lane"]
    h[60]["fake-7"]["x"] = 16384 + 3000
    assert role.identify(h, f, r)[1][1] == "fake-6"


@pytest.mark.parametrize("missing", [None, -1, True, 1.5])
def test_unknown_fifteen_minute_counter_is_not_zero(missing):
    h, f, r = _role_inputs()
    f[900]["heroes"]["fake-1"]["counters"]["last_hits"] = missing
    f[901] = f[600]
    assert role.identify(h, f, r)[0][0]["status"] == "hits_missing"


def test_changed_identity_or_time_never_falls_back_to_the_later_leader():
    h, f, r = _role_inputs()
    for member in h.values():
        member["fake-4"]["x"] = 22384
    assert role.identify(h, f, r)[0][0]["status"] == "pair_missing"
    h[200]["fake-0"]["resource_index"] = 28
    with pytest.raises(ValueError, match="identity"):
        role.identify(h, f, r)
    del h[200]
    with pytest.raises(ValueError, match="history"):
        role.identify(h, f, r)


def test_public_decoder_only_samples_role_history_before_ten_minutes(monkeypatch):
    monkeypatch.setitem(sys.modules, "gem.parser", SimpleNamespace(ReplayParser=_Parser))
    monkeypatch.setattr(_Parser, "instances", 0)
    monkeypatch.setattr(source, "_history", lambda p: {"at": p.tick})
    monkeypatch.setattr(source, "_play", lambda p, t: {"t": t})
    h, f, events = source.capture(b"synthetic")
    assert list(h) == list(range(60, 600)) and all(h[t] == dict(at=t) for t in h)
    assert list(f) == list(range(600, 1500)) and all(f[t] == dict(t=t) for t in f)
    assert [e["t"] for e in events] == [600, 1499]
    assert not any("account" in e for e in events)
    monkeypatch.setattr(_Parser, "instances", 0)
    monkeypatch.setattr(_Parser, "drift", True)
    with pytest.raises(ValueError):
        source.capture(b"synthetic")
