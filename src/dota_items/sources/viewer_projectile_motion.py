"""Capture Source 2 linear projectile motion fields and observed handle boundaries."""

import math
import re


def _field(message, name):
    # Proto2 accessor defaults conflate an absent component with an explicit zero.
    return getattr(message, name) if message.HasField(name) else None


def _creation(message):
    fields = {
        "x": _field(message.origin, "x"),
        "y": _field(message.origin, "y"),
        "vx": _field(message.velocity, "x"),
        "vy": _field(message.velocity, "y"),
        "ax": _field(message.acceleration, "x"),
        "ay": _field(message.acceleration, "y"),
        "distance": _field(message, "distance"),
        "max_speed": _field(message, "max_speed"),
        "fow_radius": _field(message, "fow_radius"),
    }
    if any(v is not None and not math.isfinite(v) for v in fields.values()):
        raise ValueError("Non-finite projectile motion field")
    return {
        **fields,
        "handle": _field(message, "handle"),
        "entindex": _field(message, "entindex"),
        "sticky_fow_reveal": _field(message, "sticky_fow_reveal"),
    }


def _inner_messages(data):
    from gem.binary.reader import BitReader

    reader = BitReader(data)
    ordinal = 0
    while reader.rem_bits() >= 8:
        kind = reader.read_ubit_var()
        payload = reader.read_bytes(reader.read_varuint32())
        ordinal += 1
        yield ordinal, kind, payload


def scan_projectile_motion(path, *, match_id, game_build, terminal_packet, post_game_tick):
    """Read a pinned demo through its registered wire capture's final completed packet.

    A create with an already observed handle bounds the previous use. The capture end
    only censors an unclosed record. The caller supplies the verified capture horizon.
    """
    from gem.binary.stream import DemoStream
    from gem.proto import demo_pb2 as demo
    from gem.proto import dota_usermessages_pb2 as dota
    from gem.proto import netmessages_pb2 as net

    if (
        any(type(v) is not int or v <= 0 for v in (match_id, game_build, terminal_packet))
        or type(post_game_tick) is not int
        or post_game_tick < 0
    ):
        raise ValueError("Invalid replay identity or terminal packet")
    file_ids, builds = set(), set()
    packet, end_tick, previous_tick = 0, None, None
    rows, open_handles = [], {}
    unkeyed_destroys = 0

    def close(row, boundary):
        row["close"] = boundary
        row["unkeyed_destroy_while_open"] = unkeyed_destroys > row.pop("_unkeyed_before")

    with DemoStream(path) as stream:
        for tick, kind, payload in stream:
            if kind == demo.DEM_FileInfo:
                file_ids.add(demo.CDemoFileInfo.FromString(payload).game_info.dota.match_id)
            if kind == demo.DEM_FullPacket:
                full = demo.CDemoFullPacket.FromString(payload)
                if not full.HasField("packet"):
                    continue
                data = full.packet.data
            elif kind in (demo.DEM_Packet, demo.DEM_SignonPacket):
                data = demo.CDemoPacket.FromString(payload).data
            else:
                continue
            packet += 1
            if packet > terminal_packet:
                continue
            if previous_tick is not None and tick < previous_tick:
                raise ValueError("Out-of-order projectile packet clock")
            previous_tick = tick
            if packet == terminal_packet:
                end_tick = tick
            for inner, msg_type, body in _inner_messages(data):
                if msg_type == net.svc_ServerInfo:
                    directory = net.CSVCMsg_ServerInfo.FromString(body).game_dir
                    build = re.search(r"/dota_v(\d+)/", directory)
                    if not build:
                        raise ValueError("Missing projectile replay server build")
                    builds.add(int(build[1]))
                    continue
                envelope = "direct"
                if msg_type == net.svc_UserMessage:
                    wrapper = net.CSVCMsg_UserMessage.FromString(body)
                    msg_type, body, envelope = wrapper.msg_type, wrapper.msg_data, "wrapped"
                if msg_type not in (
                    dota.DOTA_UM_CreateLinearProjectile,
                    dota.DOTA_UM_DestroyLinearProjectile,
                ):
                    continue
                stamp = dict(
                    tick=tick, packet_ordinal=packet, inner_ordinal=inner, envelope=envelope
                )
                if msg_type == dota.DOTA_UM_DestroyLinearProjectile:
                    handle = _field(
                        dota.CDOTAUserMsg_DestroyLinearProjectile.FromString(body), "handle"
                    )
                    if handle is None:
                        unkeyed_destroys += 1
                    elif handle in open_handles:
                        close(open_handles.pop(handle), {**stamp, "reason": "destroy"})
                    continue
                row = {
                    **stamp,
                    **_creation(dota.CDOTAUserMsg_CreateLinearProjectile.FromString(body)),
                    "_unkeyed_before": unkeyed_destroys,
                }
                handle = row["handle"]
                if handle is not None:
                    if handle in open_handles:
                        close(open_handles[handle], {**stamp, "reason": "handle_reuse"})
                    open_handles[handle] = row
                rows.append(row)
    if file_ids != {match_id} or builds != {game_build} or end_tick != post_game_tick:
        raise ValueError("Projectile replay identity or terminal packet mismatch")
    for row in rows:
        if "close" not in row:
            close(
                row,
                dict(
                    tick=end_tick,
                    packet_ordinal=terminal_packet,
                    inner_ordinal=None,
                    envelope=None,
                    reason="capture_end",
                ),
            )
    return rows
