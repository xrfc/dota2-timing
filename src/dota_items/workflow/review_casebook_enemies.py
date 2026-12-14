"""Decision-time enemy contacts from the opposing team's own recorded vision."""

from collections import defaultdict

from dota_items.data.review_study_projection import _life_state, world_position
from dota_items.workflow.review_study_processing import _frames

OPPONENT_VIEW = {2: "dire", 3: "radiant"}


def _enemy_lineups(roster):
    """The capture's validated native slot identities determine each enemy list."""
    slots = set()
    enemies = {"radiant": [], "dire": []}
    for hero, (team, slot) in sorted(roster.items(), key=lambda pair: pair[1][1]):
        if (
            team not in OPPONENT_VIEW
            or slot not in (range(5) if team == 2 else range(128, 133))
            or slot in slots
        ):
            raise ValueError("Invalid enemy roster identity")
        slots.add(slot)
        enemies[OPPONENT_VIEW[team]].append(hero)
    if any(len(lineup) != 5 for lineup in enemies.values()):
        raise ValueError("The native roster must contain both full teams")
    return enemies


def read_enemy_contacts(frame_path, roster, requests):
    """Read a bound match archive once, ending at the last requested tick.

    frame_path and roster must come from the registered capture. Each request
    specifies its decision t, tick and observer_team. A last_seen position is
    the latest sampled observation of a *living*, located, visible enemy from
    that observer. Hidden state never updates either life or coordinates.
    """
    enemies = _enemy_lineups(roster)
    pending = defaultdict(list)
    for ident, req in requests.items():
        if (
            type(req["t"]) is not int
            or req["t"] < 0
            or type(req["tick"]) is not int
            or req["observer_team"] not in enemies
        ):
            raise ValueError("Invalid decision time or observer team")
        pending[req["t"]].append((ident, req))
    if not pending:
        return {}
    last_decision = max(pending)
    start = None
    previous_t = previous_tick = -1
    latest = {}
    result = {}
    for frame in _frames(frame_path):
        t, tick = frame["t"], frame["tick"]
        if type(t) is not int or type(tick) is not int or t <= previous_t or tick <= previous_tick:
            raise ValueError("Enemy observation samples must increase in seconds and ticks")
        if t > last_decision:
            break
        previous_t, previous_tick = t, tick
        if start is None:
            start = t
        current = {}
        if frame["status"] == "observed":
            for row in frame["heroes"]:
                hero, team, slot = row["hero"], row["team"], row["player_slot"]
                if hero in current or roster.get(hero) != (team, slot):
                    raise ValueError("Enemy frame roster differs from the original capture")
                view = OPPONENT_VIEW[team]
                visibility = row.get("visibility", {}).get(view, "unknown")
                if visibility not in ("visible", "hidden", "unknown"):
                    raise ValueError("Invalid team visibility flag")
                life = "unknown"
                if visibility == "visible":
                    # A dying animation or a missing/inconsistent state does not certify death.
                    life = {0: "alive", 2: "dead"}.get(_life_state(row), "unknown")
                    position = world_position(row) if life == "alive" else None
                    if position is not None:
                        latest[hero] = dict(t=t, tick=tick, x=position[0], y=position[1])
                current[hero] = visibility, life
        for ident, req in pending.pop(t, ()):
            if req["tick"] != tick or frame["status"] != "observed":
                raise ValueError("Enemy observations and decision tick differ")
            view = req["observer_team"]
            contacts = []
            for hero in enemies[view]:
                visibility, life = current.get(hero, ("unknown", "unknown"))
                old = latest.get(hero)
                contacts.append(
                    dict(
                        hero=hero,
                        visibility=visibility,
                        life=life,
                        last_seen=dict(old, age_seconds=t - old["t"]) if old is not None else None,
                    )
                )
            result[ident] = dict(
                window_start=start, t=t, tick=tick, observer_team=view, enemies=contacts
            )
        if t == last_decision:
            if not pending:
                return result
            break
    raise ValueError("Enemy history is missing a registered decision second")
