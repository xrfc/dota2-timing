"""Project verified replay observations into facts, without advice or inference.

Inputs are headerless state/extras streams. The caller admits the exact replay,
checks source/producer integrity and verifies exhausted streams before publishing.
Observed changes compare adjacent seconds; missing observations never become zero
or bridge a gap. Item slot/name changes are not purchase or sale events.
"""

import math
import re
from collections import Counter
from copy import deepcopy

SCHEMA = "replay-facts/1"
NUMBERS = ("hp", "max_hp", "mana", "max_mana", "reliable_gold", "unreliable_gold")
MISSING_FIELDS = (*NUMBERS, "level", "life_state", "pos", "items", "item.name", "cash_balance")
QUALITY_FIELDS = {
    "status",
    "adapter_issue_count",
    "state_excluded_rows",
    "extras_excluded_rows",
    "core_missing",
    "errors",
}
CORE_FIELDS = {
    *("hero." + name for name in ("hp", "max_hp", "mana", "max_mana", "level", "pos")),
    *(kind + "." + name for kind in ("ability", "item") for name in ("name", "cd", "cd_len")),
}


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _finite(value):
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _quality(summary):
    if summary is None:
        return {"status": "unknown"}
    _require(type(summary) is dict and set(summary) <= QUALITY_FIELDS, "Invalid quality fields")
    _require(
        summary.get("status") in ("passed", "review_required", "unknown"),
        "Invalid quality status",
    )
    for key in ("adapter_issue_count", "state_excluded_rows", "extras_excluded_rows"):
        if key in summary:
            _require(type(summary[key]) is int and summary[key] >= 0, "Invalid quality count")
    if "core_missing" in summary:
        values = summary["core_missing"]
        _require(
            type(values) is dict
            and set(values) <= CORE_FIELDS
            and all(type(value) is int and value >= 0 for value in values.values()),
            "Invalid core missing counts",
        )
    if "errors" in summary:
        _require(
            type(summary["errors"]) is list
            and all(type(value) is str for value in summary["errors"]),
            "Invalid quality errors",
        )
    return deepcopy(summary)


def _reference(index, second, ordinal, field=None):
    pointer = f"/heroes/{ordinal}" + (f"/{field}" if field else "")
    return {"role": "state", "data_row_index": index, "t": second, "pointer": pointer}


def _items(value, missing):
    if value is None:
        missing["items"] += 1
        return None
    _require(type(value) is dict, "Invalid observed item container")
    result = {}
    for slot, item in value.items():
        _require(
            type(slot) is str
            and slot.isdecimal()
            and str(int(slot)) == slot
            and 0 <= int(slot) <= 16
            and type(item) is dict,
            "Invalid observed item slot",
        )
        name = item.get("name")
        _require(name is None or (type(name) is str and bool(name.strip())), "Invalid item name")
        missing["item.name"] += name is None
        result[slot] = name
    return dict(sorted(result.items(), key=lambda pair: int(pair[0])))


def _snapshot(hero, index, second, ordinal, missing, negative):
    result = {"t": second, "source_ref": _reference(index, second, ordinal)}
    for key in NUMBERS:
        value = hero.get(key)
        _require(value is None or _finite(value), f"Invalid observed {key}")
        missing[key] += value is None
        negative[key] += value is not None and value < 0
        result[key] = value
    for key in ("level", "life_state"):
        value = hero.get(key)
        _require(value is None or type(value) is int, f"Invalid observed {key}")
        if key == "life_state":
            _require(value is None or value in (0, 1, 2), "Unsupported observed life state")
        missing[key] += value is None
        negative[key] += value is not None and value < 0
        result[key] = value
    point = hero.get("pos")
    _require(
        point is None
        or (type(point) in (list, tuple) and len(point) == 2 and all(map(_finite, point))),
        "Invalid observed position",
    )
    missing["pos"] += point is None
    result["pos"] = list(point) if point is not None else None
    result["items"] = _items(hero.get("items"), missing)
    cash = None
    if result["reliable_gold"] is not None and result["unreliable_gold"] is not None:
        total = result["reliable_gold"] + result["unreliable_gold"]
        if _finite(total):
            cash = total
    result["cash_balance"] = cash
    missing["cash_balance"] += cash is None
    return result


def _known(value):
    return value is not None and (
        not isinstance(value, dict) or all(v is not None for v in value.values())
    )


def _change(before, current, field):
    left, right = before[field], current[field]
    if not _known(left) or not _known(right) or left == right:
        return None
    refs = []
    for row in (before, current):
        reference = dict(row["source_ref"])
        reference["pointer"] += "/" + field
        refs.append(reference)
    return {
        "previous_t": before["t"],
        "t": current["t"],
        "from": deepcopy(left),
        "to": deepcopy(right),
        "source_refs": refs,
    }


def _seconds(rows, duration, kind):
    _require(
        rows is not None and not isinstance(rows, (str, bytes, dict)), f"Invalid {kind} stream"
    )
    try:
        iterator = iter(rows)
    except TypeError as error:
        raise ValueError(f"Invalid {kind} stream") from error
    count = 0
    for index, row in enumerate(iterator):
        _require(type(row) is dict, f"Invalid {kind} row")
        second = row.get("t")
        _require(
            type(second) is int and second == index and second <= duration,
            f"{kind} rows must cover exactly 0..duration in order",
        )
        count += 1
        yield index, row
    _require(count == duration + 1, f"{kind} rows must cover exactly 0..duration in order")


def project_facts(
    state_rows,
    extras_rows,
    *,
    match_id,
    patch,
    game_build,
    duration,
    checkpoint_seconds=60,
    quality_summary=None,
):
    """Return whitelisted observations after naturally exhausting both input streams.

    ``data_row_index`` is zero-based after removing the channel header; ``pointer``
    addresses that data row, not a gzip text line. Cash is the sum of two observed
    balances only when both are finite; it never represents income. This pure
    function cannot authenticate a source or grant downstream gameplay/model use.
    """
    _require(type(match_id) is int and match_id > 0, "Invalid match ID")
    _require(type(patch) is str and re.fullmatch(r"\d+\.\d+[a-z]?", patch), "Exact patch required")
    _require(type(game_build) is int and game_build > 0, "Invalid observed game build")
    _require(type(duration) is int and 0 <= duration <= 86400, "Invalid duration")
    _require(
        type(checkpoint_seconds) is int and checkpoint_seconds > 0, "Invalid checkpoint interval"
    )
    quality = _quality(quality_summary)
    checkpoints = sorted({0, duration, *range(0, duration + 1, checkpoint_seconds)})
    checkpoint_set = set(checkpoints)
    heroes, previous, identities = {}, {}, None
    missing_all, negative_all = Counter(), Counter()
    state_count = 0
    for index, row in _seconds(state_rows, duration, "state"):
        frame = row.get("heroes")
        _require(type(frame) is list and len(frame) == 10, "Expected ten heroes per state row")
        current_identities = {}
        for ordinal, hero in enumerate(frame):
            _require(type(hero) is dict, "Invalid state hero")
            pid, name, team = hero.get("player_id"), hero.get("hero"), hero.get("team")
            _require(
                type(pid) is int and pid in range(10) and pid not in current_identities,
                "Invalid or duplicate state player identity",
            )
            _require(type(name) is str and bool(name.strip()), "Missing state hero identity")
            _require(type(team) is int and team in (2, 3), "Invalid observed team")
            current_identities[pid] = (name, team)
            if pid not in heroes:
                heroes[pid] = {
                    "player_id": pid,
                    "hero": name,
                    "team": team,
                    "checkpoints": [],
                    "level_changes": [],
                    "life_state_changes": [],
                    "item_changes": [],
                    "missing_fields": Counter({key: 0 for key in MISSING_FIELDS}),
                    "negative_fields": Counter(),
                }
            target = heroes[pid]
            current = _snapshot(
                hero, index, row["t"], ordinal, target["missing_fields"], target["negative_fields"]
            )
            before = previous.get(pid)
            if before is not None:
                for field, output in (
                    ("level", "level_changes"),
                    ("life_state", "life_state_changes"),
                    ("items", "item_changes"),
                ):
                    event = _change(before, current, field)
                    if event is not None:
                        target[output].append(event)
            if row["t"] in checkpoint_set:
                target["checkpoints"].append(current)
            previous[pid] = current
        _require(
            len({name for name, _ in current_identities.values()}) == 10, "Duplicate hero identity"
        )
        if identities is None:
            identities = current_identities
        _require(current_identities == identities, "State hero identity changed")
        state_count += 1
    extras_count, extras_missing = (
        0,
        Counter({key: 0 for key in ("creeps", "watchers", "outposts", "scan")}),
    )
    for _, row in _seconds(extras_rows, duration, "extras"):
        for key in extras_missing:
            value = row.get(key)
            _require(
                value is None or type(value) is (dict if key == "scan" else list),
                f"Invalid extras {key}",
            )
            extras_missing[key] += value is None
        extras_count += 1
    for target in heroes.values():
        missing_all.update(target["missing_fields"])
        negative_all.update(target["negative_fields"])
        target["missing_fields"] = dict(target["missing_fields"])
        target["negative_fields"] = {
            key: value for key, value in target["negative_fields"].items() if value
        }
    return {
        "schema": SCHEMA,
        "match_id": match_id,
        "patch": patch,
        "game_build": game_build,
        "duration": duration,
        "checkpoint_seconds": checkpoint_seconds,
        "position_coordinate_space": "source_state_values_uninterpreted",
        "purpose": "engineering_fact_review",
        "omniscient": True,
        "observer_safe": False,
        "training_allowed": False,
        "action_advice_allowed": False,
        "scoring_allowed": False,
        "coverage": {
            "expected_rows": duration + 1,
            "state_rows": state_count,
            "extras_rows": extras_count,
            "hero_observations": state_count * 10,
            "checkpoint_times": checkpoints,
            "extras_missing_fields": dict(extras_missing),
        },
        "diagnostics": {
            "missing_fields": dict(missing_all),
            "negative_fields": {key: value for key, value in negative_all.items() if value},
            "quality_summary": quality,
        },
        "heroes": [heroes[pid] for pid in sorted(heroes)],
        "limits": [
            "Omniscient replay observations do not establish what a player knew at the time.",
            "Changes are observed between adjacent sampled seconds, not exact event timestamps.",
            "Item slot/name changes do not identify purchases, sales, transfers or item use.",
            "Cash is an observed balance, not income; missing components remain unknown.",
            "Extras coverage does not certify camp, vision or other gameplay semantics.",
            "Positions preserve source values without a world-map transform "
            "or visibility inference.",
            "Source references use zero-based data_row_index after the header "
            "and a row JSON pointer.",
        ],
    }
