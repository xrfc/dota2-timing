"""Build disclosed, post-game attack exercises from immutable first crossings."""

from dataclasses import replace

from dota_items.contracts.decision_attack import (
    ALLY,
    HERO,
    PHASES,
    SCHEMA,
    Encounter,
    Fact,
    moment,
)
from dota_items.contracts.decision_match import COMMANDS, Event, Start, player
from dota_items.contracts.review_study_versions import protocol_digest
from dota_items.data import decision_wave_chain as wave
from dota_items.data.decision_attack_evidence import checked
from dota_items.data.decision_attack_ledger import snapshots


def _event(s, wire):
    """Go back through the original clock, entity and window validators."""
    fields = {k: tuple(v) if type(v) is list else v for k, v in wire.items() if k != "id"}
    r = Event(s.player, ordinal=int(wire["id"].split(".")[-1]), **fields)
    if r.wire() != wire or r.index != s.index:
        raise ValueError("Foreign wave evidence")
    return r


def _upstream(window, by_id, enemy):
    for k in ("pull", "fight"):
        if window[k]["status"] != "yes":
            return k
    before = [b for _, b in window["pull"]["routes"] if by_id[b].occurred < enemy.occurred]
    if len(before) < 2 or not any(
        by_id[b].occurred < enemy.occurred for _, b in window["fight"]["pairs"]
    ):
        return "order"
    if window["barriers"]:
        return "gap"
    distance = window["position"]["squared"].get(enemy.id)
    if distance is None:
        return "position"
    return "ready" if distance <= 500**2 else "far"


def _witness(window, by_id, enemy):
    """Cite the fighting creep, a second entrant and only this enemy's pairs."""
    fight = next(p for p in window["fight"]["pairs"] if by_id[p[1]].occurred < enemy.occurred)
    routes = {
        by_id[b].target: (a, b)
        for a, b in window["pull"]["routes"]
        if by_id[b].occurred < enemy.occurred
    }
    first = routes.pop(by_id[fight[1]].target)
    second = next(iter(routes.values()))
    pairs = [
        k for a, b in window["crossing"]["pairs"] if by_id[b].target == enemy.target for k in (a, b)
    ]
    return list(dict.fromkeys([*first, *second, *fight, *pairs, window["position"]["here"]]))


def background(view, key, base):
    item, state = view["item"], view["state"]
    s = Start(player(item["match_id"]), item["index"], item["second"])
    pairs = view["windows"][-1]["crossing"]["pairs"]
    if not pairs or state["actor"] != list(HERO):
        raise ValueError("An exercise requires an identified first crossing")
    source = {r["id"]: r for r in view["events"]}
    at = tuple(source[pairs[0][1]]["occurred"])
    # No original closure, receipt or later event is inherited by this copy.
    rows = tuple(
        _event(s, r)
        for r in source.values()
        if r["kind"] not in ("close", "payment") and tuple(r["known"]) <= at
    )
    commands = tuple(r for r in rows if r.kind in COMMANDS)
    results = tuple(r for r in rows if r.kind not in COMMANDS)
    step = at[1] - state["clock"][1]
    (window,) = wave.snapshots(s, state, commands, results, [step])
    if window["crossing"]["pairs"] != pairs:
        raise ValueError("Changed first crossing in exercise prefix")
    by_id = {r.id: r for r in rows}
    enemies = {by_id[b].target: by_id[b] for _, b in pairs}
    binding = protocol_digest(
        [
            SCHEMA,
            key,
            base,
            s.player.match_id,
            s.index,
            state["life"],
            at,
            list(enemies),
        ]
    )
    encounter = Encounter(
        binding,
        s,
        state["life"],
        state["batch"] + 1,
        at,
        tuple(enemies),
        tuple(_upstream(window, by_id, enemy) for enemy in enemies.values()),
    )
    brief = {k: v for k, v in item.items() if k not in ("number", "selection_id")}
    return encounter, dict(
        item=brief,
        state=state,
        events=[r.wire() for r in rows],
        witnesses=[
            _witness(window, by_id, enemy) if why == "ready" else []
            for enemy, why in zip(enemies.values(), encounter.upstream, strict=True)
        ],
        window=window,
    )


def _fact(context, row):
    fields = row.copy()
    k = fields.pop("kind")
    by = fields.pop("by", "self")
    if k in PHASES or k in ("damage", "award", "payment", "fall", "respawn"):
        actor = {"self": HERO, "ally": ALLY}[by]
        fields["actor"] = actor
        fields.setdefault("life", context.life if actor == HERO else 1)
        if k in ("award", "payment"):
            fields["slot"] = context.slot(actor)
    if k == "payment":
        fields.setdefault("batch", context.batch)
        fields.setdefault("site", "lane")
    if k == "replace":
        fields["target"] = tuple(fields["target"])
    elif k in PHASES or k in ("damage", "hp", "kill", "award", "payment"):
        fields["target"] = context.targets[fields.pop("enemy", 0)]
    at = fields.pop("at")
    received = fields.pop("received", at)
    known = fields.pop("known", received)
    times = [moment(context.at[1] + offset) for offset in (at, received, known)]
    return Fact(context.binding, fields.pop("id"), k, *times, **fields)


def evidence(context, recipe, forms):
    """All facts, including any delayed past the first deadline, before clipping."""
    rows = [r for form in recipe["forms"] for r in forms[form]]
    source = {r["id"]: r for r in rows}
    if len(source) != len(rows):
        raise ValueError("Repeated exercise source ID")
    for n in recipe.get("drop", ()):
        del source[n]
    for k, fields in recipe.get("edit", {}).items():
        source[int(k)] = {**source[int(k)], **fields}
    stream = [*source.values(), *recipe.get("add", ())]
    end = recipe["end"]
    if not recipe.get("open"):
        stream.append(dict(id=900, kind="close", at=end))
    facts = checked(context, tuple(_fact(context, row) for row in stream))
    if end > context.limit or any(r.known[1] - context.at[1] > end for r in facts):
        raise ValueError("Observation outside the exercise")
    return facts


def exercise(card, recipe, forms):
    backgrounds = [background(view, recipe["key"], card["key"]) for view in card["starts"]]
    (early, _), (late, _) = backgrounds
    if early != replace(late, start=early.start):
        raise ValueError("Changed attack origin across overlapping starts")
    facts = evidence(late, recipe, forms)
    views = []
    for context, wave_view in backgrounds:
        end = min(context.limit, recipe["end"])
        visible = tuple(r for r in facts if r.known[1] <= context.at[1] + end)
        frames = snapshots(context, visible)
        views.append(
            dict(
                wave=wave_view,
                at=list(context.at),
                end=end,
                events=[r.wire() for r in visible],
                frames=frames,
            )
        )
    original = f"{early.start.player.match_id}-{early.start.anchor}"
    return dict(
        **{k: recipe[k] for k in ("key", "title", "note", "topic", "question", "base")},
        original=original,
        binding=early.binding,
        starts=views,
    )
