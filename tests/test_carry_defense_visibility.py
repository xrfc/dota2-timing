"""Remove every later observation, flip observers, change a generation and mask fog."""

from copy import copy
from dataclasses import replace

import pytest
from carry_defense_lab import sample

from dota_items.data import carry_defense as r
from dota_items.data.carry_defense_choice import compare
from dota_items.data.carry_defense_handoff import find
from dota_items.data.carry_defense_map import freeze
from dota_items.data.carry_relay_context import Boards, World
from dota_items.data.carry_relay_context import freeze as relay_view
from dota_items.workflow import carry_defense_examples as x


class Prefix:
    def __init__(self, history, through):
        self.history = history
        self.through = through

    def __getitem__(self, t):
        assert t <= self.through
        return self.history[t]

    def get(self, t, default=None):
        assert (t[1] if isinstance(t, tuple) else t) <= self.through
        return self.history.get(t, default)


def prefix(world, t):
    team = {}
    for name, tr in world.people.items():
        before = copy(tr)
        for field in ("rows", "views", "part"):
            setattr(before, field, Prefix(getattr(tr, field), t))
        before.casts = [s for s in tr.casts if s < t]
        before.alerts = [a for a in tr.alerts if a[0] <= t]
        before.breaks = {s: b for s, b in tr.breaks.items() if s <= t}
        before.obs = copy(tr.obs)
        before.obs.damage = Prefix(tr.obs.damage, t - 1)
        before.obs.samples = {
            p: Prefix(rows, t) for p, rows in tr.obs.samples.items() if p in world.people
        }
        before.obs.boxes = {}
        before.obs.deaths = {}
        team[name] = before
    frames = Prefix(world.frames, t)
    hits = {n: Prefix(row, t - 1) for n, row in world.hits.items()}
    return World(frames, team[world.track.name], team, hits, Boards(frames, world.track.team))


def test_all_prompts_and_decisions_rebuild_without_the_rest_of_the_replay():
    w, source, _, cases = sample()
    checked = 0
    _, _, contacts = r.stops(w.track, w.hits[w.track.name], w.boards)
    for c in cases.values():
        q = c["relay"]
        old = next(k for k in source["teams"][0]["cases"] if k["at"] == q)
        labels = r.relay._labels(w, q)
        towers = {}
        targets = {}
        for i, step in enumerate(old["pauses"]):
            v = step["view"]
            t = v["at"]
            if t > c["pauses"][-1]["view"]["at"]:
                break
            seen = prefix(w, t)
            second = contacts[v["started"]] if v["started"] else None
            blind, targets[t] = relay_view(seen, t, contacts[q - 1], second, labels)
            if blind["wave"]:
                blind["wave"]["number"] = v["wave"]["number"]
            assert blind == v
            prior = dict(at=q, hit=q - 1, route=old["route"], pauses=old["pauses"][: i + 1])
            _, episodes = find(seen, prior, targets)
            if t < c["at"]:
                assert not episodes
                continue
            episode = episodes[-1]
            row = episode.rows[-1]
            assert row["at"] == t and episode.plan == c["plan"]
            view, _ = freeze(seen, row, targets[t], towers)
            assert (
                dict(view=view, decision=compare(view, c["plan"]["ally"]))
                == c["pauses"][t - c["at"]]
            )
            checked += 1
    assert checked == 187


@pytest.mark.parametrize("kind", ["tower", "cohort", "clock", "unassigned", "restored", "unknown"])
def test_cohort_and_assignment_boundaries(kind):
    w, prior, _, _ = sample()
    old = prior["teams"][0]["cases"][0]
    _, prompts, contacts = r.stops(w.track, w.hits[w.track.name], w.boards)
    q, origin, _, end, why = prompts[0]
    rows, targets = r.relay._pauses(w, q, end, why, origin, contacts, r.relay._labels(w, q))
    t = q + 1
    wave = targets[t].wave
    if kind == "tower":
        wave = replace(wave, tower=replace(wave.tower, key=(81, 2)))
    if kind == "cohort":
        wave = replace(wave, key=((11, 100), "new"))
    if kind == "clock":
        wave = replace(wave, eta=None)
    if kind == "unassigned":
        rows[0]["decision"]["call"] = "watch"
    if kind in ("restored", "unknown"):
        rows[1]["decision"]["clocks"]["1"]["leave"] = None if kind == "unknown" else 0
    if kind == "restored":
        rows[2]["view"]["allies"] = rows[0]["view"]["allies"]
    targets[t] = replace(targets[t], wave=wave)
    record, episodes = find(w, dict(old, pauses=rows[: 3 if kind == "restored" else 2]), targets)
    assert not episodes
    if kind == "unassigned":
        assert record["status"] == "none"
    elif kind != "unknown":
        assert record["attempts"][0]["reason"] == kind


def test_hidden_positions_damage_and_invisible_anchors_cannot_change_a_view():
    h, f, e = x.example()
    for frame in f.values():
        for row in frame["heroes"].values():
            if row["visibility"]["radiant"] == "hidden":
                row.update(x=16384 + x.road.ENTRY[0], y=16384 + x.road.ENTRY[1], health=1)
        frame["objectives"].append(
            dict(
                frame["objectives"][0],
                entity_index=305,
                visibility={"radiant": "hidden", "dire": "hidden"},
            )
        )
    e.append(dict(x._event(x.SAVE - 1, 5, 0), visible_radiant=False, visible_dire=False))
    e.sort(key=lambda a: a["tick"])
    assert r.review(h, f, e) == sample()[2]


def _reflect(row):
    if row.get("team") in (2, 3):
        row["team"] = 5 - row["team"]
    if "player_slot" in row:
        row["player_slot"] += 128 if row["team"] == 3 else -128
    if "visibility" in row:
        v = row["visibility"]
        row["visibility"] = dict(radiant=v["dire"], dire=v["radiant"])
    row["x"], row["y"] = row["y"], row["x"]


def test_full_map_mirror_uses_the_new_observer():
    h, f, e = x.example()
    for frame in h.values():
        for row in frame.values():
            _reflect(row)
    for frame in f.values():
        for row in [
            *frame["heroes"].values(),
            *frame["units"],
            *frame["objectives"],
            *frame["camps"],
            *frame["fountains"],
        ]:
            _reflect(row)
    for event in e:
        event["visible_radiant"], event["visible_dire"] = (
            event["visible_dire"],
            event["visible_radiant"],
        )
        for actor in ("attacker", "target"):
            if event[actor + "_team"] in (2, 3):
                event[actor + "_team"] = 5 - event[actor + "_team"]
            event[actor + "_name"] = event[actor + "_name"].replace("badguys", "goodguys")
    mirror = r.review(h, f, e)["teams"]
    a, b = sample()[2]["teams"]
    assert mirror[0] == b and mirror[1]["summary"] == a["summary"]
    for left, right in zip(a["cases"], mirror[1]["cases"], strict=True):
        assert left["actual"] == right["actual"]
        assert left["plan"] == right["plan"]
        for p, q in zip(left["pauses"], right["pauses"], strict=True):
            assert p["decision"] == q["decision"]
            assert p["view"]["wave"]["lane"] == "top" and q["view"]["wave"]["lane"] == "bot"
