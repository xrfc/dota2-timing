"""Reception-packet evidence of ordinary attacks. No hit or cancellation inference.

Positions and team visibility are from the entity state available when the message
is read, before this packet's entity deltas. visible_to requires both endpoints
where applicable; it is an endpoint visibility check, not a particle FOW audit.
An attack order names its intended target, an ordinary animation does not.
"""

import math

from dota_items.sources.gem_camp_evidence import TEAM_CLASSES
from dota_items.sources.gem_capture_v3 import LANE_CREEPS, NULL_HANDLE
from dota_items.sources.projectile_flights import entity_ref, field, xy

ATTACK_ACTIVITIES = (1503, 1504)
TEAM_NAMES = ((2, "radiant"), (3, "dire"))
INDEX_MASK = (1 << 14) - 1


def _unit(manager, reference, *, index=False):
    if type(reference) is not int or not 0 < reference < NULL_HANDLE:
        return None
    if index and reference > INDEX_MASK:
        return None
    entity = manager.find(reference) if index else manager.find_by_handle(reference)
    return entity if entity is not None and entity.active else None


def _is_actor(entity):
    if entity is None:
        return False
    cls = entity.get_class_name()
    return cls.startswith("CDOTA_Unit_Hero_") or cls in (*LANE_CREEPS, "CDOTA_BaseNPC_Tower")


def _visibility(team_entity, entities):
    if team_entity is None or any(e is None for e in entities):
        return False
    for entity in entities:
        i = entity.get_index()
        word = team_entity.get(f"m_bNPCVisibleState.{i >> 6:04d}")
        if type(word) is not int or not 0 <= word < 2**64 or not (word & (1 << (i & 63))):
            return False
    return True


def _number(msg, key):
    value = field(msg, key)
    return value if type(value) in (int, float) and math.isfinite(value) and value >= 0 else None


class AttackTracker:
    def __init__(self, parser):
        from gem.proto import dota_usermessages_pb2 as d

        self.parser = parser
        names = (
            "TE_Projectile",
            "TE_ProjectileLoc",
            "TE_DestroyProjectile",
            "DodgeTrackingProjectiles",
            "TE_UnitAnimation",
            "TE_UnitAnimationEnd",
            "SpectatorPlayerUnitOrders",
        )
        self.messages = {
            getattr(d, "DOTA_UM_" + n): (n, getattr(d, "CDOTAUserMsg_" + n)) for n in names
        }
        self.rows = []
        self.unstamped = []
        self.handles = {}
        self.team_entities = {}

    def _seen(self, units):
        manager = self.parser.entity_manager
        visible = []
        for team, tag in TEAM_NAMES:
            ent = self.team_entities.get(team)
            if ent is None or not ent.active or manager.find(ent.get_index()) is not ent:
                ent = next(
                    (
                        e
                        for cls in TEAM_CLASSES[tag]
                        if (e := manager.find_by_class_name(cls)) is not None
                    ),
                    None,
                )
                self.team_entities[team] = ent
            if _visibility(ent, units):
                visible.append(team)
        return visible

    def _add(self, kind, source, target, units, **data):
        row = {
            "kind": kind,
            "tick": self.parser.tick,
            "raw": None,
            "visible_to": self._seen(units),
            **data,
        }
        for key, entity in (("source", source), ("target", target)):
            row[f"{key}_id"] = entity_ref(entity) if entity is not None else None
            row[f"{key}_team"] = entity.get("m_iTeamNum") if entity is not None else None
            row[f"{key}_class"] = entity.get_class_name() if entity is not None else None
        self.rows.append(row)
        self.unstamped.append(row)
        return row

    def _retire(self, handle, reason):
        entry = self.handles.pop(handle, None)
        if entry is None:
            return
        launch, source_handle, target_handle = entry
        manager = self.parser.entity_manager
        source = _unit(manager, source_handle)
        target = _unit(manager, target_handle)
        row = self._add(
            reason, source, target, (source, target), handle=handle, launch_id=launch["launch_id"]
        )
        # A released entity may already be gone: the original projectile handle
        # still identifies its launch generation, but no current visibility follows.
        for key in (
            "source_id",
            "source_class",
            "source_team",
            "target_id",
            "target_class",
            "target_team",
        ):
            row[key] = launch[key]

    def _projectile(self, msg):
        manager = self.parser.entity_manager
        handle = field(msg, "handle")
        self._retire(handle, "projectile_reuse")
        if field(msg, "is_attack") is not True:
            return
        source_handle, target_handle = field(msg, "source"), field(msg, "target")
        source, target = _unit(manager, source_handle), _unit(manager, target_handle)
        if not _is_actor(source) and not _is_actor(target):
            return
        a, b = (
            xy(source) if source is not None else None,
            xy(target) if target is not None else None,
        )
        distance = math.dist(a, b) if a is not None and b is not None else None
        speed = _number(msg, "move_speed")
        row = self._add(
            "projectile",
            source,
            target,
            (source, target),
            handle=handle,
            launch_id=len(self.rows),
            wire_launch_tick=field(msg, "launch_tick"),
            source_xy=a,
            target_xy=b,
            speed=speed,
            distance=distance,
            travel_s=distance / speed if distance is not None and speed else None,
        )
        if handle is not None:
            self.handles[handle] = row, source_handle, target_handle

    def _order(self, msg):
        manager = self.parser.entity_manager
        order = field(msg, "order_type")
        if order not in (4, 10, 21):
            return
        target = _unit(manager, field(msg, "target_index"), index=True) if order == 4 else None
        controller = _unit(manager, field(msg, "entindex"), index=True)
        assigned = None
        if controller is not None and controller.get_class_name() == "CDOTAPlayerController":
            assigned = _unit(manager, controller.get("m_hAssignedHero"))
        for i in msg.units:
            source = _unit(manager, i, index=True)
            if not _is_actor(source):
                continue
            row = self._add(
                "attack_order" if order == 4 else "stop_order",
                source,
                target,
                (source, target) if order == 4 else (source,),
                order_type=order,
                queue=field(msg, "queue"),
                own_hero_order=source is assigned,
            )
            # The opponent cannot observe a spectator's player-command stream.
            row["visible_to"] = [
                t for t in row["visible_to"] if t == row["source_team"] and source is assigned
            ]

    def message(self, kind, body):
        message = self.messages.get(kind)
        if message is None or self.parser.entity_manager is None:
            return
        name, typ = message
        msg = typ.FromString(body)
        if name in ("TE_Projectile", "TE_ProjectileLoc"):
            self._projectile(msg)
        elif name == "TE_DestroyProjectile":
            self._retire(field(msg, "handle"), "projectile_end")
        elif name == "DodgeTrackingProjectiles":
            target = _unit(self.parser.entity_manager, field(msg, "entindex"), index=True)
            if target is not None:
                self._add(
                    "projectile_dodge",
                    None,
                    target,
                    (target,),
                    attacks_only=field(msg, "attacks_only"),
                )
        elif name == "SpectatorPlayerUnitOrders":
            self._order(msg)
        else:
            source = _unit(self.parser.entity_manager, field(msg, "entity"))
            if not _is_actor(source):
                return
            if name == "TE_UnitAnimationEnd":
                self._add("animation_end", source, None, (source,), snap=field(msg, "snap"))
            elif field(msg, "activity") in ATTACK_ACTIVITIES:
                self._add(
                    "attack_animation",
                    source,
                    None,
                    (source,),
                    activity=msg.activity,
                    castpoint_s=_number(msg, "castpoint"),
                    playback_rate=_number(msg, "playbackrate"),
                )

    def sample(self, tick, raw):
        """Stamp events only against their own packet; ties carry no causal ordering."""
        for row in self.unstamped:
            if row["tick"] == tick and type(raw) is int:
                row["raw"] = raw
        self.unstamped.clear()

    def finish(self):
        return sorted(self.rows, key=lambda row: row["tick"])
