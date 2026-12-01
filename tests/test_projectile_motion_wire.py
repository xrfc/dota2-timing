"""Exercise the motion scanner on real protobuf packets in small synthetic .dem streams."""

import pytest

from dota_items.sources.viewer_projectile_motion import scan_projectile_motion

demo = pytest.importorskip("gem.proto.demo_pb2")
dota = pytest.importorskip("gem.proto.dota_usermessages_pb2")
net = pytest.importorskip("gem.proto.netmessages_pb2")
CREATE = dota.DOTA_UM_CreateLinearProjectile
DESTROY = dota.DOTA_UM_DestroyLinearProjectile


def _varuint(value):
    data = bytearray()
    while value >= 128:
        data.append(128 | (value & 127))
        value >>= 7
    data.append(value)
    return bytes(data)


def _packet(*messages):
    bits = []

    def insert(value, width):
        bits.extend((value >> shift) & 1 for shift in range(width))

    for kind, message in messages:
        width = 4 if kind < 256 else 8
        insert((kind & 15) | (16 if width == 4 else 32), 6)
        insert(kind >> 4, width)
        raw = message.SerializeToString()
        for byte in _varuint(len(raw)) + raw:
            insert(byte, 8)
    return demo.CDemoPacket(
        data=sum(b << n for n, b in enumerate(bits)).to_bytes((len(bits) + 7) // 8, "little")
    )


def _replay(*outer):
    raw = bytearray(b"PBDEMS2\x00" + bytes(8))
    for tick, kind, msg in outer:
        payload = msg.SerializeToString()
        raw.extend(_varuint(kind) + _varuint(tick) + _varuint(len(payload)) + payload)
    return bytes(raw)


def _file_info():
    info = demo.CDemoFileInfo()
    info.game_info.dota.match_id = 42
    return info


def _server(directory="/dota_v6993/"):
    return net.svc_ServerInfo, net.CSVCMsg_ServerInfo(game_dir=directory)


def _create(**kw):
    return CREATE, dota.CDOTAUserMsg_CreateLinearProjectile(**kw)


def _destroy(**kw):
    return DESTROY, dota.CDOTAUserMsg_DestroyLinearProjectile(**kw)


def _wrapped(item):
    kind, msg = item
    return net.svc_UserMessage, net.CSVCMsg_UserMessage(
        msg_type=kind, msg_data=msg.SerializeToString()
    )


def _scan(buffer, **kw):
    expected = dict(match_id=42, game_build=6993, terminal_packet=2, post_game_tick=105)
    return scan_projectile_motion(buffer, **{**expected, **kw})


def test_packet_and_inner_order_explicit_fields_and_conservative_handle_lifetime():
    first = _packet(
        _server(),
        _destroy(handle=99),
        _create(
            handle=0,
            entindex=123,
            origin={"x": 0, "y": 150},
            velocity={"x": 125},
            acceleration={"y": 0},
            fow_radius=250,
            distance=1200,
            max_speed=300,
            sticky_fow_reveal=False,
        ),
        _wrapped(_create(handle=0)),
        _wrapped(_destroy(handle=0)),
        _create(handle=8),
        _destroy(),
        _create(),
    )
    last = _packet(_wrapped(_create(handle=8)))
    after = _packet(_destroy(handle=8), _create(handle=7))
    buf = _replay(
        (0, demo.DEM_FullPacket, demo.CDemoFullPacket()),
        (105, demo.DEM_SignonPacket, first),
        (105, demo.DEM_FullPacket, demo.CDemoFullPacket(packet=last)),
        (105, demo.DEM_Packet, after),
        (200, demo.DEM_FileInfo, _file_info()),
    )
    a, b, c, d, e = _scan(buf)
    assert (a["handle"], a["entindex"], a["x"], a["y"], a["vx"], a["vy"], a["ax"], a["ay"]) == (
        0,
        123,
        0,
        150,
        125,
        None,
        None,
        0,
    )
    assert (a["distance"], a["max_speed"], a["fow_radius"], a["sticky_fow_reveal"]) == (
        1200,
        300,
        250,
        False,
    )
    assert (b["x"], b["vx"], b["distance"], b["fow_radius"], b["sticky_fow_reveal"]) == (None,) * 5
    assert a["close"] == dict(
        tick=105, packet_ordinal=1, inner_ordinal=4, envelope="wrapped", reason="handle_reuse"
    )
    assert b["close"] == {**a["close"], "inner_ordinal": 5, "reason": "destroy"}
    assert c["close"] == {**a["close"], "packet_ordinal": 2, "inner_ordinal": 1}
    assert d["handle"] is None and d["close"] == e["close"] == dict(
        tick=105, packet_ordinal=2, inner_ordinal=None, envelope=None, reason="capture_end"
    )
    assert [r["unkeyed_destroy_while_open"] for r in (a, b, c, d, e)] == [
        False,
        False,
        True,
        False,
        False,
    ]


@pytest.mark.parametrize(
    "kw",
    [
        {"terminal_packet": 3},
        {"game_build": 10982},
        {"match_id": 999},
        {"post_game_tick": 106},
        {"terminal_packet": True},
        {"post_game_tick": -1},
    ],
)
def test_requires_embedded_identity_and_terminal_packet(kw):
    buf = _replay(
        (100, demo.DEM_SignonPacket, _packet(_server())),
        (105, demo.DEM_Packet, _packet(_create())),
        (200, demo.DEM_FileInfo, _file_info()),
    )
    with pytest.raises(ValueError, match="identity or terminal"):
        _scan(buf, **kw)


@pytest.mark.parametrize(
    "kwargs",
    [{"fow_radius": float("nan")}, {"velocity": {"y": float("inf")}}, {"distance": float("-inf")}],
)
def test_invalid_motion_rejected(kwargs):
    buf = _replay(
        (100, demo.DEM_Packet, _packet(_server())),
        (105, demo.DEM_Packet, _packet(_create(**kwargs))),
        (200, demo.DEM_FileInfo, _file_info()),
    )
    with pytest.raises(ValueError, match="Non-finite"):
        _scan(buf)


def test_rejects_unknown_game_dir_and_out_of_order_packets():
    buf = _replay((99, demo.DEM_Packet, _packet(_server("dota"))))
    with pytest.raises(ValueError, match="server build"):
        _scan(buf)
    buf = _replay((110, demo.DEM_Packet, _packet(_server())), (105, demo.DEM_Packet, _packet()))
    with pytest.raises(ValueError, match="Out-of-order"):
        _scan(buf)
