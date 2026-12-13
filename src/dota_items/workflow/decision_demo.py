"""Four invented, independent games for checking the reader. No replay or archive discovery."""

from dota_items.contracts.decision_case import END_OFFSET, EndObservation, RecordedOrder, Target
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
                8,
                "npc_dota_hero_juggernaut",
                team,
                "7.42a",
                6999,
                digest({"source": "synthetic-transition/1", "game": match}),
            ),
            second,
        )
        for match, team, second in ((101, 2, 620), (102, 3, 686), (103, 2, 762), (104, 2, 850))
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
        class_name="CDOTA_Unit_Hero_Juggernaut",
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
    }[p.match_id]
    actor = _actor(p, hp, mana, hits)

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
            marker(200, opponent, 680, 420, 620, hero=True, hidden=p.match_id in (102, 103)),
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
    return {**_clock(selection.second), "status": "observed", "heroes": heroes, "units": units}


def observation(selection):
    frame = observation_frame(selection)
    actor = observe(selection.player, frame, resource_index=0)
    return decision_at(actor, frame, resource_index=0)


def recorded_order(selection):
    p = selection.player
    if p.match_id == 103:
        return None
    # Recreate the recording's own reference, independently of the browser's chosen case ID.
    point = observation(selection)
    now = _clock(selection.second)
    if p.match_id == 101:
        return RecordedOrder(
            point.case_id,
            p,
            (100, 7),
            selection.second,
            now["tick"] + 6,
            now["net_tick"] + 6,
            "attack",
            target=Target((341, 5), 3, "lane"),
        )
    destination = (510, 4390) if p.match_id == 102 else (-470, -4160)
    return RecordedOrder(
        point.case_id,
        p,
        (100, 7),
        selection.second + 1,
        now["tick"] + 37,
        now["net_tick"] + 37,
        "move",
        destination=destination,
    )


def end_observation(selection):
    p = selection.player
    if p.match_id == 102:
        return None
    hp, mana, hits = {101: (620, 210, 62), 103: (0, 0, 89), 104: (890, 205, 103)}[p.match_id]
    actor = _actor(p, hp, mana, hits)
    if p.match_id == 103:
        actor.update(life_state=2)
    if p.match_id == 104:
        actor.update(x=16384 - 420, y=16384 - 4190)
    frame = {**_clock(selection.second + END_OFFSET), "status": "observed", "heroes": [actor]}
    return EndObservation(observation(selection).case_id, observe(p, frame, resource_index=0))


def synthetic_book():
    return DecisionBook(schedule(), observation, recorded_order, end_observation)
