"""Receipt, identity, handoff, deadline and visibility audits on invented sessions."""

from copy import copy, deepcopy

import pytest

from dota_items.data import carry_relay as r
from dota_items.data.carry_relay_camps import segment, stops
from dota_items.data.carry_relay_context import freeze
from dota_items.data.carry_relay_evidence import trace
from dota_items.data.carry_relay_trail import first
from dota_items.workflow import carry_relay_examples as x
from dota_items.workflow import carry_routes_examples as old


def _world(f, e):
    return r.observer(r.Observations(f, e), f, e, "fake-0")


@pytest.fixture(scope="module")
def sample():
    h, f, e = x.example()
    a = r.review(h, f, e)["teams"][0]
    return _world(f, e), e, {c["at"]: c for c in a["cases"]}


def _actual(sample, t):
    return sample[2][t]["actual"]


def _check_all_receipts(cases, events):
    total = 0
    for c in cases:
        rows = c["actual"]["money"]["rows"]
        expected = [
            (e["t"], {13: "creep", 14: "neutral"}.get(e["gold_reason"], "other"), e["value"])
            for e in events
            if e["log_type"] == "GOLD"
            and e["target_name"] == "fake-0"
            and c["at"] <= e["t"] < c["actual"]["end"]
            and e["value"] > 0
        ]
        assert [(p["paid"], p["kind"], p["gold"]) for p in rows] == expected
        total += len(expected)
    return total


def test_all_prior_farming_arrivals_can_be_revisited_without_guessing_a_wave():
    h, f, e = old.example()
    a, b = r.review(h, f, e)["teams"]
    assert _check_all_receipts(a["cases"], e) == 10
    assert a["summary"]["linked"] == len(old.STOPS)
    assert [c["route"] for c in a["cases"]] == list(old.STOPS)
    assert {p["decision"]["call"] for c in a["cases"] for p in c["pauses"]} == {"watch"}
    assert a["summary"]["timed"] == 0
    assert all(c["actual"]["money"]["total"] for c in a["cases"])
    assert not b["cases"]
    assert a["cases"][-1]["actual"]["reason"] == "truncated"


def test_turn_start_confirmation_and_realized_arrival_are_different(sample):
    more = _actual(sample, x.MORE)
    a = more["later"][0]
    assert a["course"] == "camp" and a["extra"] == dict(at=662, basis="sites", matched=True)
    w = a["wave"]
    assert w["turn"] == dict(at=666, confirmed=668, gain=800, margin=2.2)
    assert w["visits"] == [dict(label=0, near=681, hit=682, ambiguous=None)]
    assert w["lead"] == w["entry"] == 682
    assert more["money"]["total"] == dict(neutral=72, creep=77)
    late = _actual(sample, x.PASS)["later"][0]
    assert late["wave"]["turn"]["margin"] < 0 and not late["wave"]["visits"]
    assert late["wave"]["tower"] == dict(first=983, through=985, net=9.0)
    assert w["tower"]["first"] is None and w["tower"]["net"] == 0
    assert late["course"] == "next"


def test_teammate_and_self_outcomes_are_not_interchangeable(sample):
    back = _actual(sample, x.BACK)
    assert back["later"][0]["course"] == "back"
    stay = _actual(sample, x.SPLIT)
    d = sample[2][x.SPLIT]["pauses"][0]["decision"]
    a = stay["later"][0]
    assert a["course"] == "split"
    assert a["wave"]["visits"] == [dict(label=d["ally"], near=793, hit=796, ambiguous=None)]
    assert a["across"]["matched"] and a["across"]["through"] > 796
    assert stay["money"]["total"] == {"neutral": 57}
    assert not any(z["kind"] == "creep" for z in stay["money"]["rows"])
    turn = _actual(sample, x.TURN)["later"][0]
    assert turn["course"] == "back" and turn["wave"]["turn"]["at"] == x.TURN + 1
    assert turn["wave"]["visits"][0]["label"] == 0
    assert _actual(sample, x.EMPTY)["later"][0]["course"] == "friend"


def test_intervening_replacement_never_counts_as_the_original_wave(sample):
    c = sample[2][x.REPLACE]
    initial, later = c["actual"]["later"][0], c["actual"]["later"][2]
    assert initial["wave"]["lost"] == x.REPLACE + 2
    assert initial["wave"]["lead"] is None and initial["course"] == "unconfirmed"
    assert later["course"] == "back" and later["wave"]["visits"][0]["hit"] == x.REPLACE + 16
    assert [p["view"]["wave"]["number"] for p in c["pauses"][:4]] == [1, 1, 2, 2]
    assert initial["earned"] == later["earned"]


def test_cursor_starts_a_new_search_and_keeps_ties(sample):
    a = _actual(sample, x.MORE)
    origin, middle, after = a["later"][0], a["later"][2], a["later"][3]
    assert origin["first"] != origin["earned"] == middle["first"] == middle["earned"]
    assert len(origin["earned"]) == 2 and len(after["earned"]) == 1
    money = a["money"]["rows"]
    assert [r["gold"] for r in money if r["id"] in after["earned"]] == [31]
    trial = deepcopy(money)
    trial[1]["damage"] = x.MORE + 1
    assert first(trial, x.MORE + 2, strict=True) == origin["earned"][1:]
    assert first(trial, x.MORE + 2, strict=False) == origin["earned"]


def test_same_second_battle_excludes_new_receipts_even_when_the_pause_exists(sample):
    c = sample[2][x.BATTLE]
    a = c["actual"]
    assert a["reason"] == "battle" and a["end"] == c["at"] + 8
    assert a["cut"]["packets"] == 1
    assert a["later"][-1]["at"] == a["end"] == c["pauses"][-1]["view"]["at"]
    assert not a["later"][-1]["first"]
    assert all(row["paid"] < a["end"] for row in a["money"]["rows"])


def test_one_receipt_per_segment_and_no_lost_hit_seconds(sample):
    assert _check_all_receipts(sample[2].values(), sample[1]) == 28
    w, e, cases = sample
    hits = w.hits[w.track.name]
    index, starts, _ = stops(w.track, hits, w.boards)
    assert len(index) == sum(bool(c.get("neutral")) for c in hits.values())
    assert len(starts) == len(cases) == 14
    firsts = set()
    ids = set()
    for c in cases.values():
        a = c["actual"]
        assert c["hit"] + 1 == c["at"]
        assert c["prior"]["kind"] == "creep" and c["prior"]["distance"] > 1000
        assert len(c["pauses"]) == len(a["later"])
        times = [p["view"]["at"] for p in c["pauses"]]
        assert times == [p["at"] for p in a["later"]]
        assert not firsts.intersection(times)
        firsts.update(times)
        for p in a["money"]["rows"]:
            assert p["id"] not in ids
            ids.add(p["id"])
        assert sum(s.get("gold", 0) for s in a["actions"]) == sum(a["money"]["total"].values())


def test_new_signal_hard_stops_even_when_nobody_rotates(sample):
    w, _, _ = sample
    assert segment(w.track, x.MORE, {x.MORE + 2}) == (x.MORE + 2, "alert")
    assert segment(w.track, x.MORE, {x.MORE}) == (x.MORE, "alert")
    for reason in ("identity", "jump", "gap", "life"):
        tr = copy(w.track)
        tr.breaks = {x.MORE + 3: reason}
        assert segment(tr, x.MORE, set()) == (x.MORE + 3, reason)
        index, _, _ = stops(tr, w.hits[tr.name], w.boards)
        assert index[0]["state"] == "ready"
        tr.breaks = {x.MORE: reason}
        index, _, _ = stops(tr, w.hits[tr.name], w.boards)
        assert index[0]["state"] == reason


def _trace(f, e, t):
    w = _world(f, e)
    _, _, contacts = stops(w.track, w.hits[w.track.name], w.boards)
    labels = r._labels(w, t)
    origin = contacts[t - 1]
    v, target = freeze(w, t, origin, None, labels)
    return v, trace(w, t, t + 30, target, origin, contacts, labels)


def test_extra_pack_replacement_or_visibility_gap_breaks_the_link():
    _, f, e = x.example()
    t = x.MORE
    for n in f[t + 1]["units"]:
        if n["team"] == 4:
            n["visibility"]["radiant"] = "hidden"
    v, a = _trace(f, e, t)
    assert v["camp"] and a["extra"] and not a["extra"]["matched"]
    assert a["course"] == "camp"


def test_extra_nearby_creep_does_not_prove_who_farmed_the_original_group():
    _, f, e = x.example()
    t = x.SPLIT
    for u in (t + 16, t + 17):
        f[u]["units"].append(x._placed(x._unit(440, 0, 3), x.ENTRY))
    v, a = _trace(f, e, t)
    assert v["allies"][0]["ready"]
    assert a["wave"]["visits"][0]["ambiguous"] == t + 16
    assert a["course"] == "next"


def test_assigned_teammate_does_not_resume_after_a_jump_or_new_generation():
    _, f, e = x.example()
    t = x.SPLIT
    f[t + 4]["heroes"]["fake-1"]["entity_serial"] += 1
    v, a = _trace(f, e, t)
    assert v["allies"][0]["ready"] and a["wave"]["visits"] == []
    f[t + 4]["heroes"]["fake-1"]["entity_serial"] -= 1
    f[t + 4]["heroes"]["fake-1"]["x"] += 800
    assert not _trace(f, e, t)[1]["wave"]["visits"]


def test_incompatible_roles_and_aggregate_only_records_refused():
    h, f, e = x.example()
    with pytest.raises(ValueError, match="full route"):
        r.from_routes({"version": 1, "precise": False}, h, f, e)
    with pytest.raises(ValueError, match="Position one"):
        r.from_routes(dict(version=1, precise=True, teams=[dict(role="unknown")]), h, f, e)


class _Before:
    def __init__(self, source, last):
        self.source = source
        self.last = last

    def __getitem__(self, k):
        assert k <= self.last
        return self.source[k]

    def get(self, k, default=None):
        assert (k[1] if isinstance(k, tuple) else k) <= self.last
        return self.source.get(k, default)


@pytest.mark.parametrize("previous", [False, True])
def test_each_pause_rebuilds_when_futures_and_payment_indices_are_removed(sample, previous):
    from copy import copy

    from dota_items.data.carry_relay_choice import compare
    from dota_items.data.carry_relay_context import Boards, World

    w, _, cases = sample
    if previous:
        h, f, e = old.example()
        cases = {c["at"]: c for c in r.review(h, f, e)["teams"][0]["cases"]}
        w = _world(f, e)
    _, prompts, contacts = stops(w.track, w.hits[w.track.name], w.boards)
    checked = 0
    for start, origin, _, _, _ in prompts:
        labels = r._labels(w, start)
        c = cases[start]
        for row in c["pauses"]:
            v = row["view"]
            t = v["at"]
            actors = {}
            for name, tr in w.people.items():
                new = copy(tr)
                for k in ("rows", "views", "part"):
                    setattr(new, k, _Before(getattr(tr, k), t))
                new.obs = copy(tr.obs)
                new.obs.damage = _Before(tr.obs.damage, t - 1)
                new.obs.boxes = {}
                new.obs.deaths = {}
                new.obs.samples = {
                    n: _Before(u, t) for n, u in tr.obs.samples.items() if n in w.people
                }
                actors[name] = new
            frames = _Before(w.frames, t)
            hits = {k: _Before(u, t - 1) for k, u in w.hits.items()}
            cut = World(frames, actors[w.track.name], actors, hits, Boards(frames, w.track.team))
            seen = contacts[v["started"]] if v["started"] else None
            blind, _ = freeze(cut, t, origin, seen, labels)
            before = {**v}
            if v["wave"]:
                before["wave"] = {k: a for k, a in v["wave"].items() if k != "number"}
            assert blind == before
            assert compare(blind) == row["decision"]
            checked += 1
    assert checked == (280 if previous else 399)


def test_loss_of_tower_visibility_blocks_the_entry_check_but_not_same_wave_contact():
    _, f, e = x.example()
    t = x.MORE
    f[t + 3]["objectives"] = []
    _, a = _trace(f, e, t)
    assert a["wave"]["status"] == "tower" and a["wave"]["lead"] is None
    assert a["wave"]["tower"]["through"] == t + 2
    assert a["course"] == "camp"


def test_ally_current_hit_is_revealed_only_afterwards():
    from dota_items.data.carry_relay_choice import decide

    _, f, e = x.example()
    t = x.SPLIT
    for u in range(t - 3, t + 1):
        f[u]["heroes"]["fake-5"]["visibility"]["radiant"] = "visible"
        f[u]["heroes"]["fake-5"]["x"] = 16384 - 5100
        f[u]["heroes"]["fake-5"]["y"] = 16384 + 5600

    def observed(s):
        v, _ = _trace(f, sorted([*e, x._event(s, 5, 1)], key=lambda z: z["tick"]), t)
        return v

    at, before = observed(t), observed(t - 1)
    assert decide(at)["call"] == "split"
    assert decide(before)["call"] == "back"
    assert before["allies"][0]["warnings"] == ["hit"]


def test_no_eligible_carry_on_either_side_is_reportable():
    h, f, e = x.example()
    f[900]["heroes"]["fake-0"]["counters"]["last_hits"] = 69
    neither = r.review(h, f, e)
    assert neither["teams"] == [dict(role="small_gap", cases=[], index=[], summary=None)] * 2
    previous = r.previous_review(h, f, e)
    assert previous["precise"] is False
    previous["teams"][1]["cases"].append({"at": 601})
    with pytest.raises(ValueError, match="unassigned"):
        r.from_routes(previous, h, f, e)
    f[900]["heroes"]["fake-0"]["counters"]["last_hits"] = 70
    with pytest.raises(ValueError, match="full route"):
        r.from_routes(previous, h, f, e)


def test_first_return_instruction_is_not_a_proven_mistake_or_a_future_label(sample):
    def first_window(t):
        return _actual(sample, t)["later"][0]["return_window"]

    a = first_window(x.MORE)
    assert a["at"] == x.MORE + 3 and a["late"] is None
    assert a["began"] == dict(at=x.MORE + 6, lag=3, leave=2.2)
    b = first_window(x.PASS)
    assert b["at"] == x.PASS + 3 and b["last_fit"] == x.PASS + 8 and b["late"] == x.PASS + 9
    assert b["began"] == dict(at=x.PASS + 13, lag=10, leave=-4.8)
    c = first_window(x.TURN)
    assert c["at"] == x.TURN + 1 and c["leave"] == 0.9
    assert c["teammate"] == 1 and c["state"] == "leaving"
    assert c["began"]["lag"] == 0
    assert first_window(x.SPLIT) is first_window(x.CONTEST) is None
    assert first_window(x.REPLACE)["last_fit"] == x.REPLACE + 1
    assert first_window(x.BATTLE)["last_fit"] == x.BATTLE + 7
    assert _actual(sample, x.BATTLE)["later"][-1]["return_window"] is None


def _opposite(row):
    if "team" in row and row["team"] in (2, 3):
        row["team"] = 5 - row["team"]
    if "player_slot" in row:
        row["player_slot"] ^= 128
    if "visibility" in row:
        seen = row["visibility"]
        row["visibility"] = dict(radiant=seen["dire"], dire=seen["radiant"])
    row["x"], row["y"] = row["y"], row["x"]


def test_both_sides_obey_the_same_rules_on_reflected_maps(sample):
    h, f, e = x.example()
    for line in h.values():
        for person in line.values():
            _opposite(person)
    for scene in f.values():
        for row in [
            *scene["heroes"].values(),
            *scene["units"],
            *scene["objectives"],
            *scene["camps"],
            *scene["fountains"],
        ]:
            _opposite(row)
    for ev in e:
        ev.update(visible_radiant=False, visible_dire=True)
        for key in ("attacker", "target"):
            field = key + "_team"
            if ev[field] in (2, 3):
                ev[field] = 5 - ev[field]
            ev[key + "_name"] = ev[key + "_name"].replace("badguys", "goodguys")
    a, b = r.review(h, f, e)["teams"]
    assert a["role"] == "small_gap" and not a["cases"]
    assert b["role"] == "qualified"
    assert b["summary"]["points"] == len(x.STOPS)
    for c in b["cases"]:
        original = sample[2][c["at"]]
        assert c["actual"] == original["actual"]
        for p, q in zip(c["pauses"], original["pauses"], strict=True):
            assert p["decision"] == q["decision"]
            assert p["view"]["pressure"] == q["view"]["pressure"]
        assert c["pauses"][0]["view"]["actor"]["lane"] == "top"
        assert c["pauses"][0]["view"]["wave"]["lane"] == "bot"
