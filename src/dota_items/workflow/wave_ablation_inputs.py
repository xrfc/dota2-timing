"""Read only the immutable #94 cloud02 pilot decisions and meeting outcomes."""

import math
from collections import Counter
from hashlib import sha256
from pathlib import Path

from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.storage import inside

ROOT = Path(__file__).resolve().parents[3]
SOURCE = "reports/lane-forecast-001/pilot/cloud02"
FROZEN_SHA256 = "686ee65df678a1c3db63924b3954267c0495137039c4e5a701b56f41a84cf1fb"
RESULTS_SHA256 = "79b7c2484070844cc1cc8dead09fa92f5ba3be979c19a1dda29a4ef326078ab5"
STATE = (
    "state_actor_distance",
    "state_front_progress",
    "state_hp_gap",
    "state_side",
    "state_static_distance",
    "state_time",
)
_SCORES = ("lr_state", "simple_accuracy", "simple_brier", "legacy", "fixed", "mechanism")
_SCREEN = {"considered": 1080, "eligible": 567, "no_actor": 238, "no_front": 275}
_COUNTS = {0: 200, 1: 131, 2: 124, None: 112}
_BUILDS = {"7011": 7, "7014": 9, "7015": 1, "7016": 13}


def _verified(filename, expected):
    data = read_source_bytes(inside(ROOT, f"{SOURCE}/{filename}"))
    if sha256(data).hexdigest() != expected:
        raise ValueError(f"Changed cloud02 {filename} SHA-256")
    return parse_source_json(data)


def _roster(frozen, result):
    header = frozen["header"]
    matches, sources = header["matches"], frozen["sources"]
    if (
        header["schema"] != "lane-forecast-freeze/1"
        or result["schema"] != "lane-forecast-results/1"
        or not header["scope"] == result["scope"] == "pilot"
        or result["development_only"] is not True
        or result["frozen_sha256"] != FROZEN_SHA256
        or not frozen["screening"] == result["screening"] == _SCREEN
        or len(matches) != 30
        or any(type(m) is not int or m <= 0 for m in matches)
        or matches != sorted(set(matches))
        or set(sources) != {str(m) for m in matches}
        or any(sources[str(m)]["match_id"] != m for m in matches)
        or not Counter(str(s["build"]) for s in sources.values()) == result["builds"] == _BUILDS
    ):
        raise ValueError("Different pilot, source roster or screening")
    return {m: i % 5 for i, m in enumerate(matches)}


def _state(packet, expected):
    """Reconcile all six values against the frozen anchor, without later observations."""
    mid, team, t = packet["match"], packet["team"], packet["t"]
    before = packet["before"]
    if (
        type(mid) is not int
        or type(team) is not int
        or team not in (2, 3)
        or type(t) is not int
        or t not in range(40, 551, 30)
        or packet["id"] != f"{mid}-{team}-{t}"
        or any(before[k] != packet[k] for k in ("id", "match", "team", "t"))
        or before["lane"] != ("bot" if team == 2 else "top")
        or before["launch"] != t - 10
        or before["frames"][-1]["t"] != t
        or any(frame["t"] > t for frame in before["frames"])
    ):
        raise ValueError("Invalid frozen anchor or perspective")
    heroes = [h for h in before["frames"][-1]["heroes"] if h["id"] == before["actor"]]
    if len(heroes) != 1 or heroes[0]["team"] != team:
        raise ValueError("Missing or ambiguous visible actor")
    hero, front = heroes[0], before["front"]
    balance = before["balance"]
    gap = balance["own"]["hp_units"] - balance["enemy"]["hp_units"]
    direction = 1 if gap >= 1 else 2 if gap <= -1 else 0
    sign = 1 if team == 2 else -1
    offset = sign * (0, 650, -650)[direction] / math.sqrt(2)
    x, y = front["x"], front["y"]
    checks = (
        math.hypot(x - hero["x"], y - hero["y"]),
        (x + y) / math.sqrt(2) * sign,
        gap,
        team,
        math.hypot(x + offset - hero["x"], y + offset - hero["y"]),
        t,
    )
    state = packet["features"]["state"]
    if (
        type(expected) is not int
        or expected != direction
        or set(state) != set(STATE)
        or any(
            type(state[k]) not in (int, float)
            or not math.isfinite(state[k])
            or not math.isclose(state[k], v, rel_tol=0, abs_tol=1e-9)
            for k, v in zip(STATE, checks, strict=True)
        )
    ):
        raise ValueError("Frozen meeting state disagrees with the visible anchor")
    return {k: state[k] for k in STATE}


def _scores(record, row, expected, mechanism):
    if record is None or any(
        type(record[k]) is not int or record[k] != row[k]
        for k in ("match", "team", "t", "fold", "observed")
    ):
        raise ValueError("Missing or inconsistent out-of-fold meeting row")
    scores = {k: record["scores"][k] for k in _SCORES}
    for p in scores.values():
        if (
            len(p) != 3
            or any(type(v) not in (int, float) or not 0 <= v <= 1 for v in p)
            or not math.isclose(math.fsum(p), 1, rel_tol=0, abs_tol=1e-9)
        ):
            raise ValueError("Invalid meeting probability vector")
    for name, c in (("legacy", expected), ("mechanism", mechanism), ("fixed", 0)):
        if scores[name] != [int(i == c) for i in range(3)]:
            raise ValueError("Frozen control prediction differs from its score")
    if scores["simple_accuracy"] != scores["mechanism"]:
        raise ValueError("Unexpected simple classification reference")
    return scores


def _rows(frozen, result):
    folds = _roster(frozen, result)
    packets, labels = frozen["packets"], result["labels"]
    predictions = result["tasks"]["meeting"]["oof"]
    oof = {r["id"]: r for r in predictions}
    if (
        len(packets) != len(labels)
        or len(packets) != _SCREEN["eligible"]
        or set(labels) != {p["id"] for p in packets}
        or len(oof) != len(predictions)
    ):
        raise ValueError("Duplicated or incomplete decision inventory")
    rows = []
    for packet in packets:
        key, mid = packet["id"], packet["match"]
        label = labels[key]["meeting"]
        y, reason = label["observed"], label["reason"]
        if (
            mid not in folds
            or (y is not None and (type(y) is not int or y not in range(3)))
            or (y is None and (not isinstance(reason, str) or not reason))
            or (y is not None and reason is not None)
        ):
            raise ValueError("Invalid match or meeting outcome")
        row = {k: packet[k] for k in ("id", "match", "team", "t")}
        row.update(
            fold=folds[mid],
            state=_state(packet, label["expected"]),
            observed=y,
            reason=reason,
            scores=None,
        )
        if y is not None:
            row["scores"] = _scores(
                oof.pop(key, None),
                row,
                label["expected"],
                packet["guesses"]["meeting"]["mechanism"],
            )
        rows.append(row)
    known = [r for r in rows if r["observed"] is not None]
    if (
        oof
        or Counter(r["observed"] for r in rows) != _COUNTS
        or {r["match"] for r in known} != set(folds)
    ):
        raise ValueError("Changed meeting denominator")
    for fold in range(5):
        counts = Counter(r["observed"] for r in known if r["fold"] != fold)
        prior = [counts[c] / counts.total() for c in range(3)]
        if any(r["scores"]["simple_brier"] != prior for r in known if r["fold"] == fold):
            raise ValueError("Unexpected training-only probability reference")
    return rows


def read():
    """Return the original header and all selected anchors, including unscorable ones."""
    frozen = _verified("frozen.json", FROZEN_SHA256)
    result = _verified("results.json", RESULTS_SHA256)
    return frozen["header"], _rows(frozen, result)
