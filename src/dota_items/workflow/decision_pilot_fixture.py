"""Small, invented capture/3 sources. Nothing is opened, trained or published."""

from dota_items.contracts.review_study import PATCH, experiment_spec, partition_for
from dota_items.contracts.review_study_versions import protocol_digest
from dota_items.contracts.transition_player import SLOTS, START, STOP
from dota_items.data.review_study_projection import CAPTURE_SCHEMA, COORDINATES
from dota_items.sources.review_study_clock import pass_receipt, seal_clock
from dota_items.sources.review_study_decoder import STRATEGY

MATCHES = (100, 101, 102)
# Invented ordinal order. Sorting the 140 IDs would start with 1, 3 and 4.
SAMPLE_MATCHES = MATCHES + tuple(
    mid for mid in range(1, 206) if mid not in MATCHES and partition_for(mid) == "development"
)
CREEP = "npc_dota_creep_badguys_melee"


def _hero(pid, slot):
    return dict(
        player_slot=slot,
        slot=slot % 128,
        team=2 if slot < 5 else 3,
        resource_index=pid + 8,
        hero=f"npc_dota_hero_rehearsal_{pid}",
    )


def _payment():
    # Only a receipt clock is certified. A name is not an entity handle.
    identity = _hero(0, 0)["hero"]
    return [
        dict(
            log_type="DAMAGE",
            tick=30 * 628 + 2,
            t=628,
            value=60,
            attacker_name=identity,
            attacker_team=2,
            target_name=CREEP,
            target_team=3,
            attacker_is_hero=True,
            target_is_hero=False,
            attacker_is_illusion=False,
            target_is_illusion=False,
            attacker_is_hero_present=True,
            target_is_hero_present=True,
            attacker_is_illusion_present=True,
            target_is_illusion_present=True,
            inflictor_name="",
            visible_radiant=True,
            visible_dire=True,
        ),
        dict(
            log_type="GOLD",
            tick=30 * 628 + 3,
            t=628,
            value=32,
            target_name=identity,
            target_team=2,
            gold_reason=13,
        ),
    ]


def _hero_row(match, pid, row, t):
    team = row["team"]
    index = 100 + pid
    serial = 1 + int(match == 101 and pid == 2 and t >= 750)
    state = int(match == 101 and pid == 1 and t >= 886)
    paid = int(match == 100 and pid == 0 and t >= 629)
    return dict(
        **row,
        entity_name=row["hero"],
        class_name="CDOTA_Unit_Hero_Rehearsal",
        entity_index=index,
        entity_serial=serial,
        observer_evidence=dict(
            entity_index=index, entity_serial=serial, selected_handle=(serial << 14) | index
        ),
        life_state=2 if state else 0,
        health=0 if state else 900,
        mana=200,
        x=16384 + 1250 * (pid % 5),
        y=16384 + (-4000 if team == 2 else 4000),
        visibility=dict(
            radiant="visible" if team == 2 else "hidden", dire="visible" if team == 3 else "hidden"
        ),
        counters=dict(creep=paid * 32, neutral=0, last_hits=paid),
    )


def _frames(match, roster, seconds):
    for t in seconds:
        stamp = dict(t=t, tick=30 * t + 1, net_tick=30 * t + 2985)
        if t < START:
            yield stamp
            continue
        if match == 101 and t in (615, 674):
            yield dict(**stamp, status="missing_entity_manager")
            continue
        units = []
        if match == 100 and (625 <= t <= 628 or 680 <= t <= 684):
            units.append(
                dict(
                    team=3,
                    class_name="CDOTA_BaseNPC_Creep_Lane",
                    unit_name=CREEP,
                    health=60,
                    life_state=0,
                    x=16784,
                    y=12384,
                    entity_index=501,
                    entity_serial=1 + int(t >= 680),
                    visibility=dict(radiant="visible", dire="visible"),
                )
            )
        heroes = [_hero_row(match, i, row, t) for i, row in enumerate(roster)]
        if match == 101 and t == 713:
            heroes[0]["visibility"]["radiant"] = "unknown"
        yield dict(**stamp, status="observed", heroes=heroes, units=units, camps=[])


def rehearsal_source(match, *, variant=None):
    """Build only synthetic headers and the aligned prefix consumed by the adapter."""
    if (
        type(match) is not int
        or match not in MATCHES
        or variant is not None
        and (match != 100 or variant not in ("decrease", "amount"))
    ):
        raise ValueError("Unregistered synthetic rehearsal")
    roster = [_hero(pid, slot) for pid, slot in enumerate(sorted(SLOTS))]
    players = [
        dict(player_slot=h["player_slot"], npc_name=h["hero"], hero_id=i + 1)
        for i, h in enumerate(roster)
    ]
    registry = dict(
        schema="draft-hero-capability-registry/1",
        target_patch=PATCH,
        heroes=[dict(hero_id=p["hero_id"], npc_name=p["npc_name"]) for p in players],
    )
    compatibility = protocol_digest(["rehearsal", "decoder"])
    manifest = dict(
        schema="review-study-preparation/1",
        match_id=match,
        patch=PATCH,
        build=6999,
        partition="development",
        protocol_sha256=protocol_digest(experiment_spec()),
        identity_check=dict(scope="hero_identity_only", mechanics_admitted=False, players=players),
        compat_manifest_sha256=compatibility,
    )
    decoder = dict(
        strategy=STRATEGY,
        schema_game_build=6999,
        send_tables_sha256="c" * 64,
        server_info_sha256="d" * 64,
    )
    parser = dict(
        match_id=match,
        game_build=6999,
        game_start_tick=1,
        post_game_tick=30 * STOP + 1,
        post_game_seconds=STOP,
        duration_s=STOP,
        parse_error=None,
        truncated_at_tick=None,
    )
    events = _payment() if match == 100 else []
    if variant == "amount":
        events[1]["value"] = 41
    for row in events:
        row.update(wire_game_time_s=None, wire_timestamp_s=None, native_minus_wire_seconds=None)
    seconds = range(STOP)
    ticks = sorted({30 * t + 1 for t in (*seconds, STOP)} | {e["tick"] for e in events})
    starts = [[tick, tick + 2984] for tick in ticks]
    clock = seal_clock(
        starts,
        [[tick, net, [False, 0, 0, 100.0]] for tick, net in starts],
        parser,
        [[e["log_type"], e["tick"], None, None] for e in events],
        replay_sha256=protocol_digest(
            ["invented", match] if variant is None else ["counter-check", match, variant]
        ),
        compat_manifest_sha256=compatibility,
    )
    capture = dict(
        schema=CAPTURE_SCHEMA,
        match_id=match,
        coordinates=COORDINATES,
        game_build=6999,
        decoder_evidence=decoder,
        second_pass_decoder_evidence=decoder.copy(),
        compat_manifest_sha256=compatibility,
        event_time_basis="reception_tick",
        sampling="first_tick_start_before_entity_updates",
        omniscient=True,
        parser_evidence=parser,
        clock=clock,
        second_pass=pass_receipt(clock),
        frame_count=len(seconds) + 1,
        last_observed_second=STOP,
        roster=roster,
        events=events,
    )

    def frames():
        for frame in _frames(match, roster, seconds):
            if variant == "decrease" and frame["t"] == 630:
                frame["heroes"][0]["counters"]["creep"] = 1
            yield frame

    return capture, manifest, registry, frames()
