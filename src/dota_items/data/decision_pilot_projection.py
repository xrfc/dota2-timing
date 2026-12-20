"""Semantic inputs to the invented coverage rehearsal.

Original capture bytes are authenticated separately. Only named scalar fields
cross into the general observation and receipt readers. All ten slots are in
scope, so a visible unit may be needed by either side. Each observation still
applies its own side's visibility and uses only its selected hero's counters.
"""

from dota_items.contracts.transition_player import START, STOP

from .transition_receipts import GOLD

_SIDES = {2: "radiant", 3: "dire"}
_BINDING = ("player_slot", "slot", "resource_index", "hero", "team")
_ENTITY = ("entity_index", "entity_serial")
_UNIT = (*_ENTITY, "class_name", "team", "life_state", "health", "x", "y")
_CAMP = ("class_name", "source", "build", "tick", "x", "y")
_COUNTERS = ("creep", "neutral", "last_hits")
_TARGET = (
    "target_name",
    "target_team",
    "target_is_hero",
    "target_is_hero_present",
    "target_is_illusion",
    "target_is_illusion_present",
)
_ATTACKER = tuple(name.replace("target_", "attacker_") for name in _TARGET)


def _fields(row, names):
    if not isinstance(row, dict):
        raise ValueError("Invalid pilot record")
    selected = {k: row[k] for k in names if k in row}
    if any(v is not None and type(v) not in (int, float, bool, str) for v in selected.values()):
        raise ValueError("Expected scalar pilot evidence")
    return selected


def _unit(row):
    if not isinstance(row, dict):
        raise ValueError("Invalid pilot unit")
    visibility = _fields(row.get("visibility", {}), _SIDES.values())
    if any(v not in ("visible", "hidden", "unknown") for v in visibility.values()):
        raise ValueError("Invalid pilot visibility")
    body = _fields(row, _UNIT) if "visible" in visibility.values() else {}
    return dict(body, visibility=visibility)


def _hero(row, players):
    binding = _fields(row, _BINDING)
    slot = binding.get("player_slot")
    if type(slot) is not int or slot not in players:
        raise ValueError("Unregistered player in the pilot frame")
    selected = {**binding, **_unit(row)}
    side = _SIDES[players[slot][0].observer_team]
    if selected["visibility"].get(side) == "visible":
        selected.update(_fields(row, ("entity_name",)))
        evidence = row.get("observer_evidence")
        if evidence is not None:
            selected["observer_evidence"] = _fields(evidence, (*_ENTITY, "selected_handle"))
        if "counters" in row:
            selected["counters"] = _fields(row["counters"], _COUNTERS)
    return selected


def restricted_frames(players, frames):
    """Copy from each possibly reused frame buffer, never the whole row."""
    previous = START - 1
    for row in frames:
        second = row["t"]
        if type(second) is not int:
            raise ValueError("Invalid pilot frame clock")
        if second < START:
            continue
        if not previous < second < STOP:
            raise ValueError("Out-of-order or out-of-window pilot frame")
        previous = second
        frame = _fields(row, ("t", "tick", "net_tick", "status"))
        if frame.get("status") == "observed":
            if type(row.get("heroes")) is not list:
                raise ValueError("Missing pilot hero channel")
            frame["heroes"] = [_hero(h, players) for h in row["heroes"]]
            for key in ("units", "camps"):
                rows = row.get(key)
                if rows is not None:
                    if type(rows) is not list:
                        raise ValueError("Invalid pilot observation channel")
                    frame[key] = [_unit(r) if key == "units" else _fields(r, _CAMP) for r in rows]
        elif frame.get("status") != "missing_entity_manager":
            raise ValueError("Invalid pilot frame status")
        yield frame


def restricted_receipts(players, events, post_game_tick):
    """Only own qualifying channels. Death receipts remain unbound in this rehearsal."""
    observers = {p.npc_name: _SIDES[p.observer_team] for p, _ in players.values()}
    for event in events:
        t = event["t"]
        if type(t) is not int:
            raise ValueError("Invalid pilot receipt second")
        if not START <= t < STOP:
            continue
        tick = event["tick"]
        if type(tick) is not int or tick < 0:
            raise ValueError("Invalid pilot receipt tick")
        if tick >= post_game_tick:
            continue
        kind = event["log_type"]
        header = dict(t=t, tick=tick, log_type=kind)
        if kind == "DAMAGE":
            if not any(event.get("visible_" + side) is True for side in _SIDES.values()):
                continue
            side = observers.get(event.get("attacker_name"))
            if side is None or event.get("visible_" + side) is not True:
                continue
            header["visible_" + side] = True
            yield {**header, **_fields(event, ("value", *_ATTACKER, *_TARGET))}
        elif kind == "GOLD":
            reason = event.get("gold_reason")
            if type(reason) is not int or reason not in GOLD:
                continue
            # Keep an unassigned recipient unknown to all applicable observers.
            yield {**header, **_fields(event, ("value", "gold_reason", *_TARGET))}
