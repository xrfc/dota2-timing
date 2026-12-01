"""Read linear-projectile creation records from Source 2 packets, in wire order."""

import math
import re


def _value(message, name):
    return getattr(message, name) if message.HasField(name) else None


def _projectile(payload, tick, packet, inner, envelope):
    from gem.proto.dota_usermessages_pb2 import CDOTAUserMsg_CreateLinearProjectile

    msg = CDOTAUserMsg_CreateLinearProjectile.FromString(payload)
    x, y = (_value(msg.origin, name) for name in ("x", "y"))
    radius = _value(msg, "fow_radius")
    if any(v is not None and not math.isfinite(v) for v in (x, y, radius)):
        raise ValueError("Non-finite projectile evidence")
    return dict(
        tick=tick,
        packet_ordinal=packet,
        inner_ordinal=inner,
        envelope=envelope,
        x=x,
        y=y,
        fow_radius=radius,
        handle=_value(msg, "handle"),
    )


def scan_projectiles(path, *, match_id, game_build, terminal_packet, post_game_tick):
    from gem.binary.reader import BitReader
    from gem.binary.stream import DemoStream
    from gem.proto.demo_pb2 import CDemoFileInfo, CDemoFullPacket, CDemoPacket
    from gem.proto.dota_usermessages_pb2 import DOTA_UM_CreateLinearProjectile
    from gem.proto.netmessages_pb2 import CSVCMsg_ServerInfo, CSVCMsg_UserMessage

    rows, ids, builds = [], [], []
    packet, terminal_tick = 0, None
    with DemoStream(path) as stream:
        for tick, kind, payload in stream:
            if kind == 2:
                ids.append(CDemoFileInfo.FromString(payload).game_info.dota.match_id)
            if kind == 13:
                full = CDemoFullPacket.FromString(payload)
                if not full.HasField("packet"):
                    continue
                data = full.packet.data
            elif kind in (7, 8):
                data = CDemoPacket.FromString(payload).data
            else:
                continue
            packet += 1
            if packet == terminal_packet:
                terminal_tick = tick
            if packet > terminal_packet:
                continue
            reader = BitReader(data)
            ordinal = 0
            while reader.rem_bits() >= 8:
                msg_type = reader.read_ubit_var()
                inner = reader.read_bytes(reader.read_varuint32())
                ordinal += 1
                if msg_type == 40:
                    game_dir = CSVCMsg_ServerInfo.FromString(inner).game_dir
                    build = re.search(r"/dota_v(\d+)/", game_dir)
                    if build:
                        builds.append(int(build[1]))
                envelope = "direct"
                if msg_type == 72:
                    wrapper = CSVCMsg_UserMessage.FromString(inner)
                    msg_type, inner, envelope = wrapper.msg_type, wrapper.msg_data, "wrapped"
                if msg_type == DOTA_UM_CreateLinearProjectile:
                    rows.append(_projectile(inner, tick, packet, ordinal, envelope))
    if set(ids) != {match_id} or set(builds) != {game_build} or terminal_tick != post_game_tick:
        raise ValueError("Projectile replay identity or terminal packet mismatch")
    return rows
