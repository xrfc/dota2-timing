"""Bounded native evidence for the same local fixture. No identifier is exported."""

from .carry_macro_replay import START, STOP, _Clock, _frame, _parser_type
from .gem_camp_evidence import TEAM_CLASSES, _number, _observers, _position, _unique_entity
from .review_study_capture import COUNTERS, EVENT_FIELDS
from .review_study_clock import _index

HISTORY = 60
ROLE_AT = 900
TRAVEL = ("item_tpscroll", "item_travel_boots", "item_travel_boots_2")


def _history(parser):
    """Selection and lane history only. No purchases, combat, gold or neutral units."""
    em = parser.entity_manager
    names = parser.string_tables.get_by_name("EntityNames")
    result = {}
    for name, (identity, ref) in _observers(em, list(em.all_active()), names).items():
        hero = em.find_by_handle(ref["selected_handle"])
        team = identity["team"]
        result[name] = dict(
            team=team,
            player_slot=identity["slot"] + (128 if team == 3 else 0),
            resource_index=identity["resource_index"],
            life_state=hero.get("m_lifeState"),
            health=_number(hero, "m_iHealth"),
            x=_position(hero, "x"),
            y=_position(hero, "y"),
        )
    return result


def _play(parser, t):
    """Supplement the prior observation only inside [600,1500). Last hits at 15:00 only."""
    row = _frame(parser, t)
    active = list(parser.entity_manager.all_active())
    index = {e.get_index(): e for e in active}
    teams = {}
    if t == ROLE_AT:
        teams = {
            side: _unique_entity(active, TEAM_CLASSES[key])
            for side, key in ((2, "radiant"), (3, "dire"))
        }
    for hero in row["heroes"].values():
        entity = index[hero["entity_index"]]
        if entity.get_serial() != hero["entity_serial"]:
            raise ValueError("Selection changed during sampling")
        hero["max_health"] = _number(entity, "m_iMaxHealth")
        hero["mana"] = _number(entity, "m_flMana")
        hero["max_mana"] = _number(entity, "m_flMaxMana")
        if t == ROLE_AT:
            side = teams[hero["team"]]
            slot = hero["player_slot"] % 128
            field = f"m_vecDataTeam.{slot:04d}.{COUNTERS['last_hits']}"
            hero["counters"]["last_hits"] = None if side is None else side.get(field)
    row["fountains"] = [
        dict(team=e.get("m_iTeamNum"), x=_position(e, "x"), y=_position(e, "y"))
        for e in active
        if e.get_class_name() == "CDOTA_Unit_Fountain"
    ]
    return row


def _schedule(clock):
    # Keep the existing parser build, native pause clock and verified terminal checks.
    identity, mapping, interval = clock.run()
    _, selected, _ = _index(clock.starts, clock.ends, identity)
    window = [r for r in selected if HISTORY <= r[0] < STOP]
    if [r[0] for r in window] != list(range(HISTORY, STOP)) or window[
        START - HISTORY :
    ] != interval:
        raise ValueError("Incomplete native role or route schedule")
    return identity, mapping, window


def capture(payload):
    """Decode twice in memory. Only the requested seconds and fields enter the data layer."""
    from gem.parser import ReplayParser

    parser_type = _parser_type(ReplayParser)
    clock = _Clock(parser_type(payload))
    identity, mapping, window = _schedule(clock)
    parser = parser_type(payload)
    replay = _Clock(parser)
    ticks = {tick: (sec, net) for sec, tick, net in window}
    history, frames, events, observed = {}, {}, [], {}

    def sample(net):
        tick = parser.tick
        if tick not in ticks:
            return
        t, expected = ticks[tick]
        if net != expected:
            raise ValueError("Native sampling time differs")
        if t in observed:
            return
        observed[t] = tick
        if t < START:
            history[t] = _history(parser)
        else:
            frames[t] = _play(parser, t)

    def combat(entry):
        tick = entry.tick
        if tick not in mapping:
            if entry.log_type in ("GOLD", "DAMAGE", "DEATH", "ITEM"):
                raise ValueError("Unmapped combat record")
            return
        t = mapping[tick][0]
        if not START <= t < STOP:
            return
        if entry.log_type == "ITEM":
            if getattr(entry, "inflictor_name", None) not in TRAVEL:
                return
        elif entry.log_type not in ("GOLD", "DAMAGE", "DEATH"):
            return
        fields = {k: getattr(entry, k, None) for k in EVENT_FIELDS}
        events.append(dict(t=t, tick=tick, **fields))

    parser.on_tick_start(sample)
    parser.on_combat_log_entry(combat)
    if (
        _schedule(replay) != (identity, mapping, window)
        or clock.starts != replay.starts
        or clock.ends != replay.ends
        or list(observed.items()) != [(t, tick) for t, tick, _ in window]
    ):
        raise ValueError("Native schedule or selected roster clock changed across passes")
    return history, frames, events
