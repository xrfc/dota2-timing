from contextlib import nullcontext

import pytest

from dota_items.data.viewer_grid import candidate_cell, compare_grid
from dota_items.experiments.awareness.viewer_grid import run
from dota_items.sources.viewer_projectiles import scan_projectiles


def inputs():
    identity = dict(
        match_id=10,
        game_build=6993,
        patch="7.42",
        post_game_tick=44,
        training_allowed=False,
        action_review_allowed=False,
    )
    member = dict(
        storage_index=0,
        protocol_active_candidate=True,
        raw=dict(m_nGridX=147, m_nGridY=150, m_nViewerType=2, m_nRadius=125),
    )
    frame = dict(
        tick=20,
        game_time=4.125,
        packet_ordinal=12,
        entity_index=19,
        entity_serial=8,
        member_state_ids=[0],
    )
    membership = dict(
        **identity, schema="viewer-membership-evidence/1", member_states=[member], frames=[frame]
    )
    hero = dict(
        active=True,
        canonical_for_slot=True,
        life_state=0,
        team=3,
        x=-1,
        y=128,
        cell_x=127,
        vec_x=127,
        cell_y=129,
        vec_y=0,
    )
    visibility = dict(
        **identity,
        schema="map-visibility-capture/1",
        omniscient=True,
        coordinate_space="world",
        frames=[dict(tick=20, game_time=4.125, heroes=[hero])],
    )
    proj = dict(tick=20, packet_ordinal=12, inner_ordinal=1, fow_radius=125, x=-1, y=128)
    return membership, visibility, proj


def test_same_cell_and_independent_radius_denominators():
    mem, vis, p = inputs()
    result = compare_grid(
        mem,
        vis,
        [
            p,
            {**p, "packet_ordinal": 13},
            {**p, "fow_radius": 100},
            {**p, "fow_radius": None},
            {**p, "x": None},
        ],
    )
    assert result["hero_counts"] == dict(
        tested=1, candidate=1, swap_axes=0, shift_x_one_cell=0, stride_32=0, stride_128=0
    )
    assert result["projectile_counts"] == dict(
        single_equal_raw_radius=1,
        no_same_cell_candidate=1,
        single_different_raw_radius=1,
        missing_origin_or_nonpositive_radius=2,
    )
    assert not any(
        result[k]
        for k in (
            "coordinate_units_verified",
            "radius_units_verified",
            "source_identity_verified",
            "effective_vision_certified",
            "action_review_allowed",
            "training_allowed",
        )
    )


def test_deduplicate_hero_observations_preserve_projectile_ambiguity():
    mem, vis, p = inputs()
    mem["frames"].append({**mem["frames"][0], "entity_index": 20})
    result = compare_grid(mem, vis, [p])
    assert result["hero_counts"]["tested"] == 1
    assert result["projectiles"][0]["group"] == "multiple_same_cell_candidates"
    assert len(result["projectiles"][0]["same_cell_slots"]) == 2


@pytest.mark.parametrize(
    "change",
    [{"life_state": 1}, {"active": False}, {"canonical_for_slot": False}, {"x": None}, {"team": 0}],
)
def test_ineligible_anchors_stay_unknown(change):
    mem, vis, p = inputs()
    vis["frames"][0]["heroes"][0].update(change)
    assert compare_grid(mem, vis, [p])["hero_counts"] == {}


@pytest.mark.parametrize(
    "change",
    [
        {"game_build": 1},
        {"match_id": 2},
        {"post_game_tick": 45},
        {"training_allowed": True},
        {"action_review_allowed": True},
    ],
)
def test_reject_mixed_or_open_evidence(change):
    mem, vis, p = inputs()
    vis.update(change)
    with pytest.raises(ValueError):
        compare_grid(mem, vis, [p])


def test_clock_and_vector_crosschecks():
    mem, vis, p = inputs()
    vis["frames"][0]["game_time"] += 0.01
    with pytest.raises(ValueError, match="clocks"):
        compare_grid(mem, vis, [p])
    vis["frames"][0]["game_time"] -= 0.01
    vis["frames"][0]["heroes"][0]["vec_x"] += 1
    with pytest.raises(ValueError, match="coordinate"):
        compare_grid(mem, vis, [p])


def test_cell_interval_half_open_and_signed():
    assert candidate_cell(-9472, -9472) == (0, 0)
    assert candidate_cell(-9472.01, -9408.01) == (-1, 0)
    assert candidate_cell(-9408, -9408) == (1, 1)


def test_inactive_viewer_does_not_match():
    mem, vis, p = inputs()
    mem["member_states"][0]["protocol_active_candidate"] = False
    res = compare_grid(mem, vis, [p])
    assert res["hero_counts"] == {}
    assert res["projectile_counts"] == {"no_same_cell_candidate": 1}


def test_refuse_existing_output(tmp_path):
    with pytest.raises(ValueError, match="already exists"):
        run(10, tmp_path)


def _packet(messages):
    bits = []

    def write(value, n):
        bits.extend((value >> bit) & 1 for bit in range(n))

    for kind, message in messages:
        width = 4 if kind < 256 else 8
        write((kind & 15) | (16 if width == 4 else 32), 6)
        write(kind >> 4, width)
        payload = message.SerializeToString()
        assert len(payload) < 128
        write(len(payload), 8)
        for byte in payload:
            write(byte, 8)
    return sum(bit << i for i, bit in enumerate(bits)).to_bytes((len(bits) + 7) // 8, "little")


@pytest.mark.parametrize("wrong", [None, "match_id", "game_build", "terminal_packet"])
def test_raw_direct_wrapped_fields_and_horizon(monkeypatch, wrong):
    stream = pytest.importorskip("gem.binary.stream")
    from gem.proto.demo_pb2 import CDemoFileInfo, CDemoFullPacket, CDemoPacket
    from gem.proto.dota_usermessages_pb2 import CDOTAUserMsg_CreateLinearProjectile
    from gem.proto.netmessages_pb2 import CSVCMsg_ServerInfo, CSVCMsg_UserMessage

    info = CDemoFileInfo()
    info.game_info.dota.match_id = 10
    a = CDOTAUserMsg_CreateLinearProjectile(origin={"x": 0}, fow_radius=0, handle=0)
    b = CDOTAUserMsg_CreateLinearProjectile(origin={"y": 1})
    wrapped = CSVCMsg_UserMessage(msg_type=471, msg_data=b.SerializeToString())
    raw = _packet([(40, CSVCMsg_ServerInfo(game_dir="/dota_v6993/test")), (471, a), (72, wrapped)])
    full = CDemoFullPacket(packet=CDemoPacket(data=raw)).SerializeToString()
    packets = [
        (0, 13, b""),
        (20, 13, full),
        (20, 7, CDemoPacket(data=raw).SerializeToString()),
        (30, 2, info.SerializeToString()),
    ]
    monkeypatch.setattr(stream, "DemoStream", lambda _: nullcontext(iter(packets)))
    kwargs = dict(match_id=10, game_build=6993, terminal_packet=1, post_game_tick=20)
    if wrong:
        kwargs[wrong] = 99
        with pytest.raises(ValueError, match="identity or terminal"):
            scan_projectiles(None, **kwargs)
        return
    rows = scan_projectiles(None, **kwargs)
    assert [r["envelope"] for r in rows] == ["direct", "wrapped"]
    assert [(r["x"], r["y"], r["fow_radius"], r["handle"]) for r in rows] == [
        (0, None, 0, 0),
        (None, 1, None, None),
    ]
    assert [(r["packet_ordinal"], r["inner_ordinal"]) for r in rows] == [(1, 2), (1, 3)]
