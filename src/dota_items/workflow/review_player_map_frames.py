"""Single-second, team-visible map markers for the frozen developer reading cases."""

import gzip
import hashlib
import math
import re
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

from dota_items.contracts.review_study import partition_for
from dota_items.data.review_study_artifacts import verified_reference
from dota_items.data.review_study_conclusions import clip_id
from dota_items.data.review_study_projection import COORDINATES, LANE_CLASSES, world_position
from dota_items.data.source_io import MAX_BYTES, parse_source_json, read_source_bytes
from dota_items.workflow.review_player_selection import CLOSEOUT, CLOSEOUT_SHA256, REPORT_ROOT
from dota_items.workflow.review_study_report import decision_for_case

_SECONDS = re.compile(rb'^\s*\{\s*"t"\s*:\s*([0-9]+)\s*,')
_TEAM = {2: "radiant", 3: "dire"}


def _decision_frames(path, seconds):
    """Stream a match once, decoding only requested seconds and stopping at the last."""
    wanted = sorted(set(seconds))
    next_index = 0
    with gzip.open(path, "rb") as stream:
        while next_index < len(wanted) and (raw := stream.readline(MAX_BYTES + 1)):
            if len(raw) > MAX_BYTES:
                raise ValueError("Decision frame line exceeds the source limit")
            prefix = _SECONDS.match(raw)
            frame = None if prefix else parse_source_json(raw)
            t = int(prefix[1]) if prefix else frame["t"]
            if t > wanted[next_index]:
                break
            if t == wanted[next_index]:
                yield frame or parse_source_json(raw), hashlib.sha256(raw).hexdigest()
                next_index += 1
    if next_index != len(wanted):
        raise ValueError(f"Missing exact decision-second frame at {wanted[next_index]}")


def _decision_frame(path, second):
    return next(_decision_frames(path, [second]))


def _live_position(row):
    hp = row.get("health")
    if (
        type(row.get("life_state")) is not int
        or row["life_state"] != 0
        or type(hp) not in (int, float)
        or not math.isfinite(hp)
        or hp <= 0
    ):
        return None
    return world_position(row)


def _case_map(case, frame, roster):
    key, evidence = case["key"], case["evidence"]
    team = evidence["observer_team"]
    if (
        frame["status"] != "observed"
        or frame["t"] != key["t"]
        or frame["tick"] != evidence["tick"]
        or evidence["coordinate_space"] != "world"
        or team not in _TEAM
    ):
        raise ValueError("Decision frame time or perspective differs")
    view = _TEAM[team]
    points, enemies = [], {}
    observed_self = None
    names = set()
    for row in frame["heroes"]:
        name = row["hero"]
        if name in names or roster.get(name) != (row["team"], row["player_slot"]):
            raise ValueError("Frame hero identity differs from the bound native roster")
        names.add(name)
        # Use the actor's own state. Every other marker needs affirmative team visibility.
        if name != key["hero"] and row["visibility"].get(view) != "visible":
            continue
        pos = _live_position(row)
        if pos is None:
            continue
        if name == key["hero"]:
            if row["team"] != team or tuple(case["sequence"][-1][4:6]) != pos:
                raise ValueError("Observer position differs from the original decision")
            kind = "self"
            observed_self = pos
        elif row["team"] == team:
            kind = "ally"
        else:
            kind = "enemy"
            enemies[name] = pos
        points.append(dict(kind=kind, hero=name, x=pos[0], y=pos[1]))
    if observed_self is None:
        raise ValueError("Decision observer is missing from the frame")
    history = evidence["history"][-1]
    if (
        history["t"] != frame["t"]
        or any(m["tick"] != frame["tick"] for m in history["visible_enemies"])
        or {m["hero"]: tuple(m["pos"]) for m in history["visible_enemies"]} != enemies
    ):
        raise ValueError("Decision-second enemy markers differ from the original projection")

    visible_creeps = {}
    for unit in frame["units"]:
        if (
            unit["class_name"] not in LANE_CLASSES
            or unit["team"] not in _TEAM
            or unit["visibility"].get(view) != "visible"
        ):
            continue
        pos = _live_position(unit)
        if pos is None:
            continue
        kind = "allied_creep" if unit["team"] == team else "enemy_creep"
        points.append(dict(kind=kind, x=pos[0], y=pos[1]))
        if kind == "enemy_creep":
            visible_creeps[unit["entity_index"], unit["entity_serial"]] = pos
    for creep in evidence["visible_creeps"]:
        entity = creep["entity_index"], creep["entity_serial"]
        if visible_creeps.get(entity) != tuple(creep["pos"]):
            raise ValueError("The current wave does not match the decision's visible entities")
    return {"t": key["t"], "observer_team": view, "points": points}


def _match_inputs(binding, mid, protocol, root):
    if (
        binding["match_id"] != mid
        or binding["partition"] != "development"
        or partition_for(mid) != "development"
        or binding["build"] != 6999
    ):
        raise ValueError("Only bound build-6999 development matches can supply a map")
    directory = root / "prepared" / str(mid)
    manifest = parse_source_json(
        read_source_bytes(verified_reference(binding["parsed"], directory))
    )
    if (
        manifest["schema"] != "review-study-preparation/1"
        or manifest["match_id"] != mid
        or manifest["partition"] != "development"
        or manifest["patch"] != "7.42a"
        or manifest["build"] != 6999
        or manifest["protocol_sha256"] != protocol
        or manifest["prepared"] != binding["prepared"]
        or manifest["capture"] != binding["capture"]
    ):
        raise ValueError("The frozen decision and the frame manifest do not match")
    projection = parse_source_json(
        read_source_bytes(verified_reference(manifest["prepared"], directory))
    )
    capture = parse_source_json(
        read_source_bytes(
            verified_reference(manifest["capture"], directory), max_bytes=256 * 1024**2
        )
    )
    if (
        capture["schema"] != "review-study-capture/3"
        or capture["match_id"] != mid
        or capture["game_build"] != 6999
        or capture["coordinates"] != COORDINATES
        or capture["sampling"] != "first_tick_start_before_entity_updates"
        or projection["source_sha256"] != manifest["capture"]["sha256"]
        or projection["protocol_sha256"] != protocol
    ):
        raise ValueError("Decision capture coordinate, time or source identity differs")
    roster = {r["hero"]: (r["team"], r["player_slot"]) for r in capture["roster"]}
    frames = verified_reference(manifest["frames"], directory)
    return manifest, projection, roster, frames, capture


def _decision_identity(projection, case, clip, protocol):
    decision = decision_for_case(projection, case, protocol_sha256=protocol)
    if (
        clip_id(decision) != clip["clip_id"]
        or decision.input_sha256 != clip["input_sha256"]
        or decision.protocol_sha256 != clip["protocol_sha256"]
        or (clip["patch"], clip["build"]) != (decision.patch, decision.build)
    ):
        raise ValueError("Public report and prepared decision differ")
    return decision.input_sha256


def _read_match_maps(binding, mid, clips, protocol, root, *, complete, tower_geometry=None):
    manifest, projection, roster, frames, capture = _match_inputs(binding, mid, protocol, root)
    cases = {(c["key"]["hero"], c["key"]["t"]): c for c in projection["cases"]}
    if len(cases) != len(projection["cases"]):
        raise ValueError("Duplicate prepared decision")
    at_second = defaultdict(list)
    selected_keys = set()
    for clip in clips:
        key = clip["decision_key"]
        name = key["hero"], key["t"]
        if name in selected_keys or name not in cases or cases[name]["key"] != key:
            raise ValueError("Duplicate or missing prepared decision")
        selected_keys.add(name)
        case = cases[name]
        input_sha = _decision_identity(projection, case, clip, protocol)
        at_second[key["t"]].append((clip["clip_id"], case, input_sha))
    if complete and selected_keys != cases.keys():
        raise ValueError("Full development report omits prepared decisions")

    maps, sources = {}, {}
    for frame, raw_sha in _decision_frames(frames, at_second):
        for ident, case, input_sha in at_second[frame["t"]]:
            maps[ident] = _case_map(case, frame, roster)
            sources[ident] = {
                "match": mid,
                "input_sha256": input_sha,
                "manifest_sha256": binding["parsed"]["sha256"],
                "capture_sha256": manifest["capture"]["sha256"],
                "projection_sha256": manifest["prepared"]["sha256"],
                "frames_sha256": manifest["frames"]["sha256"],
                "raw_frame_sha256": raw_sha,
                "t": frame["t"],
                "tick": frame["tick"],
            }
    if tower_geometry is not None:
        from dota_items.workflow.review_casebook_enemies import read_enemy_contacts
        from dota_items.workflow.review_casebook_towers import match_tower_events, tower_context

        requests = {
            ident: {
                "t": frame["t"],
                "tick": sources[ident]["tick"],
                "observer_team": frame["observer_team"],
            }
            for ident, frame in maps.items()
        }
        contacts = read_enemy_contacts(frames, roster, requests)
        events = match_tower_events(capture, binding)
        for clip in clips:
            key = clip["decision_key"]
            ident = clip["clip_id"]
            sources[ident]["demo_sha256"] = binding["demo"]["sha256"]
            maps[ident]["enemy_contacts"] = contacts[ident]
            maps[ident]["tower_context"] = tower_context(
                cases[key["hero"], key["t"]], tower_geometry, events
            )
    return maps, sources


def _read_case_map(binding, clip, protocol, root):
    maps, sources = _read_match_maps(
        binding, clip["decision_key"]["match"], [clip], protocol, root, complete=False
    )
    ident = clip["clip_id"]
    return maps[ident], sources[ident]


def _report_context(public_report):
    closeout = parse_source_json(
        read_source_bytes(verified_reference({"path": str(CLOSEOUT), "sha256": CLOSEOUT_SHA256}))
    )
    source = closeout["report"]
    receipt_hash = source["study_receipt"]["sha256"]
    receipt_path = verified_reference(
        {"path": "study-receipt.json", "sha256": receipt_hash}, REPORT_ROOT
    )
    receipt = parse_source_json(read_source_bytes(receipt_path))
    if (
        receipt["sample_partition"] != "development"
        or receipt["evaluation_state"] != "sealed"
        or receipt["protocol_sha256"] != public_report["protocol_sha256"]
        or public_report["patch"] != "7.42a"
    ):
        raise ValueError("Unexpected report partition or protocol")
    return source, receipt


def _complete_groups(public_report, source, receipt):
    members = set(receipt["sample_matches"])
    bindings = {b["match_id"]: b for b in receipt["prepared"]}
    clips = public_report["clips"]
    if (
        members != bindings.keys()
        or len(members) != len(receipt["sample_matches"])
        or len(members) != len(receipt["prepared"])
        or len(members) != source["matches"]
        or receipt["matches"] != source["matches"]
        or len(clips) != receipt["cases"]
        or len(clips) != source["cases"]
        or any(
            b["partition"] != "development" or partition_for(mid) != "development"
            for mid, b in bindings.items()
        )
    ):
        raise ValueError("Development cohort or case denominator differs from the receipt")
    by_match = defaultdict(list)
    ids = set()
    for clip in clips:
        mid = clip["decision_key"]["match"]
        if mid not in members or clip["clip_id"] in ids:
            raise ValueError("Unregistered competition or duplicate clip in the development report")
        ids.add(clip["clip_id"])
        by_match[mid].append(clip)
    if by_match.keys() != members:
        raise ValueError("Full development report omits a registered match")
    return bindings, by_match


def _development_match(args):
    binding, clips, protocol, root, geometry = args
    mid = binding["match_id"]
    maps, sources = _read_match_maps(
        binding, mid, clips, protocol, root, complete=True, tower_geometry=geometry
    )
    return mid, maps, sources


def iter_development_maps(public_report, *, tower_geometry=None):
    """Yield all registered maps. Each worker only reads its own development match."""
    source, receipt = _report_context(public_report)
    bindings, by_match = _complete_groups(public_report, source, receipt)
    jobs = (
        (
            bindings[mid],
            by_match[mid],
            receipt["protocol_sha256"],
            REPORT_ROOT.parents[1],
            tower_geometry,
        )
        for mid in sorted(bindings)
    )
    if tower_geometry is None:
        yield from map(_development_match, jobs)
    else:
        # Enemy memory requires the preceding seconds of every match. Only the
        # parent publishes, in the original deterministic match order.
        with ProcessPoolExecutor(max_workers=3) as pool:
            yield from pool.map(_development_match, jobs)


def build_case_maps(selection, public_report):
    """Project only frozen selections, returned as player maps and facilitator-only sources."""
    source, receipt = _report_context(public_report)
    receipt_hash = source["study_receipt"]["sha256"]
    if (
        selection["source"]["study_receipt_sha256"] != receipt_hash
        or selection["source"]["public_sha256"] != source["public"]["sha256"]
        or selection["source"]["closeout_sha256"] != CLOSEOUT_SHA256
    ):
        raise ValueError("Selection does not bind the frozen development report")
    bindings = {b["match_id"]: b for b in receipt["prepared"]}
    clips = {clip["clip_id"]: clip for clip in public_report["clips"]}
    maps, sources = {}, {}
    for entry in selection["cases"]:
        ident, mid = entry["clip_id"], entry["match"]
        if (
            mid not in bindings
            or mid not in receipt["sample_matches"]
            or ident not in clips
            or ident in maps
            or clips[ident]["decision_key"]["match"] != mid
        ):
            raise ValueError("Selection contains a duplicate or unbound decision")
        maps[ident], sources[ident] = _read_case_map(
            bindings[mid], clips[ident], receipt["protocol_sha256"], REPORT_ROOT.parents[1]
        )
    return maps, {"study_receipt_sha256": receipt_hash, "sources": sources}
