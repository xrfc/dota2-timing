"""Decode entity-bound attacks at native tick resolution in registered development replays."""

import gzip
import json
from copy import deepcopy
from functools import lru_cache
from pathlib import Path

from dota_items.contracts.review_study import LIMITS, PATCH, partition_for
from dota_items.data.review_study_artifacts import verified_reference
from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.sources.gem_camp_evidence import _entity_name, _position, verify_compatibility
from dota_items.sources.gem_replay import prepared_demo
from dota_items.sources.review_study_capture import _runtime
from dota_items.sources.review_study_clock import pass_receipt, validate_clock
from dota_items.sources.review_study_decoder import decoder_evidence
from dota_items.storage import file_hash

ROOT = Path(__file__).resolve().parents[3]
STUDY = ROOT / "data/review-study-742a-20261202"
SCRATCH = ROOT / "reports/attack-arrival-20261211/native"
CLOSEOUT = {
    "path": "docs/acceptance/review-study-development-20261203.json",
    "sha256": "002fb5ff31b062be2a2f33a9411948b0f0537e41a656534ac1841b2ea8b50e03",
}
RECEIPT = "data/review-study-742a-20261202/reports/development-models-v2-001/study-receipt.json"
MASK = (1 << 14) - 1
MISSING_HANDLE = (1 << 24) - 1
HISTORY_TICKS = 8 * 30
TRAIL_TICKS = 2 * 30
ACTOR_FIELDS = {
    "last_attack_time": "m_flLastAttackTime",
    "bat": "m_flBaseAttackTime",
    "attack_cap": "m_iAttackCapabilities",
    "activity": "m_NetworkActivity",
    "playback": "CBodyComponent.m_flPlaybackRate",
    "attack_range": "m_iAttackRange",
    "unit_state": "m_nUnitState64",
    "agility": "m_flAgilityTotal",
    "base_agility": "m_flAgility",
    "sequence": "m_NetworkSequenceIndex",
}


def _read(ref, base):
    return parse_source_json(
        read_source_bytes(verified_reference(ref, base), max_bytes=256 * 1024**2)
    )


@lru_cache(maxsize=1)
def _registry():
    ref = _read(CLOSEOUT, ROOT)["report"]["study_receipt"]
    if ref["path"] != RECEIPT:
        raise ValueError("Unexpected development receipt")
    r = _read(ref, ROOT)
    bindings = {b["match_id"]: b for b in r["prepared"]}
    if not (
        r["schema"] == "review-study-app-export/1"
        and r["sample_partition"] == "development"
        and r["evaluation_state"] == "sealed"
        and r["evaluation_receipt"] is None
        and len(bindings) == len(r["prepared"]) == r["matches"] == LIMITS["development_matches"]
        and set(bindings) == set(r["sample_matches"])
        and all(
            b["partition"] == partition_for(mid) == "development" and b["build"] == 6999
            for mid, b in bindings.items()
        )
    ):
        raise ValueError("Arrival review requires registered development sources")
    return bindings, r["protocol_sha256"]


def load_development_sources():
    return deepcopy(list(_registry()[0].values()))


def _source(binding):
    mid = binding["match_id"]
    registry, protocol = _registry()
    if registry.get(mid) != binding:
        raise ValueError("Unregistered replay or source binding")
    base = STUDY / "prepared" / str(mid)
    m = _read(binding["parsed"], base)
    c = _read(binding["capture"], base)
    clock = c["clock"]
    if not (
        m["match_id"] == mid == c["match_id"] == c["parser_evidence"]["match_id"]
        and m["partition"] == "development"
        and m["patch"] == PATCH
        and m["build"] == c["game_build"] == c["parser_evidence"]["game_build"] == 6999
        and m["schema"] == "review-study-preparation/1"
        and m["protocol_sha256"] == protocol
        and all(m[k] == binding[k] for k in ("demo", "capture", "prepared", "metadata"))
        and c["schema"] == "review-study-capture/3"
        and c["sampling"] == "first_tick_start_before_entity_updates"
        and c["event_time_basis"] == "reception_tick"
        and clock["parser"] == c["parser_evidence"]
        and c["second_pass"] == pass_receipt(clock)
        and clock["compat_manifest_sha256"]
        == c["compat_manifest_sha256"]
        == m["compat_manifest_sha256"]
    ):
        raise ValueError("Arrival review source identity mismatch")
    return base, m, c


def _id(entity):
    return f"{entity.get_index()}-{entity.get_serial()}" if entity is not None else None


def _from_handle(handle):
    if type(handle) is not int or not 0 < handle < MISSING_HANDLE:
        return None
    return f"{handle & MASK}-{handle >> 14}"


def _handle(entity_id):
    index, serial = map(int, entity_id.split("-"))
    value = (serial << 14) | index
    if _from_handle(value) != entity_id:
        raise ValueError("Invalid native unit identity")
    return value


def _state(entity):
    if entity is None or not entity.active:
        return None
    yaw = entity.get("CBodyComponent.m_angRotation")
    x, y = (_position(entity, axis) for axis in ("x", "y"))
    return {
        "x": x - 16384 if x is not None else None,
        "y": y - 16384 if y is not None else None,
        "yaw": yaw[1] if isinstance(yaw, (list, tuple)) and len(yaw) == 3 else None,
        "hp": entity.get("m_iHealth"),
        "life": entity.get("m_lifeState"),
    }


def _field(msg, name):
    return (
        getattr(msg, name) if name in msg.DESCRIPTOR.fields_by_name and msg.HasField(name) else None
    )


def _at_index(manager, index):
    return manager.find(index) if type(index) is int and 0 <= index <= MASK else None


def _controller_hero(manager, index):
    c = _at_index(manager, index)
    if c is None or c.get_class_name() != "CDOTAPlayerController":
        return None
    return _from_handle(c.get("m_hAssignedHero"))


def _entity_tag(manager, handle, parser):
    if handle is None or (e := manager.find_by_handle(handle)) is None:
        return {}
    table = parser.string_tables.get_by_name("UnitNames")
    key = e.get("m_iUnitNameStringTableIndex")
    item = None if table is None else table.items.get(key)
    name = item[0] if isinstance(item, tuple) and item else item
    if not isinstance(name, str) or not name:
        name, _, _ = _entity_name(e, parser.string_tables.get_by_name("EntityNames"))
    return {
        "source_class": e.get_class_name(),
        "source_team": e.get("m_iTeamNum"),
        "source_name": name if isinstance(name, str) else None,
    }


class _Window:
    def __init__(self, anchor, row, native_tick, raw_anchor, source):
        self.anchor = anchor
        self.actor_id = f"{row['entity_index']}-{row['entity_serial']}"
        self.actor_handle = _handle(self.actor_id)
        self.target_handle = _handle(anchor["target"])
        self.raw_anchor = raw_anchor
        self.slot = row["slot"]
        self.terminal = self.missing = None
        self.closed = False
        self.shots = {}
        self.out = {k: anchor[k] for k in ("match", "team", "actor", "t", "target", "case_id")}
        self.out.update(
            anchor_tick=native_tick,
            actor_id=self.actor_id,
            frames=[],
            events=[],
            source=source,
            stop_reason="opening_cutoff",
        )

    def near(self, raw):
        return not self.closed and raw >= self.raw_anchor - HISTORY_TICKS

    def tick(self, parser, tick, net, raw, team_entity):
        if not self.near(raw):
            return
        manager = parser.entity_manager
        hero = manager.find_by_handle(self.actor_handle)
        creep = manager.find_by_handle(self.target_handle)
        actor = _state(hero)
        target = _state(creep)
        if actor:
            actor.update({k: hero.get(field) for k, field in ACTOR_FIELDS.items()})
            actor["lh"] = (
                team_entity.get(f"m_vecDataTeam.{self.slot:04d}.m_iLastHitCount")
                if team_entity
                else None
            )
        dt = (raw - self.raw_anchor) / 30
        self.out["frames"].append(
            dict(tick=tick, dt=dt, raw_time=net / 30, actor=actor, creep=target)
        )
        if tick == self.out["anchor_tick"]:
            for actual, recorded in [
                (actor, self.anchor["snapshot"]["actor"]),
                (target, self.anchor["creep"]),
            ]:
                if (
                    not actual
                    or not recorded
                    or any(actual[k] != recorded[k] for k in ("x", "y", "hp"))
                ):
                    raise ValueError("Registered anchor does not match native entity snapshot")
            if actor["attack_range"] != self.anchor["snapshot"]["actor"]["range"]:
                raise ValueError("Registered anchor attack radius differs")
        if raw < self.raw_anchor:
            return
        if target is not None and (target["life"] in (1, 2) or target["hp"] == 0):
            if self.terminal is None:
                self.terminal = raw
        self.missing = (raw if self.missing is None else self.missing) if target is None else None
        if self.terminal is not None and raw - self.terminal >= TRAIL_TICKS:
            self.out["stop_reason"] = "target_death_tail"
            self.closed = True
        elif self.missing is not None and raw - self.missing >= TRAIL_TICKS:
            self.out["stop_reason"] = "target_lost"
            self.closed = True


def _messages():
    from gem.proto import dota_usermessages_pb2 as d

    names = (
        "SpectatorPlayerUnitOrders",
        "TE_Projectile",
        "TE_ProjectileLoc",
        "TE_DestroyProjectile",
        "TE_UnitAnimation",
        "TE_UnitAnimationEnd",
        "OverheadEvent",
        "DodgeTrackingProjectiles",
    )
    return {getattr(d, "DOTA_UM_" + n): (n, getattr(d, "CDOTAUserMsg_" + n)) for n in names}


def _events(name, msg, win, p):
    manager = p.entity_manager
    actor_id, target = win.actor_id, win.anchor["target"]
    if name == "SpectatorPlayerUnitOrders":
        target_id = _id(_at_index(manager, _field(msg, "target_index")))
        controller_id = _controller_hero(manager, _field(msg, "entindex"))
        order_type = _field(msg, "order_type")
        for source_index in msg.units:
            e = _at_index(manager, source_index)
            source = _id(e)
            if source == actor_id or target_id == target and order_type == 4:
                yield dict(
                    kind="order",
                    source_id=source,
                    target_id=target_id,
                    order_type=order_type,
                    actor_order=controller_id == actor_id and source == actor_id,
                    controller_hero_id=controller_id,
                    sequence=_field(msg, "sequence_number"),
                    queue=_field(msg, "queue"),
                    **_entity_tag(manager, _handle(source) if source else None, p),
                )
    elif name.startswith("TE_UnitAnimation"):
        source = _from_handle(_field(msg, "entity"))
        if source in (actor_id, target):
            if name == "TE_UnitAnimationEnd":
                yield dict(kind="animation_end", source_id=source)
            else:
                yield dict(
                    kind="animation",
                    source_id=source,
                    activity=_field(msg, "activity"),
                    castpoint=_field(msg, "castpoint"),
                    playbackrate=_field(msg, "playbackrate"),
                    animation_type=_field(msg, "type"),
                )
    elif name in ("TE_Projectile", "TE_ProjectileLoc"):
        source_handle = _field(msg, "source")
        source = _from_handle(source_handle)
        target_id = _from_handle(_field(msg, "target"))
        if target_id == target or source == actor_id:
            event = dict(
                kind="projectile",
                source_id=source,
                target_id=target_id,
                speed=_field(msg, "move_speed"),
                is_attack=_field(msg, "is_attack"),
                launch_tick=_field(msg, "launch_tick"),
                handle=_field(msg, "handle"),
                **_entity_tag(manager, source_handle, p),
            )
            if event["handle"] is not None:
                win.shots[event["handle"]] = event
            yield event
    elif name == "TE_DestroyProjectile":
        handle = _field(msg, "handle")
        prior = win.shots.pop(handle, None)
        if prior:
            yield dict(
                kind="projectile_end",
                handle=handle,
                source_id=prior["source_id"],
                target_id=prior["target_id"],
            )
    elif name == "DodgeTrackingProjectiles":
        e = _at_index(manager, _field(msg, "entindex"))
        if _id(e) == target:
            yield dict(
                kind="projectile_dodge", target_id=target, attacks_only=_field(msg, "attacks_only")
            )
    elif (
        name == "OverheadEvent"
        and _id(_at_index(manager, _field(msg, "target_entindex"))) == target
    ):
        receiver = _controller_hero(manager, _field(msg, "target_player_entindex"))
        sender = _controller_hero(manager, _field(msg, "source_player_entindex"))
        yield dict(
            kind="overhead",
            target_id=target,
            alert_type=_field(msg, "message_type"),
            value=_field(msg, "value"),
            player_hero_id=receiver,
            source_player_hero_id=sender,
            player_is_actor=receiver == actor_id,
            source_player_is_actor=sender == actor_id,
        )


def _windows(anchors, frames_file, selected, mapping, source):
    by_sec = {sec: (tick, net) for sec, tick, net in selected}
    wanted = {a["t"] for a in anchors}
    rows = {}
    with gzip.open(frames_file, "rb") as stream:
        for line in stream:
            frame = json.loads(line)
            t = frame["t"]
            if t in wanted:
                if (frame["tick"], frame["net_tick"]) != by_sec[t]:
                    raise ValueError("Frame clock differs from registered timeline")
                rows[t] = frame
            if t == max(wanted):
                break
    result = []
    for a in anchors:
        fr = rows[a["t"]]
        row = next(h for h in fr["heroes"] if h["hero"] == a["actor"] and h["team"] == a["team"])
        tag = "radiant" if a["team"] == 2 else "dire"
        target = next(
            (u for u in fr["units"] if f"{u['entity_index']}-{u['entity_serial']}" == a["target"]),
            None,
        )
        if (
            target is None
            or target["team"] == a["team"]
            or target["visibility"][tag] != "visible"
            or row["visibility"][tag] != "visible"
        ):
            raise ValueError("Anchor creep or hero lacks matching allied visibility")
        tick = fr["tick"]
        result.append(_Window(a, row, tick, mapping[tick][2], source))
    return result


def _event_position(manager, identity):
    if identity is None:
        return None
    entity = manager.find_by_handle(_handle(identity))
    if entity is None or not entity.active:
        return None
    x, y = (_position(entity, axis) for axis in ("x", "y"))
    return {"x": x - 16384, "y": y - 16384} if x is not None and y is not None else None


def _wire_row(parser, window, raw, event):
    # Controller hints do not carry a source unit. Never use a player's
    # assigned hero as the actual origin of damage from a spell or an owned unit.
    manager = parser.entity_manager
    return {
        **event,
        "tick": parser.tick,
        "dt": (raw - window.raw_anchor) / 30,
        "source_xy": _event_position(manager, event.get("source_id")),
        "target_xy": _event_position(manager, event.get("target_id")),
    }


def _entity_event(manager, window, event):
    name = event.schema.name
    key = "EntKilled" if name == "last_hit" else "entindex_killed"
    victim, error = event.get_int32(key)
    if error or _id(_at_index(manager, victim)) != window.anchor["target"]:
        return None
    row = {"kind": name, "target_id": window.anchor["target"]}
    if name == "last_hit":
        # PlayerID in this legacy event has separate slot semantics.
        return row
    index, error = event.get_int32("entindex_attacker")
    row["source_id"] = None if error else _id(_at_index(manager, index))
    if name == "entity_hurt":
        value, error = event.get_float32("damage")
        row["value"] = None if error else value
    return row


def _parse(path, parser_type, windows, mapping, last_tick):
    from gem.proto.netmessages_pb2 import CSVCMsg_UserMessage

    messages = _messages()
    team_entities = {}
    sampled = set()

    class AttackParser(parser_type):
        def _dispatch_inner(self, type_id, payload):
            native = mapping.get(self.tick)
            candidates = []
            if native and self.tick <= last_tick and self.entity_manager is not None:
                candidates = [w for w in windows if w.near(native[2])]
            if candidates:
                if type_id == 72:
                    wrapped = CSVCMsg_UserMessage.FromString(payload)
                    type_id_inner, body = wrapped.msg_type, wrapped.msg_data
                else:
                    type_id_inner, body = type_id, payload
                if type_id_inner in messages:
                    name, cls = messages[type_id_inner]
                    msg = cls.FromString(body)
                    for w in candidates:
                        for event in _events(name, msg, w, self):
                            w.out["events"].append(_wire_row(self, w, native[2], event))
            return super()._dispatch_inner(type_id, payload)

    p = AttackParser(str(path))
    p.stop_after_tick(last_tick)

    def sample(net):
        t = p.tick
        if t not in mapping or t in sampled or t > last_tick:
            return
        _, registered, raw = mapping[t]
        if registered != net:
            raise ValueError("Network clock differs from authenticated native tick")
        sampled.add(t)
        for w in windows:
            if not w.near(raw):
                continue
            side = w.anchor["team"]
            if side not in team_entities:
                cls = "CDOTA_DataRadiant" if side == 2 else "CDOTA_DataDire"
                team_entities[side] = p.entity_manager.find_by_class_name(cls)
            w.tick(p, t, net, raw, team_entities[side])
        if all(w.closed for w in windows):
            p.stop_after_tick(t)

    def on_entity_event(event):
        native = mapping.get(p.tick)
        if not native or p.tick > last_tick:
            return
        for w in windows:
            if w.near(native[2]) and (row := _entity_event(p.entity_manager, w, event)):
                w.out["events"].append(_wire_row(p, w, native[2], row))

    for name in ("entity_hurt", "entity_killed", "last_hit"):
        p.on_game_event(name, on_entity_event)
    p.on_tick_start(sample)
    p.parse()
    if p.parse_error is not None:
        raise ValueError(f"Native stream failed: {p.parse_error}")
    if any(w.out["anchor_tick"] not in sampled for w in windows):
        raise ValueError("Replay ended before requested anchors")
    return p


def read_native(binding, anchors):
    """Repeat read-only decoding, retaining the first pre-update state and in-packet messages."""
    if not anchors or any(a["match"] != binding["match_id"] for a in anchors):
        raise ValueError("Expected one registered match and nonempty matched anchors")
    base, manifest, capture = _source(binding)
    mapping, selected = validate_clock(capture["clock"])
    opening = [t for t, (s, _, _) in mapping.items() if 0 <= s < 600]
    frames = verified_reference(manifest["frames"], base)
    archive = verified_reference(manifest["demo"], STUDY / "downloads")
    source = {k: manifest[k]["sha256"] for k in ("demo", "frames", "capture")}
    source["clock"] = capture["clock"]["replay_sha256"]
    windows = _windows(anchors, frames, selected, mapping, source)
    parser_type, runtime = _runtime()
    if verify_compatibility(runtime) != manifest["compat_manifest_sha256"]:
        raise ValueError("Unregistered build 6999 decoder")
    SCRATCH.mkdir(parents=True, exist_ok=True)
    with prepared_demo(archive, SCRATCH) as path:
        if file_hash(path) != source["clock"]:
            raise ValueError("Decompressed replay hash changed")
        p = _parse(path, parser_type, windows, mapping, max(opening))
        if p.match_id != binding["match_id"] or decoder_evidence(p) != capture["decoder_evidence"]:
            raise ValueError("Decoded match or native build schema changed")
    for w in windows:
        if not w.closed and w.out["frames"][-1]["tick"] != max(opening):
            raise ValueError("Missing native end of opening review")
        for e in capture["events"]:
            if (
                e["log_type"] not in ("DEATH", "DAMAGE")
                or e["target_name"] != w.anchor["creep"]["name"]
            ):
                continue
            tick = e["tick"]
            if not w.out["frames"][0]["tick"] <= tick <= w.out["frames"][-1]["tick"]:
                continue
            if tick not in mapping:
                continue
            w.out["events"].append(
                dict(
                    kind="combat",
                    tick=tick,
                    dt=(mapping[tick][2] - w.raw_anchor) / 30,
                    attacker=e["attacker_name"],
                    target_name=e["target_name"],
                    log_type=e["log_type"],
                    value=e.get("value"),
                    inflictor=e.get("inflictor_name"),
                )
            )
        w.out["events"].sort(key=lambda e: e["tick"])
    return [w.out for w in windows]
