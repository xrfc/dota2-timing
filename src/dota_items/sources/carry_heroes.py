"""Packet-end primary hero snapshots for the opening lane decision study.

Call sample with the pause-adjusted 30-Hz native tick. Role evidence uses up to
30 distinct one-second observations available at the snapshot; rank only primary
human heroes with 8 safe-side observations, two eligible teammates and a two-LH lead.
A role describes observed laning and farm allocation, not a known official position.
"""

from collections import Counter, defaultdict

from .gem_camp_evidence import TEAM_CLASSES, _number, _observers, _unique_entity
from .projectile_flights import entity_ref, xy

SAMPLE_PERIOD = 6
TICKS_PER_SECOND = 30


def _counter(team_data, slot, field):
    if team_data is None:
        return None
    value = team_data.get(f"m_vecDataTeam.{slot:04d}.{field}")
    return value if type(value) is int and value >= 0 else None


def _visibility(hero, teams):
    index = hero.get_index()
    field = f"m_bNPCVisibleState.{index >> 6:04d}"
    visible, unknown = [], []
    for team, entity in teams.items():
        word = entity.get(field) if entity is not None else None
        if type(word) is not int or not 0 <= word < (1 << 64):
            unknown.append(team)
        elif word & (1 << (index & 63)):
            visible.append(team)
    return visible, unknown


def _controller_binding(hero, resource, index, controllers):
    """Require roster selection and a unique agreeing human controller; never expose account IDs."""
    if len(controllers) != 1:
        return None, None
    ctrl = controllers[0]
    prefix = f"m_vecPlayerData.{index:04d}."
    bot = resource.get(prefix + "m_bIsBot")
    if bot is True:
        return ctrl, False
    account = resource.get(prefix + "m_iPlayerSteamID")
    hero_pid = hero.get("m_iPlayerID")
    if (
        bot is False
        and type(account) is int
        and account > 0
        and account == ctrl.get("m_steamID")
        and type(hero_pid) is int
        and hero_pid == ctrl.get("m_nPlayerID")
        and hero.get("m_iTeamNum") == ctrl.get("m_iTeamNum")
    ):
        return ctrl, True
    return ctrl, None


def _heroes(parser):
    em = parser.entity_manager
    if em is None:
        return []
    active = list(em.all_active())
    resource = _unique_entity(active, ("CDOTA_PlayerResource",))
    if resource is None:
        return []
    teams = {
        t: _unique_entity(active, TEAM_CLASSES[name]) for t, name in ((2, "radiant"), (3, "dire"))
    }
    controllers = defaultdict(list)
    for entity in active:
        if entity.get_class_name() == "CDOTAPlayerController":
            controllers[entity.get("m_hAssignedHero")].append(entity)
    names = parser.string_tables.get_by_name("EntityNames")
    selected = _observers(em, active, names)
    result = []
    for name, (identity, evidence) in sorted(selected.items()):
        team, slot, index = (identity[k] for k in ("team", "slot", "resource_index"))
        handle = evidence["selected_handle"]
        hero = em.find_by_handle(handle)
        ctrl, human = _controller_binding(hero, resource, index, controllers.get(handle, []))
        vis, unseen = _visibility(hero, teams)
        life = hero.get("m_lifeState")
        state = hero.get("m_iAttackCapabilities")
        facing = hero.get("CBodyComponent.m_angRotation")
        row = {
            "id": entity_ref(hero),
            "hero": name,
            "team": team,
            "slot": slot,
            "player_slot": slot + (128 if team == 3 else 0),
            "resource_index": index,
            "player_id": hero.get("m_iPlayerID"),
            "controller_id": entity_ref(ctrl) if ctrl else None,
            "controller_index": ctrl.get_index() if ctrl else None,
            "human": human,
            "xy": xy(hero),
            "facing_deg": facing[1]
            if isinstance(facing, (tuple, list)) and len(facing) == 3
            else None,
            "hp": _number(hero, "m_iHealth"),
            "max_hp": _number(hero, "m_iMaxHealth"),
            "alive": life == 0 if type(life) is int and life in (0, 1, 2) else None,
            "visible_to": vis,
            "visibility_unknown_for": unseen,
            "ranged": state == 2 if type(state) is int and state in (1, 2) else None,
            "damage_min": _number(hero, "m_iDamageMin"),
            "damage_max": _number(hero, "m_iDamageMax"),
            "damage_bonus": _number(hero, "m_iDamageBonus"),
            "attack_range": _number(hero, "m_iAttackRange"),
            "base_attack_time": _number(hero, "m_flBaseAttackTime"),
            "attack_interval": None,  # Base attack time excludes attack speed modifiers.
            "last_attack_time": _number(hero, "m_flLastAttackTime"),
            "lh": _counter(teams[team], slot, "m_iLastHitCount"),
            "dn": _counter(teams[team], slot, "m_iDenyCount"),
        }
        result.append(row)
    return result


def _assign_roles(history, heroes):
    # Match whole_wave_review._actor: side-lane diagonal, observed presence and current LH.
    presence = Counter(hero_id for members in history.values() for hero_id in members)
    for team in (2, 3):
        team_heroes = [h for h in heroes if h["team"] == team]
        ranked = sorted(
            (
                h
                for h in team_heroes
                if h["human"] is True and presence[h["id"]] >= 8 and type(h["lh"]) is int
            ),
            key=lambda h: (-h["lh"], h["id"]),
        )
        clear = len(ranked) >= 2 and ranked[0]["lh"] >= ranked[1]["lh"] + 2
        for h in team_heroes:
            h["safe_side_observations"] = presence[h["id"]]
            h["carry"] = h["id"] == ranked[0]["id"] if clear and h["human"] is True else None


class HeroTracker:
    """Collect at most five packet-end hero frames per native game second."""

    def __init__(self, parser):
        self.parser = parser
        self.frames = []
        self.history = {}
        self.last_raw = None

    def sample(self, tick, raw):
        if type(tick) is not int or type(raw) is not int:
            raise ValueError("Hero sample requires integer replay and native clock ticks")
        if self.last_raw is not None:
            if raw < self.last_raw:
                raise ValueError("Hero sample native clock moved backwards")
            if raw // SAMPLE_PERIOD == self.last_raw // SAMPLE_PERIOD:
                return
        self.last_raw = raw
        heroes = _heroes(self.parser)
        second = raw // TICKS_PER_SECOND
        self.history = {s: ids for s, ids in self.history.items() if s > second - 30}
        self.history[second] = {
            h["id"]
            for h in heroes
            if h["human"] is True
            and h["xy"] is not None
            and (h["xy"][0] - h["xy"][1]) * (1 if h["team"] == 2 else -1) > 3000
        }
        _assign_roles(self.history, heroes)
        self.frames.append({"tick": tick, "raw": raw, "heroes": heroes})

    def finish(self):
        return self.frames
