"""Additional pre-update evidence for the existing bounded review. Never emit player keys."""

from .carry_journey_replay import START, STOP, TRAVEL, _history, _play, _schedule
from .carry_macro_replay import FIELDS, _Clock, _parser_type
from .gem_camp_evidence import TEAM_CLASSES, _unique_entity, _unit
from .gem_capture_v3 import BUILDINGS, NULL_HANDLE, _name
from .review_study_capture import EVENT_FIELDS

BOSS = "CDOTA_Unit_Roshan"
# This is a bounded recognition list, not a claim to know every hero's movement options.
MOBILITY = {
    "scroll": ("item_tpscroll",),
    "travel": TRAVEL[1:],
    "dagger": (
        "item_blink",
        "item_overwhelming_blink",
        "item_arcane_blink",
        "item_swift_blink",
    ),
    "push": ("item_force_staff", "item_hurricane_pike"),
    "blink": ("antimage_blink", "queenofpain_blink"),
    "point": (
        "faceless_void_time_walk",
        "morphling_waveform",
        "void_spirit_astral_step",
        "storm_spirit_ball_lightning",
        "pangolier_swashbuckle",
        "sandking_burrowstrike",
        "mirana_leap",
        "magnataur_skewer",
        "slark_pounce",
        "monkey_king_tree_dance",
    ),
    "target": (
        "phantom_assassin_phantom_strike",
        "riki_blink_strike",
        "chaos_knight_reality_rift",
        "marci_rebound",
        "spirit_breaker_charge_of_darkness",
        "ember_spirit_activate_fire_remnant",
    ),
    "global": (
        "furion_teleportation",
        "dawnbreaker_solar_guardian",
        "wisp_relocate",
        "spectre_haunt",
        "spectre_shadow_step",
        "spectre_reality",
        "underlord_dark_rift",
    ),
}
CLASSES = {name: k for k, names in MOBILITY.items() for name in names}
FIELDS_BY_KEY = {
    "cooldown": "m_fCooldown",
    "charges": "m_iCurrentCharges",
    "ability_charges": "m_nAbilityCurrentCharges",
    "cost": "m_iManaCost",
    "range": "m_iCastRange",
    "activated": "m_bActivated",
    "level": "m_iLevel",
    "hidden": "m_bHidden",
    "phase": "m_bInAbilityPhase",
}


def _slot(em, names, hero, slot, *, item):
    field = "m_hItems" if item else "m_hAbilities"
    handle = hero.get(f"{field}.{slot:04d}")
    if not item and handle in (None, NULL_HANDLE):
        handle = hero.get(f"m_vecAbilities.{slot:04d}")
    if handle in (None, NULL_HANDLE):
        return None if handle == NULL_HANDLE else "absent"
    obj = em.find_by_handle(handle)
    name = _name(obj, names) if obj is not None else None
    if name is None:
        return "unresolved"
    kind = CLASSES.get(name)
    if not kind:
        return None
    return dict(
        family=kind,
        item=item,
        slot=slot,
        handle=handle,
        entity=(obj.get_index(), obj.get_serial()),
        **{key: obj.get(source) for key, source in FIELDS_BY_KEY.items()},
    )


def _equipment(em, names, hero):
    out, missing = [], set()
    for item, size in ((True, 17), (False, 32)):
        for slot in range(size):
            observed = _slot(em, names, hero, slot, item=item)
            if isinstance(observed, dict):
                out.append(observed)
            elif observed is not None and item and slot in (*range(6), 15):
                missing.add(slot)
    return dict(
        moves=out,
        unknown_slots=sorted(missing),
        speed=hero.get("m_iMoveSpeed"),
        state=hero.get("m_nUnitState64"),
    )


def _extra(parser, frame):
    em = parser.entity_manager
    units = list(em.all_active())
    names = parser.string_tables.get_by_name("EntityNames")
    index = {e.get_index(): e for e in units}
    for hero in frame["heroes"].values():
        entity = index[hero["entity_index"]]
        if entity.get_serial() != hero["entity_serial"]:
            raise ValueError("Response sample changed generation")
        hero["movement"] = _equipment(em, names, entity)
    sides = {k: _unique_entity(units, v) for k, v in TEAM_CLASSES.items()}
    unames = parser.string_tables.get_by_name("UnitNames")
    goals = []
    for entity in units:
        if entity.get_class_name() not in (*BUILDINGS, BOSS):
            continue
        row = _unit(entity, sides, names, unames)
        goals.append({k: row[k] for k in (*FIELDS, "max_health")})
    frame["objectives"] = goals


def capture(payload):
    """Retain the original two-pass clock and the original U8 slice. Extend play only."""
    from gem.parser import ReplayParser

    parser_type = _parser_type(ReplayParser)
    clock = _Clock(parser_type(payload))
    identity, mapping, window = _schedule(clock)
    parser = parser_type(payload)
    replay = _Clock(parser)
    ticks = {tick: (sec, net) for sec, tick, net in window}
    history, frames, events, observed = {}, {}, [], {}
    interest = ("GOLD", "DAMAGE", "DEATH", "ITEM", "ABILITY")

    def sample(net):
        tick = parser.tick
        if tick not in ticks:
            return
        t, expected = ticks[tick]
        if net != expected:
            raise ValueError("Mismatched native response clock")
        if t in observed:
            return
        observed[t] = tick
        if t < START:
            history[t] = _history(parser)
        else:
            frames[t] = _play(parser, t)
            _extra(parser, frames[t])

    def combat(entry):
        if entry.log_type not in interest:
            return
        if entry.tick not in mapping:
            raise ValueError("Missing native reception tick")
        t = mapping[entry.tick][0]
        if not START <= t < STOP:
            return
        if (
            entry.log_type in ("ITEM", "ABILITY")
            and getattr(entry, "inflictor_name", None) not in CLASSES
        ):
            return
        values = {k: getattr(entry, k, None) for k in EVENT_FIELDS}
        events.append(dict(t=t, tick=entry.tick, **values))

    parser.on_tick_start(sample)
    parser.on_combat_log_entry(combat)
    if (
        _schedule(replay) != (identity, mapping, window)
        or replay.starts != clock.starts
        or replay.ends != clock.ends
        or list(observed.items()) != [(t, tick) for t, tick, _ in window]
    ):
        raise ValueError("Response clock changed across passes")
    return history, frames, events
