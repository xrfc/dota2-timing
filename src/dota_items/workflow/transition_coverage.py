"""Audit presence in [600, 900) without importing the later carry assignment or outcomes."""

from concurrent.futures import ProcessPoolExecutor
from functools import partial
from itertools import islice, takewhile

from dota_items.data import carry_front_coverage, carry_retention
from dota_items.data import carry_transition as transition
from dota_items.data.review_study_artifacts import verified_reference
from dota_items.data.review_study_projection import CAPTURE_SCHEMA, COORDINATES
from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.sources.review_study_clock import (
    pass_receipt,
    validate_clock,
    validate_event_clocks,
)
from dota_items.sources.review_study_decoder import validate_decoder_evidence
from dota_items.storage import digest, json_bytes
from dota_items.workflow import whole_wave_inputs as native
from dota_items.workflow.review_study_processing import _frames


def transition_clock(capture, manifest, *, verify_events=False):
    """Verify both passes and the full inventory, then exclude post-game callbacks."""
    parser, clock = capture["parser_evidence"], capture["clock"]
    decoder = validate_decoder_evidence(capture.get("decoder_evidence"))
    repeated = validate_decoder_evidence(capture.get("second_pass_decoder_evidence"))
    if not (
        capture["schema"] == CAPTURE_SCHEMA
        and capture.get("omniscient") is True
        and type(capture["match_id"]) is int
        and capture["match_id"] == parser["match_id"] == manifest["match_id"]
        and decoder == repeated
        and type(capture["game_build"]) is int
        and capture["game_build"] == parser["game_build"] == decoder["schema_game_build"] == 6999
        and capture["coordinates"] == COORDINATES
        and capture["sampling"] == "first_tick_start_before_entity_updates"
        and capture["event_time_basis"] == "reception_tick"
        and json_bytes(clock["parser"]) == json_bytes(parser)
        and clock["compat_manifest_sha256"]
        == capture["compat_manifest_sha256"]
        == manifest["compat_manifest_sha256"]
        and json_bytes(capture["second_pass"]) == json_bytes(pass_receipt(clock))
    ):
        raise ValueError("Different capture identity or native clock")
    mapping, selected = validate_clock(clock)
    if verify_events:
        validate_event_clocks(capture["events"], clock, mapping)
    # Check the full clock manifest, not just the playable prefix we project.
    if not (
        type(capture.get("frame_count")) is int
        and capture["frame_count"] == len(selected)
        and type(capture.get("last_observed_second")) is int
        and capture["last_observed_second"] == selected[-1][0]
    ):
        raise ValueError("Capture inventory differs from its native clock")
    return list(takewhile(lambda sample: sample[1] < parser["post_game_tick"], selected))


def registered_capture(binding):
    """Open the pinned development preparation and its authenticated capture header."""
    base, manifest = native._registered(binding)
    raw = read_source_bytes(verified_reference(manifest["capture"], base), max_bytes=256 * 1024**2)
    return base, manifest, parse_source_json(raw)


def _source(capture, manifest):
    selected = transition_clock(capture, manifest)
    roster = {row["hero"]: (row["team"], row["player_slot"]) for row in capture["roster"]}
    players = manifest["identity_check"]["players"]
    if not (
        len(roster) == len(capture["roster"]) == len(players) == 10
        and all(
            isinstance(name, str) and name and type(team) is int and type(slot) is int
            for name, (team, slot) in roster.items()
        )
        and all(type(p["player_slot"]) is int for p in players)
        and {p["player_slot"] for p in players} == native.SLOTS
        and {p["npc_name"] for p in players} == roster.keys()
        and all(
            roster.get(p["npc_name"]) == (2 if p["player_slot"] < 5 else 3, p["player_slot"])
            for p in players
        )
    ):
        raise ValueError("Unregistered native roster")
    return selected, roster


def _check_life_state(rows, *, heroes):
    """Check visible inputs to the native position projection, including the prefix."""
    for row in rows:
        if not any(native._visible(row, side) == "visible" for side in native.SIDES):
            continue
        if not heroes:
            kind, team = row["class_name"], row["team"]
            if not (
                (kind in native.LANE_CLASSES and team in native.SIDES)
                or (kind == native.NEUTRAL_CLASS and team == 4)
            ):
                continue
        # The opening projection treats False and 0.0 as zero. Missing
        # evidence still follows the native unknown-state path.
        state = row.get("life_state")
        if state == 0 and type(state) is not int:
            raise ValueError("Ambiguous zero life state in observed transition frame")


def aligned_frames(frames, selected, *, stop_exclusive):
    """Read only the clock-bound prefix. Callers authenticate entire archives separately."""
    if type(stop_exclusive) is not int or not transition.START < stop_exclusive <= transition.STOP:
        raise ValueError("Expected a transition prefix within [600, 900)")
    prefix = list(takewhile(lambda r: r[0] < stop_exclusive, selected))
    for point, frame in zip(prefix, islice(frames, len(prefix)), strict=True):
        if not isinstance(frame, dict):
            raise ValueError("Expected a native frame record")
        sample = [frame.get(k) for k in ("t", "tick", "net_tick")]
        if not all(type(v) is int for v in sample) or list(point) != sample:
            raise ValueError("Different native frame clock")
        yield frame


def _project(frames, selected, roster):
    """Only parse the necessary frame prefix. Full-file hashes remain mandatory."""
    views = {2: [], 3: []}
    sightings = {2: {}, 3: {}}
    last_hits = {}
    for frame in aligned_frames(frames, selected, stop_exclusive=transition.STOP):
        if frame["t"] < transition.HISTORY_START or frame["status"] == "missing_entity_manager":
            continue
        if frame["status"] != "observed":
            raise ValueError("Unknown frame status")
        if any(not isinstance(frame.get(k), list) for k in ("heroes", "units")):
            raise ValueError("Expected explicit observed hero and unit channels")
        _check_life_state(frame["heroes"], heroes=True)
        _check_life_state(frame["units"], heroes=False)
        for hero in frame["heroes"]:
            if type(hero.get("team")) is not int or type(hero.get("player_slot")) is not int:
                raise ValueError("Invalid hero team or player slot")
            hits = hero.get("counters", {}).get("last_hits")
            if hits is not None:
                if type(hits) is not int or hits < last_hits.get(hero["hero"], 0):
                    raise ValueError("Invalid or decreasing cumulative last hits")
                last_hits[hero["hero"]] = hits
        observed = native._frame_views(frame, roster, sightings, {2: [], 3: []})
        for side, row in observed.items():
            views[side].append({k: row[k] for k in ("t", "tick", "heroes", "creeps")})
    return views


def _measure(binding, *, retention=False, front_evidence=False):
    base, manifest, capture = registered_capture(binding)
    selected, roster = _source(capture, manifest)
    del capture  # Do not retain the full clock and event buffers while decoding frames.
    path = verified_reference(manifest["frames"], base)
    return transition.score(
        binding["match_id"],
        _project(_frames(path), selected, roster),
        retention=retention,
        front_evidence=front_evidence,
    )


def development_bindings(workers):
    """Allow only the complete original development cohort, before dispatching any work."""
    if type(workers) is not int or not 1 <= workers <= 4:
        raise ValueError("Expected one to four workers")
    sources = native.load_development_sources()
    if (
        len(sources) != 140
        or len({r["match_id"] for r in sources}) != 140
        or any(r["partition"] != "development" or r["build"] != 6999 for r in sources)
    ):
        raise ValueError("Expected 140 original development bindings")
    return sources


def coverage(workers=1, *, single_candidate=False, retention=False, front_evidence=False):
    """Verify the original coverage in full before returning a candidate breakdown."""
    flags = (single_candidate, retention, front_evidence)
    if any(type(flag) is not bool for flag in flags) or sum(flags) > 1:
        raise ValueError("Choose only one transition diagnostic")
    sources = development_bindings(workers)
    games = {}
    measure = partial(_measure, retention=retention, front_evidence=front_evidence)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for binding, game in zip(sources, pool.map(measure, sources), strict=True):
            if game["match_id"] != binding["match_id"]:
                raise ValueError("Mismatched development projection")
            games[str(game["match_id"])] = game
    identity = {
        "development_only": True,
        "source_sha256": native.CLOSEOUT["sha256"],
        "build": 6999,
        "real_fits": 0,
        "start": transition.START,
        "stop_exclusive": transition.STOP,
    }
    totals = transition.aggregate(games, single_candidate=single_candidate or retention)
    detail = totals.pop("single_candidate", None)
    result = {"schema": "carry-transition-coverage/1", **identity, **totals}
    if not any(flags):
        return result
    baseline = verify(result)
    common = {
        **identity,
        "coverage_sha256": baseline["sha256"],
        "matches": baseline["matches"],
        "team_seconds": baseline["team_seconds"],
    }
    if front_evidence:
        return {
            "schema": "carry-transition-front/1",
            **common,
            **carry_front_coverage.summarize(games.values()),
        }
    if detail["all"]["seconds"] != totals["all"]["proxy_statuses"].get("one_candidate", 0):
        raise ValueError("Single-candidate totals do not reproduce")
    candidates = {"schema": "carry-transition-candidates/1", **common, **detail}
    if not retention:
        return candidates
    checked = verify(candidates)
    return {
        "schema": "carry-transition-retention/1",
        **common,
        "candidates_sha256": checked["sha256"],
        "changes_role_assignment": False,
        **carry_retention.summarize(games, totals, candidates),
    }


def verify(result):
    """Check the full time series, including gaps and per-side denominators."""
    topic = {
        "carry-transition-candidates/1": "candidates",
        "carry-transition-retention/1": "retention",
        "carry-transition-front/1": "front",
    }.get(result.get("schema"), "coverage")
    published = native.ROOT / f"docs/acceptance/carry-transition-{topic}-001.json"
    if json_bytes(result) != read_source_bytes(published):
        raise ValueError("Transition coverage differs from the published report")
    return {
        "sha256": digest(result),
        "matches": result["matches"],
        "team_seconds": result["all"]["seconds"] if topic == "coverage" else result["team_seconds"],
        "real_fits": result["real_fits"],
    }
