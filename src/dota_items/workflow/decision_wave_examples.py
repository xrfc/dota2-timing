"""Post-game exercises built from a copy of one synthetic result stream."""

from dataclasses import replace

from dota_items.contracts.decision_match import CUTS, SPANS, Event, clock, cohort


def variation(start, results, recipe):
    """Patch by source ordinal, then seal against *all* pending observations.

    Both practice starts are projected later. In particular, a receipt learned
    just after the earlier cutoff must prevent a false zero at that cutoff.
    """

    def stamp(offset):
        return clock(start.anchor + offset[0], offset[1])

    def change(row, fields):
        return replace(
            row,
            **{
                k: stamp(v)
                if k in ("occurred", "received", "known")
                else tuple(v)
                if k in ("target", "xy")
                else v
                for k, v in fields.items()
            },
        )

    original = {r.ordinal: r for r in results if r.kind != "close"}
    events = dict(original)
    for key in recipe.get("drop", []):
        del events[key]
    for k, edits in recipe.get("edit", {}).items():
        events[int(k)] = change(events[int(k)], edits)
    rows = list(events.values())
    for number, index, fields in recipe.get("add", []):
        rows.append(change(original[index], {**fields, "ordinal": number}))
    if "payment" in recipe:
        key, amount, at, arrival, known = recipe["payment"]
        enemy = original[key]
        if enemy.kind != "opposing":
            raise ValueError("An exercise receipt requires an opposing unit")
        rows.append(
            replace(
                enemy,
                ordinal=300,
                kind="payment",
                value=amount,
                occurred=stamp(at),
                received=stamp(arrival),
                known=stamp(known),
            )
        )
    if "gap" in recipe:
        at = stamp(recipe["gap"])
        rows.append(Event(start.player, start.index, 301, 1, "gap", at, at, at, value=1))
    if any(
        not clock(start.second) < r.occurred <= r.known <= clock(start.second + SPANS[-1])
        for r in rows
    ):
        raise ValueError("Variation extends beyond the two practice starts")

    for cut in sorted(CUTS):
        t = clock(start.anchor + cut)
        if not any(r.occurred <= t and (r.kind == "gap" or r.known > t) for r in rows):
            rows.append(
                Event(
                    start.player,
                    start.index,
                    9000 + cut,
                    1,
                    "close",
                    t,
                    t,
                    t,
                    batch=cohort(start.index),
                )
            )
    return tuple(sorted(rows, key=lambda r: (r.known, r.occurred, r.id)))
