"""Time-separated, hash-bound native inputs for the original opening-wave cases."""

import math
from functools import lru_cache
from pathlib import Path

from dota_items.contracts.review_study import LIMITS, PATCH, partition_for
from dota_items.data.resource_identity import kv_scalar
from dota_items.data.review_study_artifacts import verified_reference
from dota_items.data.review_study_projection import CAPTURE_SCHEMA, COORDINATES, world_position
from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.sources.review_study_clock import (
    pass_receipt,
    validate_clock,
    validate_event_clocks,
)
from dota_items.workflow.review_study_processing import _frames

REPO = Path(__file__).resolve().parents[3]
STUDY = REPO / "data/review-study-742a-20261202"
CLOSEOUT = "docs/acceptance/review-study-development-20261203.json"
CLOSEOUT_SHA256 = "002fb5ff31b062be2a2f33a9411948b0f0537e41a656534ac1841b2ea8b50e03"
REPORT = STUDY / "reports/development-models-v2-001/study-receipt.json"
STATIC = REPO / "knowledge/game-files/snapshots/2026-12-01"
STATIC_MANIFEST_SHA = "a1a14dd18403f7d58a46b1c0c425b19012dca0845a503be6b537571f107796c4"
SIDE = {2: "radiant", 3: "dire"}
ROLES = ("actor", "partner", "opponent")
WINDOW = 8
ABILITY_FIELDS = (
    "name",
    "level",
    "cd",
    "cd_len",
    "mana_cost",
    "hidden",
    "activated",
    "charges",
    "charge_restore",
    "toggled",
    "in_phase",
)


def _read(ref, root, limit=64 * 1024**2):
    return parse_source_json(read_source_bytes(verified_reference(ref, root), max_bytes=limit))


def _cohort():
    closeout = _read({"path": CLOSEOUT, "sha256": CLOSEOUT_SHA256}, REPO)
    ref = closeout["report"]["study_receipt"]
    if ref["path"] != REPORT.relative_to(REPO).as_posix():
        raise ValueError("Unexpected original development receipt")
    receipt = _read(ref, REPO)
    bindings = {row["match_id"]: row for row in receipt["prepared"]}
    count = LIMITS["development_matches"]
    if not (
        receipt["schema"] == "review-study-app-export/1"
        and receipt["sample_partition"] == "development"
        and receipt["evaluation_state"] == "sealed"
        and receipt["evaluation_receipt"] is None
        and receipt["matches"] == len(bindings) == len(receipt["prepared"]) == count
        and len(receipt["sample_matches"]) == count
        and set(bindings) == set(receipt["sample_matches"])
        and all(
            row["partition"] == partition_for(mid) == "development" and row["build"] == 6999
            for mid, row in bindings.items()
        )
    ):
        raise ValueError("Expected exactly the 140 registered development matches")
    return bindings, receipt["protocol_sha256"]


def source_bindings():
    """Return the original development bindings keyed by match, with the evaluation sealed."""
    return _cohort()[0]


def _inputs(binding, cases):
    bindings, protocol = _cohort()
    mid = binding["match_id"]
    if bindings.get(mid) != binding:
        raise ValueError("Unregistered development binding")
    root = STUDY / "prepared" / str(mid)
    manifest = _read(binding["parsed"], root)
    if not (
        manifest["schema"] == "review-study-preparation/1"
        and manifest["match_id"] == mid
        and manifest["protocol_sha256"] == protocol
        and manifest["patch"] == PATCH
        and manifest["build"] == 6999
        and manifest["partition"] == "development"
        and all(
            manifest[key] == binding[key] for key in ("capture", "demo", "prepared", "metadata")
        )
    ):
        raise ValueError("Native preparation differs from its registered development match")
    players = manifest["identity_check"]["players"]
    slots = {*range(5), *range(128, 133)}
    roster = {p["npc_name"]: (2 if p["player_slot"] < 5 else 3, p["player_slot"]) for p in players}
    if not (len(roster) == len(players) == 10 and {slot for _, slot in roster.values()} == slots):
        raise ValueError("Invalid native hero roster")
    if len({case["id"] for case in cases}) != len(cases):
        raise ValueError("Duplicate opening cases")
    for case in cases:
        t, team = case["t"], case["team"]
        if not (
            team in SIDE
            and type(t) is int
            and 0 <= t < 600 - WINDOW
            and case["id"] == f"{mid}-{team}-{t}"
            and case["frames"][-1]["t"] == t
            and len({case[role] for role in ROLES}) == 3
            and all(
                roster.get(case[role], (None,))[0] == (5 - team if role == "opponent" else team)
                for role in ROLES
            )
        ):
            raise ValueError("Case identity, time or side differs from its registered match")
    return root, manifest, roster


@lru_cache(maxsize=1)
def _static_files():
    inventory = _read({"path": "manifest.json", "sha256": STATIC_MANIFEST_SHA}, STATIC)
    refs = {r["file"]: {"path": r["file"], "sha256": r["sha256"]} for r in inventory["records"]}
    steam = read_source_bytes(verified_reference(refs["sources/steam.inf"], STATIC)).splitlines()
    if b"ClientVersion=6999" not in steam or b"ServerVersion=6999" not in steam:
        raise ValueError("Hero base ranges require the registered build 6999 resources")
    return refs


@lru_cache(maxsize=160)
def _hero_static(hero):
    ref = _static_files().get(f"sources/scripts/npc/heroes/{hero}.txt")
    if ref is None:
        return None, None
    text = read_source_bytes(verified_reference(ref, STATIC)).decode("utf-8")
    try:
        attack_range = int(kv_scalar(text, ("DOTAHeroes", hero, "AttackRange")))
    except ValueError:
        attack_range = None  # Omitted, inherited, symbolic or ambiguous.
    grasp = None
    if hero == "npc_dota_hero_medusa":
        grasp = int(
            kv_scalar(
                text,
                (
                    "DOTAHeroes",
                    hero,
                    "AbilityDefinitions",
                    "medusa_gorgon_grasp",
                    "AbilityCastRange",
                ),
            )
        )
    return attack_range, grasp


def _samples(root, manifest, roster, seconds):
    frames = {}
    if not seconds:
        return frames
    maximum = max(seconds)
    previous = (-1, -1)
    path = verified_reference(manifest["frames"], root)
    for frame in _frames(path):
        t, tick = frame["t"], frame["tick"]
        if type(t) is not int or type(tick) is not int or t <= previous[0] or tick <= previous[1]:
            raise ValueError("Native second samples are not ordered")
        previous = (t, tick)
        if t in seconds:
            names = {}
            for row in frame["heroes"]:
                name = row["hero"]
                if name in names or roster.get(name) != (row["team"], row["player_slot"]):
                    raise ValueError("Hero does not match native roster slot")
                names[name] = row
            frames[t] = {**frame, "heroes": names}
        if t >= maximum:
            break
    if set(frames) != seconds:
        raise ValueError("Registered case window lacks native frame coverage")
    return frames


def _state(frame, hero, team, *, abilities=False):
    row = frame["heroes"].get(hero, {})
    visible = row.get("visibility", {}).get(SIDE[team]) == "visible"
    hp = row.get("health") if visible else None
    life = row.get("life_state") if visible else None
    alive = True if life == 0 and hp is not None and hp > 0 else False if life in (1, 2) else None
    point = world_position(row) if alive is True else None
    state = dict(
        hero=hero,
        hp=hp,
        alive=alive,
        max_hp=row.get("max_health") if visible else None,
        mana=row.get("mana") if visible else None,
        max_mana=row.get("max_mana") if visible else None,
        x=point[0] if point else None,
        y=point[1] if point else None,
    )
    if abilities:
        attack_range, grasp = _hero_static(hero)
        slots = []
        if visible and row.get("team") == team:
            for native in row["abilities"]:
                if native["name"].startswith("special_bonus_"):
                    continue
                slot = {key: native.get(key) for key in ABILITY_FIELDS}
                if native["name"] == "medusa_gorgon_grasp" and grasp is not None:
                    slot["base_cast_range"] = grasp
                slots.append(slot)
        state.update(
            abilities=slots,
            attack_range=attack_range,
            attack_range_basis="build_6999_hero_base" if attack_range is not None else None,
        )
    return state


def _gap(partner, opponent):
    if partner["x"] is None or opponent["x"] is None:
        return None
    return math.hypot(partner["x"] - opponent["x"], partner["y"] - opponent["y"])


def _last_hits(frame, case, role):
    row = frame["heroes"].get(case[role], {})
    value = row.get("counters", {}).get("last_hits")
    if (
        row.get("visibility", {}).get(SIDE[case["team"]]) == "visible"
        and row.get("life_state") == 0
        and (row.get("health") or 0) > 0
        and world_position(row)
        and type(value) is int
        and value >= 0
    ):
        return value
    return None


def _anchor(frame, case):
    latest = case["frames"][-1]
    points = {p["id"]: p for p in latest["heroes"]}
    for role in ROLES:
        name = case[role]
        point = points[name]
        state = _state(frame, name, case["team"])
        if (
            state["alive"] is not True
            or any(
                state[key] != point[key] for key in ("hp", "max_hp", "mana", "max_mana", "x", "y")
            )
            or point["role"] != ("enemy" if role == "opponent" else role)
        ):
            raise ValueError("Decision-second hero anchor differs from the published case")
    if any(_last_hits(frame, case, role) != case[role + "_lh"] for role in ("actor", "partner")):
        raise ValueError("Decision counters differ from the published case")
    target = next((p for p in latest["creeps"] if p["id"] == case["target"]), None)
    raw = next(
        (
            r
            for r in frame["units"]
            if f"{r['entity_index']}-{r['entity_serial']}" == case["target"]
        ),
        None,
    )
    if not (
        target
        and raw
        and raw["visibility"].get(SIDE[case["team"]]) == "visible"
        and raw["life_state"] == 0
        and raw["health"] == target["hp"]
        and raw["max_health"] == target["max_hp"]
        and raw["team"] == target["team"]
        and world_position(raw) == (target["x"], target["y"])
    ):
        raise ValueError("Decision-second creep anchor differs from the published case")


def read_decision_evidence(binding, cases):
    """Read only decision-side frames. Never open the combat log or future windows."""
    root, manifest, roster = _inputs(binding, cases)
    frames = _samples(root, manifest, roster, {c["t"] for c in cases})
    result = {}
    for case in cases:
        frame = frames[case["t"]]
        _anchor(frame, case)
        states = {
            role + "_state": _state(frame, case[role], case["team"], abilities=role != "opponent")
            for role in ROLES
        }
        result[case["id"]] = dict(
            id=case["id"],
            t=case["t"],
            tick=frame["tick"],
            **states,
            gap=_gap(states["partner_state"], states["opponent_state"]),
        )
    return result


def _event_source(root, manifest, roster):
    capture = _read(manifest["capture"], root, 256 * 1024**2)
    clock, parser = capture["clock"], capture["parser_evidence"]
    if not (
        capture["schema"] == CAPTURE_SCHEMA
        and capture["match_id"] == parser["match_id"] == manifest["match_id"]
        and capture["game_build"] == parser["game_build"] == 6999
        and capture["coordinates"] == COORDINATES
        and capture["sampling"] == "first_tick_start_before_entity_updates"
        and capture["event_time_basis"] == "reception_tick"
        and parser == clock["parser"]
        and clock["compat_manifest_sha256"]
        == capture["compat_manifest_sha256"]
        == manifest["compat_manifest_sha256"]
        and capture["second_pass"] == pass_receipt(clock)
        and len(capture["roster"]) == 10
        and {r["hero"]: (r["team"], r["player_slot"]) for r in capture["roster"]} == roster
    ):
        raise ValueError("Follow-up capture has a different match, native clock, roster or build")
    mapping, selected = validate_clock(clock)
    validate_event_clocks(capture["events"], clock, mapping)
    return {t: (tick, net_tick) for t, tick, net_tick in selected}, [
        e for e in capture["events"] if 0 <= e["t"] < 600
    ]


def _hero_event(event, side, roster, *, optional_team=False):
    expected = roster[event[side + "_name"]][0]
    given = event.get(side + "_team")
    return (
        event.get(side + "_is_hero_present") is True
        and event.get(side + "_is_hero") is True
        and event.get(side + "_is_illusion_present") is True
        and event.get(side + "_is_illusion") is False
        and (given == expected or (optional_team and given is None))
    )


def _window_events(case, events, roster, first, stop, skills):
    pair = {case["actor"], case["partner"]}
    damage, casts = [], []
    damage_uncertain = casts_uncertain = 0
    for event in events:
        if not first <= event["tick"] < stop:
            continue
        kind, actor, target = event["log_type"], event["attacker_name"], event["target_name"]
        visible = event.get("visible_" + SIDE[case["team"]]) is True
        time = {"tick": event["tick"], "t": event["t"]}
        if (
            kind == "DAMAGE"
            and pair.intersection((actor, target))
            and actor in roster
            and target in roster
            and roster[actor][0] != roster[target][0]
        ):
            if any(
                event.get(k + "_is_illusion_present") is True
                and event.get(k + "_is_illusion") is True
                for k in ("attacker", "target")
            ):
                continue
            value = event.get("value")
            if (
                visible
                and all(_hero_event(event, k, roster) for k in ("attacker", "target"))
                and type(value) in (int, float)
                and math.isfinite(value)
                and value >= 0
            ):
                damage.append({**time, "attacker": actor, "target": target, "value": value})
            else:
                damage_uncertain += 1
        if kind == "ABILITY" and actor in pair:
            ability = event.get("inflictor_name")
            if (
                visible
                and _hero_event(event, "attacker", roster, optional_team=True)
                and ability in skills[actor]
            ):
                casts.append({**time, "actor": actor, "ability": ability})
            elif not (
                event.get("attacker_is_illusion_present") is True
                and event.get("attacker_is_illusion") is True
            ):
                casts_uncertain += 1
    return dict(
        damage=damage,
        damage_uncertain=damage_uncertain,
        casts=casts,
        casts_uncertain=casts_uncertain,
        casts_window_known=True,
    )


def _followup(case, frames, events, roster):
    start, end = case["t"], case["t"] + WINDOW
    first, stop = frames[start]["tick"], frames[end]["tick"]
    _anchor(frames[start], case)
    states = {role + "_state": _state(frames[end], case[role], case["team"]) for role in ROLES}
    gaps = [
        _gap(
            _state(frames[t], case["partner"], case["team"]),
            _state(frames[t], case["opponent"], case["team"]),
        )
        for t in (start, end)
    ]
    skills = {
        case[role]: {a["name"] for a in frames[start]["heroes"][case[role]]["abilities"]}
        for role in ("actor", "partner")
    }
    counters = [
        (t, n)
        for t in range(start, end + 1)
        if (n := _last_hits(frames[t], case, "actor")) is not None
    ]
    increases = []
    for (t1, n1), (t2, n2) in zip(counters, counters[1:], strict=False):
        if n2 < n1:
            raise ValueError("Decreasing observed cumulative last-hit counter")
        if n2 > n1:
            increases.append(
                dict(
                    from_t=t1,
                    to_t=t2,
                    from_tick=frames[t1]["tick"],
                    to_tick=frames[t2]["tick"],
                    increase=n2 - n1,
                )
            )
    last_hits = counters[-1][1] - case["actor_lh"] if counters[-1][0] == end else None
    return dict(
        id=case["id"],
        start=start,
        end=end,
        start_tick=first,
        end_tick=stop,
        last_hits=last_hits,
        last_hit_increases=increases,
        target_last_hit_by=None,
        gap_start=gaps[0],
        gap_end=gaps[1],
        **states,
        **_window_events(case, events, roster, first, stop, skills),
    )


def read_followup_evidence(binding, cases):
    """Open actual follow-up only after the calling workflow has frozen its predictions."""
    root, manifest, roster = _inputs(binding, cases)
    if not cases:
        return {}
    native, events = _event_source(root, manifest, roster)
    seconds = {s for case in cases for s in range(case["t"], case["t"] + WINDOW + 1)}
    frames = _samples(root, manifest, roster, seconds)
    if any(native.get(t) != (frame["tick"], frame["net_tick"]) for t, frame in frames.items()):
        raise ValueError("Outcome frames differ from their native event clock")
    return {case["id"]: _followup(case, frames, events, roster) for case in cases}
