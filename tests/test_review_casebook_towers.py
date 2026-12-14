from copy import deepcopy

import pytest

from dota_items.workflow import review_casebook_towers as towers

TOP = "npc_dota_goodguys_tower1_top"
MID = "npc_dota_goodguys_tower1_mid"
BOT = "npc_dota_goodguys_tower1_bot"
HERO = "npc_dota_hero_phantom_lancer"
GEOMETRY = {(2, "top"): (0, 0), (2, "mid"): (1000, 0), (2, "bot"): (4000, 0)}


def event(tick, kind, target, attacker="", visible=True, target_team=2):
    return dict(
        tick=tick,
        t=tick // 30,
        target_name=target,
        attacker_name=attacker,
        log_type=kind,
        value=10,
        target_team=target_team,
        attacker_team=5 - target_team,
        visible_radiant=True,
        visible_dire=visible,
        target_is_hero=target == HERO,
        target_is_hero_present=True,
        target_is_illusion=False,
        target_is_illusion_present=True,
    )


def context(history, tick=305, wave=((1010, 0),)):
    case = {
        "key": {"hero": HERO, "t": tick // 30},
        "sequence": [[0, 0, 0, 0, 3, 4]],
        "evidence": {
            "observer_team": 3,
            "t": tick // 30,
            "tick": tick,
            "visible_creeps": [{"pos": p} for p in wave],
        },
    }
    return towers.tower_context(case, GEOMETRY, history)


def test_geometry_measures_observer_and_only_eligible_wave():
    result = context({3: []})
    assert result["nearest_lane"] == "top" and result["wave_lane"] == "mid"
    assert result["towers"][0]["hero_distance"] == 5
    assert result["towers"][1]["wave_distance"] == 10
    assert context({3: []}, wave=())["wave_lane"] is None
    assert all(t["wave_distance"] is None for t in context({3: []}, wave=())["towers"])


def test_public_fall_uses_only_earlier_tick_and_observers_lane_evidence():
    events = [event(300, "DEATH", TOP), event(305, "DEATH", MID), event(310, "DEATH", BOT)]
    hist = towers._tower_history(events, [(300, 2), (305, 2), (310, 2)])
    by_lane = context(hist)["towers"]
    assert [t["state"] for t in by_lane] == ["destroyed", "standing", "standing"]
    assert by_lane[0]["state_observed_at"] == 10
    assert [t["state"] for t in context(hist, tick=300)["towers"]] == ["standing"] * 3
    assert hist[2] == []


def test_hidden_unnamed_fall_preserves_ambiguity_and_contacts_resolve_it():
    rows = [event(100, "DEATH", TOP, visible=False), event(140, "DAMAGE", MID, visible=None)]
    result = context(towers._tower_history(rows, [(100, 2)]))
    assert all(t["state"] == "unknown" for t in result["towers"])
    # Changing the hidden combat-log lane must not affect the player's view.
    moved = deepcopy(rows)
    moved[0]["target_name"] = BOT
    assert result == context(towers._tower_history(moved, [(100, 2)]))
    rows += [event(160, "DAMAGE", MID), event(200, "DAMAGE", BOT)]
    by_lane = context(towers._tower_history(rows, [(100, 2)]))["towers"]
    assert [t["state"] for t in by_lane] == ["destroyed", "standing", "standing"]
    assert by_lane[1]["last_contact_at"] == 5


def test_projectile_hit_is_seen_damage_and_does_not_revive_destroyed_tower():
    rows = [event(140, "DEATH", TOP), event(154, "DAMAGE", HERO, TOP, target_team=3)]
    illusion = event(210, "DAMAGE", HERO, TOP, target_team=3)
    illusion["target_is_illusion"] = True
    row = context(towers._tower_history([*rows, illusion], [(140, 2)]))["towers"][0]
    assert row["last_hit_hero_at"] == 5 and row["state"] == "destroyed"


@pytest.mark.parametrize(
    "deaths,announcements",
    [
        ([event(300, "DEATH", TOP)], []),
        ([], [(300, 2)]),
        ([event(300, "DEATH", TOP)], [(300, 3)]),
        ([event(300, "DEATH", TOP)], [(300, 2), (300, 2)]),
    ],
)
def test_public_broadcast_and_registered_death_must_correspond(deaths, announcements):
    with pytest.raises(ValueError, match="broadcasts"):
        towers._tower_history(deaths, announcements)


def test_inconsistent_visible_evidence_fails():
    events = [event(300, "DEATH", TOP), event(301, "DAMAGE", TOP)]
    with pytest.raises(ValueError, match="conflicts"):
        context(towers._tower_history(events, [(300, 2)]))


def test_other_partition_rejected_before_opening_any_replay():
    with pytest.raises(ValueError, match="development"):
        towers.match_tower_events({}, dict(match_id=42, partition="evaluation"))


def test_a_missing_damage_value_cannot_confirm_an_unnamed_falls_location():
    rows = [event(120, "DEATH", TOP, visible=False), event(130, "DAMAGE", MID)]
    rows[1]["value"] = None
    info = context(towers._tower_history(rows, [(120, 2)]))
    assert all(row["state"] == "unknown" for row in info["towers"])


def test_complete_chat_scan_handles_kills_and_denies_without_combat_candidates(
    tmp_path, monkeypatch
):
    pytest.importorskip("gem")
    from gem.proto.demo_pb2 import CDemoFullPacket, CDemoPacket
    from gem.proto.dota_usermessages_pb2 import CDOTAUserMsg_ChatEvent, DOTA_UM_ChatEvent

    def packet(kind, team, tier):
        chat = CDOTAUserMsg_ChatEvent(type=kind, value=team, value3=tier).SerializeToString()
        # Source 2 UBitVar (14 bits for id 466), then a one-byte size and protobuf.
        header = (DOTA_UM_ChatEvent & 15) | 32 | ((DOTA_UM_ChatEvent >> 4) << 6)
        payload = header | (len(chat) << 14) | (int.from_bytes(chat, "little") << 22)
        return CDemoPacket(data=payload.to_bytes(len(chat) + 3, "little"))

    raw = bytearray(b"PBDEMS2\0" + bytes(8))
    for command, tick, payload in (
        (13, 1, CDemoFullPacket(packet=packet(3, 3, 1))),
        (8, 3, packet(4, 3, 1)),
        (7, 4, packet(4, 3, 2)),
    ):
        block = payload.SerializeToString()
        raw.extend(bytes([command, tick, len(block)]) + block)
    replay = tmp_path / "all.dem"
    replay.write_bytes(raw)
    monkeypatch.setattr(towers, "REPO", tmp_path)
    assert towers._public_falls(replay, towers.file_hash(replay)) == [(1, 2), (3, 3)]
    with pytest.raises(ValueError, match="registered native clock"):
        towers._public_falls(replay, "0" * 64)
