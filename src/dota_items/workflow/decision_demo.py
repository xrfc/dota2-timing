"""Independent invented games for checking the reader. No replay or archive discovery."""

from dataclasses import replace

from dota_items.contracts.decision_case import Camp, EvidenceLink, RecordedOrder, Target
from dota_items.contracts.decision_trace import (
    ACTION_SPAN,
    AMOUNTS,
    HORIZONS,
    Activity,
    AttackWitness,
    Moment,
    NeutralInterval,
    NeutralReceipt,
    NeutralRecord,
    Results,
    Signal,
    Trace,
)
from dota_items.contracts.transition_player import PlayerKey
from dota_items.data.decision_case import decision_at
from dota_items.data.transition_player import observe
from dota_items.storage import digest

from .decision_case import DecisionBook, Selection


def schedule():
    return tuple(
        Selection(
            PlayerKey(
                match,
                0 if team == 2 else 128,
                6 if match == 107 else 8,
                "npc_dota_hero_drow_ranger" if match == 107 else "npc_dota_hero_juggernaut",
                team,
                "7.42a",
                6999,
                digest({"source": "synthetic-transition/1", "game": match}),
            ),
            second,
        )
        for match, team, second in (
            (101, 2, 620),
            (102, 3, 686),
            (105, 2, 756),
            (103, 2, 762),
            (104, 2, 850),
            (106, 2, 860),
            (107, 2, 864),
        )
    )


def _clock(second):
    return {"t": second, "tick": 30 * second + 1, "net_tick": 30 * second + 2985}


def _actor(player, health, mana, hits):
    return dict(
        player_slot=player.player_slot,
        hero=player.npc_name,
        entity_name=player.npc_name,
        team=player.observer_team,
        slot=0,
        resource_index=0,
        class_name="CDOTA_Unit_Hero_DrowRanger"
        if player.hero_id == 6
        else "CDOTA_Unit_Hero_Juggernaut",
        entity_index=100,
        entity_serial=7,
        observer_evidence=dict(entity_index=100, entity_serial=7, selected_handle=(7 << 14) | 100),
        life_state=0,
        health=health,
        mana=mana,
        counters={"last_hits": hits},
        x=16384,
        y=16384 + (-4300 if player.observer_team == 2 else 4300),
        visibility={"radiant": "visible", "dire": "visible"},
    )


def observation_frame(selection):
    """Synthetic tick-start frame. No orders, endpoint data or scenario annotations."""
    p = selection.player
    sign = 1 if p.observer_team == 2 else -1
    opponent = 5 - p.observer_team
    hp, mana, hits = {
        101: (760, 230, 61),
        102: (480, 108, 74),
        103: (624, 165, 89),
        104: (910, 212, 103),
        105: (810, 175, 79),
        106: (720, 180, 92),
        107: (690, 155, 91),
    }[p.match_id]
    actor = _actor(p, hp, mana, hits)
    if p.match_id == 107:
        actor["x"] -= 680
    if p.match_id in (101, 105):
        actor["readiness"] = dict(
            equipped_slots=[0, 2, 3],
            skill_slot=1,
            learned=True,
            cooldown_s=0 if p.match_id == 101 else 0.04,
            mana_cost=110,
            attack_ready=True,
        )

    def marker(index, team, dx, dy, health, *, hero=False, hidden=False):
        return dict(
            class_name="CDOTA_Unit_Hero_Lion" if hero else "CDOTA_BaseNPC_Creep_Lane",
            team=team,
            entity_index=index,
            entity_serial=5,
            health=health,
            life_state=0,
            x=actor["x"] + dx * sign,
            y=actor["y"] + dy * sign,
            visibility={("radiant" if sign == 1 else "dire"): "hidden" if hidden else "visible"},
        )

    heroes = [
        actor,
        dict(
            marker(
                200,
                opponent,
                680,
                420,
                620,
                hero=True,
                hidden=p.match_id in (102, 103, 105, 106, 107),
            ),
            player_slot=128 if sign == 1 else 0,
            hero="npc_dota_hero_lion",
        ),
    ]
    units = (
        []
        if p.match_id == 103
        else [
            marker(341, opponent, 315, 40, 96 if p.match_id == 101 else 154),
            marker(342, opponent, 465, -105, 365),
            marker(343, opponent, 615, 85, 294),
            marker(345, p.observer_team, 106, -180, 242),
            marker(346, p.observer_team, 58, 160, 334),
            marker(347, p.observer_team, -315, 45, 250),
        ]
    )
    for u in units:
        u["observed_wave_member"] = u["team"] == opponent
    if p.match_id == 105:
        heroes.append(
            dict(
                marker(201, 2, -240, 320, 450, hero=True),
                player_slot=1,
                hero="npc_dota_hero_crystal_maiden",
                class_name="CDOTA_Unit_Hero_CrystalMaiden",
            )
        )
    if p.match_id == 104:
        units.append(
            dict(marker(400, 4, -1060, 240, 400), class_name="CDOTA_BaseNPC_Creep_Neutral")
        )
    if p.match_id == 107:
        for index, dx, dy, life in ((411, -350, 188, 80), (412, -522, 234, 41)):
            units.append(
                dict(marker(index, 4, dx, dy, life), class_name="CDOTA_BaseNPC_Creep_Neutral")
            )
    return {**_clock(selection.second), "status": "observed", "heroes": heroes, "units": units}


def observation(selection):
    frame = observation_frame(selection)
    actor = observe(selection.player, frame, resource_index=0)
    camp = Camp(9, (-1120, -4090) if selection.player.observer_team == 2 else (1120, 4090), 185)
    history = ()
    if selection.player.match_id == 105:
        prior = observation_frame(replace(selection, second=selection.second - 4))
        prior["heroes"][1].update(visibility={"radiant": "visible"}, x=16384 + 1070)
        history = (
            decision_at(
                observe(selection.player, prior, resource_index=0), prior, resource_index=0
            ),
        )
    return decision_at(actor, frame, resource_index=0, camp=camp, history=history)


def recorded_order(selection):
    p = selection.player
    if p.match_id in (103, 104):
        return None
    # Recreate the recording's own reference, independently of the browser's chosen case ID.
    point = observation(selection)
    now = _clock(selection.second)
    if p.match_id in (101, 107):
        return RecordedOrder(
            point.case_id,
            p,
            (100, 7),
            selection.second,
            now["tick"] + 6,
            now["net_tick"] + 6,
            "attack",
            target=Target((341, 5), 3, "lane")
            if p.match_id == 101
            else Target((411, 5), 4, "neutral"),
        )
    destination = (510, 4390) if p.match_id == 102 else (-1100, -4090)
    delay_ticks = 6 if p.match_id == 106 else 37
    return RecordedOrder(
        point.case_id,
        p,
        (100, 7),
        selection.second + delay_ticks // 30,
        now["tick"] + delay_ticks,
        now["net_tick"] + delay_ticks,
        "move",
        destination=destination,
    )


def _samples(selection, span):
    """Produce only the requested suffix of the scheduled snapshot, with explicit gaps."""
    player = selection.player
    first = observation(selection)
    frames = [first]
    for i in range(1, span + 1):
        second = selection.second + i
        frame = observation_frame(selection)
        frame.update(_clock(second))
        actor, opponent = frame["heroes"][:2]
        if player.match_id == 101:
            actor["x"] += min(i, 4) * 30
            if i >= 2:
                actor["counters"]["last_hits"] += 1
                frame["units"] = frame["units"][1:]
        elif player.match_id == 102:
            if i > 4:
                break
            actor["x"] += i * 95
            if i == 3:
                actor.pop("x")
        elif player.match_id == 103:
            if i >= 4:
                opponent["visibility"] = {"radiant": "visible"}
                opponent["x"] = actor["x"] + max(100, 680 - (i - 4) * 160)
            if i == 5:
                actor["health"] = 180
            if 6 <= i < 15:
                actor.update(life_state=1 if i == 6 else 2, health=0)
            elif i >= 15:
                actor.update(x=16384 - 3000, y=16384 - 5100)
        elif player.match_id == 105:
            steps = min(7, max(0, i - 2))
            actor["x"] -= steps * 160
            actor["y"] += steps * 30
            frame["heroes"][2]["x"] -= min(i, 8) * 130
        elif player.match_id == 106:
            actor["x"] -= min(i, 5) * 220
            actor["y"] += min(i, 5) * 42
            if i >= 7:
                actor["counters"].pop("last_hits")  # No evidence attributing a last hit.
                # Separate simultaneous observations. Neither target is bound to a receipt.
                for index, dx in ((401, -95), (402, 85)):
                    frame["units"].append(
                        dict(
                            class_name="CDOTA_BaseNPC_Creep_Neutral",
                            team=4,
                            entity_index=index,
                            entity_serial=3,
                            x=actor["x"] + dx,
                            y=actor["y"] + 40,
                            visibility={"radiant": "visible"},
                            life_state=0,
                            health=380,
                        )
                    )
        elif player.match_id == 107:
            # No visibility after the last sighting. The result reader must supply each death.
            if i == 1:
                frame["units"][-2]["health"] = 32
            if i >= 2:
                frame["units"] = [u for u in frame["units"] if u["entity_index"] != 411]
                actor["counters"]["last_hits"] += 1
            if i >= 4:
                frame["units"] = [u for u in frame["units"] if u["entity_index"] != 412]
                actor["counters"]["last_hits"] += 1
        else:
            actor["x"] += (20, -12)[i % 2]
        sample = observe(player, frame, resource_index=0)
        frames.append(decision_at(sample, frame, resource_index=0, camp=first.camp))
    return tuple(frames)


def _event(frames, offset, kind, *, target=None, amount=None, seen=None):
    actor = frames[offset].actor
    stamp = Moment.at(actor)
    return Signal(
        actor.player,
        actor.entity,
        stamp,
        Moment.at(frames[seen].actor) if seen else stamp,
        0,
        kind,
        target,
        amount,
    )


def _moment(frames, ticks):
    offset, dt = divmod(ticks, 30)
    start = Moment.at(frames[offset].actor)
    return replace(start, tick=start.tick + dt, net_tick=start.net_tick + dt)


def example_releases(frames):
    point = frames[0]
    actor = point.actor
    for n, dt, index in ((1, 8, 411), (2, 47, 411), (3, 92, 412)):
        at = _moment(frames, dt)
        yield Signal(
            actor.player,
            actor.entity,
            at,
            at,
            0,
            "attack",
            Target((index, 5), 4, "neutral"),
            attack=AttackWitness(point.case_id, n, "ranged_release", dt),
        )


def activity(selection):
    frames = _samples(selection, ACTION_SPAN)
    signals = ()
    if selection.player.match_id == 101:
        signals = (_event(frames, 1, "attack", target=frames[0].focus),)
    elif selection.player.match_id == 107:
        signals = tuple(example_releases(frames))
    return Activity(Trace(frames, signals), recorded_order(selection))


def _links(point):
    """Illustrate different levels of overlap without imposing a unique parent wave."""
    a = point.actor

    def linked(name, offset, length, *, members=(), other_tick=False):
        return EvidenceLink(
            digest({"demo": point.case_id, "module": name, "offset": offset}),
            name,
            a.player,
            a.entity,
            a.second,
            a.tick + int(other_tick),
            a.net_tick + int(other_tick),
            a.second + offset,
            a.second + offset + length,
            point.focus if name != "whole_wave" else None,
            members,
        )

    return (
        linked("whole_wave", -2, 8, members=point.wave),
        linked("whole_wave", 0, 12, members=point.wave[1:]),
        linked("assessment", 0, 8),
        linked("last_hit", 0, 6),
        linked("arrival", 0, 2, other_tick=True),
    )


def _neutral_intervals(frames):
    """Invented adjacent seconds for testing the distinction between amount and credit."""

    def interval(i, before, after, packets):
        actor = frames[i].actor
        start = Moment.at(actor)
        return NeutralInterval(
            actor.player,
            actor.entity,
            start,
            Moment.at(frames[i + 1].actor),
            before,
            after,
            tuple(
                NeutralReceipt(
                    replace(start, tick=start.tick + dt, net_tick=start.net_tick + dt),
                    damage,
                    gold,
                )
                for dt, damage, gold in packets
            ),
        )

    return (
        interval(7, None, 330, [(4, 74, None)]),
        interval(8, 330, 356, [(0, None, 26)]),
        interval(9, 356, 377, [(5, 82, None), (9, None, 18)]),
    )


def example_settlement(frames):
    """Invented receipt IDs. No release reader or pairing by similar timestamps."""
    point = frames[0]
    actor = point.actor
    player = actor.player
    hero = Target(actor.entity, player.observer_team, "hero")

    def row(key, kind, dt, target, parent, amount=None, ordinal=0):
        return NeutralRecord(
            point.case_id,
            key,
            kind,
            _moment(frames, dt),
            dt,
            ordinal,
            Target((target, 5), 4, "neutral"),
            parent,
            None if kind == "death" else hero,
            player.player_slot if kind in {"credit", "payment"} else None,
            amount,
            "attack" if kind == "damage" and parent is not None else None,
        )

    def balance(i, before, after, dt, gold):
        return NeutralInterval(
            player,
            actor.entity,
            Moment.at(frames[i].actor),
            Moment.at(frames[i + 1].actor),
            before,
            after,
            (NeutralReceipt(_moment(frames, dt), gold=gold),),
        )

    # Separate counter and packet totals. The third attack has no damage pointer,
    # even though a later payment names the second victim.
    return Results(
        Trace(frames),
        neutral_intervals=(balance(1, 380, 406, 58, 26), balance(3, 406, 424, 104, 18)),
        neutral_records=(
            row(11, "damage", 17, 411, 1, 48),
            row(12, "damage", 56, 411, 2, 32),
            row(13, "death", 56, 411, 12, ordinal=1),
            row(14, "credit", 57, 411, 13),
            row(15, "payment", 58, 411, 14, 26),
            row(16, "damage", 102, 412, None, 41),
            row(17, "death", 102, 412, 16, ordinal=1),
            row(18, "credit", 103, 412, 17),
            row(19, "payment", 104, 412, 18, 18),
        ),
    )


def results(selection):
    match = selection.player.match_id
    if match == 102:
        return None
    frames = _samples(selection, max(HORIZONS))
    signals, links = (), ()
    certified = frozenset((h, kind) for h in HORIZONS for kind in AMOUNTS | {"death"})
    if match == 101:
        signals = (_event(frames, 1, "lane_gold", target=frames[0].focus, amount=42, seen=2),)
        links = _links(frames[0])
    elif match == 103:
        signals = (
            _event(frames, 5, "damage_received", target=Target((200, 5), 3, "hero"), amount=444),
            _event(frames, 6, "death", seen=7),
        )
        certified = certified - {(6, "death")}
    elif match == 107:
        return example_settlement(frames)
    elif match == 106:
        return Results(Trace(frames), neutral_intervals=_neutral_intervals(frames))
    else:
        certified = frozenset((h, "death") for h in HORIZONS)
    return Results(Trace(frames, signals, certified), links)


def synthetic_book():
    return DecisionBook(schedule(), observation, activity, results)
