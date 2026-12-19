"""New, authored journeys. Only the observation register is open before revealing."""

import json
from hashlib import sha256
from pathlib import Path

from dota_items.contracts.decision_match import (
    ACTION_SECONDS,
    CHAPTERS,
    OFFSETS,
    SITES,
    SPANS,
    TRANSFER_MATCHES,
    Start,
    clock,
    cohort,
    player,
    site,
)
from dota_items.data.source_io import read_source_bytes

from .decision_transfer_events import instructions, outcomes

ROOT = Path(__file__).resolve().parents[3]
INPUTS = {
    "plan": "a4ce735f140f3efcb8e9a783a0cdbe433dbe5e1b6a3b0d8757776acae6766b5e",
    "observations": "7998656db2461b90596b3b78f229f5278778c343854a5d5b51bda9bf78cefc6a",
    "commands": "07701f209dc9b8bba8665a6314378bb02177e1fdaf397ece299ee931e29bc766",
    "events": "1363ff7e19db261345f3b64b9a4e30970d7f4a0693fea8378e25b44a03788bcc",
    "reference": "7b8669cd2c9cee36996938647354701f2486d5ccb9cfe2fdb66c2c3ead8eae0f",
}


def register(name):
    expected = INPUTS[name]
    data = read_source_bytes(ROOT / "docs/acceptance" / f"decision-transfer-{name}-001.json")
    if sha256(data).hexdigest() != expected:
        raise ValueError(f"Changed transfer register: {name}")
    result = json.loads(data)
    if result["schema"] != f"carry-transfer-{name}/1":
        raise ValueError("Wrong transfer protocol")
    return result


def schedule():
    return tuple(
        Start(player(m), i, t + d)
        for m in TRANSFER_MATCHES
        for i, (_, t) in enumerate(CHAPTERS)
        for d in OFFSETS
    )


def _state(s, speed, setup):
    # Distances and times come only from the authored observer table. Rebuild
    # every nested object so changes made in one view cannot affect another.
    status = setup[0] if setup[0] in ("missing", "dead") else "alive"
    alive = status == "alive"
    team = s.player.observer_team
    direction = 1 if team == 2 else -1
    batch = cohort(s.index)
    places = {k: list(site(s.player, k)) for k in sorted(SITES)}
    units = []
    a = dict(
        source=s.player.source_identity,
        clock=list(clock(s.second)),
        status=status,
        actor=None if status == "missing" else [100, 7],
        life=1,
        xy=None,
        sites=places,
        units=units,
        seen=[],
        batch=batch if alive else None,
        target=None,
        starting_pair=None,
        health=510 + 87 * s.index if alive else None,
        mana=201 + 29 * s.index if alive else None,
        hits=(0, 0, None, 15, 64, 109, 206, 231)[s.index] if alive else None,
        gold=None,
        speed=speed if alive else None,
        attack_range=625 if alive else None,
        camp_seen=None,
        wave_eta=None,
        ally_eta=None,
        objective_eta=None,
        tp_min=None,
        respawn=21 - (s.second - s.anchor) if status == "dead" else None,
        allies=None,
        enemies=None,
        tower=None,
        ready=None,
        skill=None,
        route=None,
        tp=None,
        landing=None,
        buyback=None,
        trigger=None,
    )
    if not alive:
        return a

    def behind(name, distance):
        x, y = places[name]
        return [x - direction * distance, y]

    def add(entity, kind, side, where, hp, group=None):
        units.append(dict(entity=entity, kind=kind, team=side, xy=where, hp=hp, batch=group))
        return entity

    mode, value, *extra = setup
    offset = s.second - s.anchor
    if s.topic in ("opening", "hit", "wave"):
        if mode != "solo":
            add([200, 3], "hero", team, places["flank"], 455)
        for index in (301, 302):
            add([index, batch], "lane", team, behind("front", 80 * (index - 299)), 487, batch)
        enemy = {"opening": 311, "hit": 313, "wave": 314}[s.topic]
        hp = (122 if mode == "wounded" else 73) if s.topic == "hit" else 402
        a["target"] = add([enemy, batch], "lane", 5 - team, places["front"], hp, batch)
        if s.topic == "opening":
            a.update(
                xy=behind("front", value),
                route=mode != "blocked",
                starting_pair=dict(
                    clock=list(clock(0)),
                    actor=[100, 7],
                    life=1,
                    ally=[200, 3],
                    actor_xy=behind("tower", value),
                    ally_xy=places["tower"],
                ),
            )
        elif s.topic == "hit":
            a.update(xy=behind("front", value), ready=mode != "windup", skill=True)
        else:
            age = {"old": 12, "fresh": 3, "edge": 5, "fog": None}[mode]
            distance = speed + 110 if s.index == 2 else (speed - 280) * 52
            a.update(
                xy=behind("front", distance),
                wave_eta=value - offset,
                camp_seen=s.anchor - age if age is not None else None,
            )
    elif s.topic == "exit":
        a.update(xy=places["lane"], tower=mode != "fallen", wave_eta=value - offset)
        if mode != "unseen":
            add([421, 9], "neutral", 4, places["camp"], 340)
            a["camp_seen"] = s.second
    elif s.topic == "support":
        a.update(
            xy=behind("support", value),
            target=add([210, 5], "hero", 5 - team, places["support"], 648),
            tp=mode != "cool",
            landing=None if mode == "blind" else mode != "shut",
            tp_min=4,
            ally_eta=extra[0] - offset,
            objective_eta=extra[0] + 3 - offset,
        )
        add([200, 3], "hero", team, places["objective"], 401)
    else:
        places["retreat"] = behind("high", value)
        a.update(
            xy=places["high"],
            target=add([299, batch], "building", 5 - team, places["high"], 1150),
            buyback=mode != "spent",
            route=mode != "wall",
            skill=True,
            trigger="roshan",
        )
    return a


class TransferSource:
    """Open each later register only at its layer. No old story generator is used."""

    schedule = staticmethod(schedule)

    def __init__(self):
        self._tables = {}

    def _row(self, name, match):
        if match not in TRANSFER_MATCHES:
            raise ValueError("Outside the transfer catalog")
        if name not in self._tables:
            rows = register(name)["matches"]
            width = len(CHAPTERS) + int(name == "observations")
            if tuple(row[0] for row in rows) != TRANSFER_MATCHES or any(
                len(row) != width + 1 for row in rows
            ):
                raise ValueError("Wrong transfer table dimensions or order")
            self._tables[name] = {m: cells for m, *cells in rows}
        return self._tables[name][match]

    def state(self, s):
        row = self._row("observations", s.player.match_id)
        return _state(s, row[0], row[s.index + 1])

    def _slice(self, s, commands):
        m = s.player.match_id
        orders = self._row("commands", m)
        results = None if commands else self._row("events", m)
        span = ACTION_SECONDS if commands else SPANS[-1]
        lower, upper = clock(s.second), clock(s.second + span)
        events = []
        # Assemble overlapping chapters from their own anchor, never the
        # neighboring view. The ticket layer will project just one chapter.
        for i, (_, anchor) in enumerate(CHAPTERS):
            if anchor >= upper[0] or anchor + span + OFFSETS[-1] <= s.second:
                continue
            start = Start(s.player, i, anchor)
            a = self.state(start)
            batch = (
                instructions(start, a, orders[i])
                if commands
                else outcomes(start, a, orders[i], results[i])
            )
            events.extend(e for e in batch if lower < e.occurred and e.known <= upper)
        return tuple(events)

    def activity(self, s):
        return self._slice(s, True)

    def results(self, s):
        return self._slice(s, False)
