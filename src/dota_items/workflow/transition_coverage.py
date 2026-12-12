"""Audit presence in [600, 900) without importing the later carry assignment or outcomes."""

from concurrent.futures import ProcessPoolExecutor
from itertools import islice, takewhile

from dota_items.data import carry_transition as transition
from dota_items.data.review_study_artifacts import verified_reference
from dota_items.data.review_study_projection import CAPTURE_SCHEMA, COORDINATES
from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.sources.review_study_clock import pass_receipt, validate_clock
from dota_items.storage import digest, json_bytes
from dota_items.workflow import whole_wave_inputs as native
from dota_items.workflow.review_study_processing import _frames


def _source(base, manifest):
    raw = read_source_bytes(verified_reference(manifest["capture"], base), max_bytes=256 * 1024**2)
    capture = parse_source_json(raw)
    parser, clock = capture["parser_evidence"], capture["clock"]
    if not (
        capture["schema"] == CAPTURE_SCHEMA
        and capture["match_id"] == parser["match_id"] == manifest["match_id"]
        and capture["game_build"] == parser["game_build"] == 6999
        and capture["coordinates"] == COORDINATES
        and capture["sampling"] == "first_tick_start_before_entity_updates"
        and capture["event_time_basis"] == "reception_tick"
        and clock["parser"] == parser
        and clock["compat_manifest_sha256"]
        == capture["compat_manifest_sha256"]
        == manifest["compat_manifest_sha256"]
        and capture["second_pass"] == pass_receipt(clock)
    ):
        raise ValueError("Different capture identity or native clock")
    _, selected = validate_clock(clock)
    roster = {row["hero"]: (row["team"], row["player_slot"]) for row in capture["roster"]}
    players = manifest["identity_check"]["players"]
    if not (
        len(roster) == len(capture["roster"]) == len(players) == 10
        and {p["player_slot"] for p in players} == native.SLOTS
        and all(
            roster.get(p["npc_name"]) == (2 if p["player_slot"] < 5 else 3, p["player_slot"])
            for p in players
        )
    ):
        raise ValueError("Unregistered native roster")
    # The capture clock may include post-game callbacks. Do not count them as play.
    return list(takewhile(lambda sample: sample[1] < parser["post_game_tick"], selected)), roster


def _project(frames, selected, roster):
    """Only parse the necessary frame prefix. Full-file hashes remain mandatory."""
    prefix = list(takewhile(lambda r: r[0] < transition.STOP, selected))
    views = {2: [], 3: []}
    sightings = {2: {}, 3: {}}
    for point, frame in zip(prefix, islice(frames, len(prefix)), strict=True):
        if list(point) != [frame[k] for k in ("t", "tick", "net_tick")]:
            raise ValueError("Different native frame clock")
        if frame["t"] < transition.HISTORY_START or frame["status"] == "missing_entity_manager":
            continue
        if frame["status"] != "observed":
            raise ValueError("Unknown frame status")
        observed = native._frame_views(frame, roster, sightings, {2: [], 3: []})
        for side, row in observed.items():
            views[side].append({k: row[k] for k in ("t", "tick", "heroes", "creeps")})
    return views


def _measure(binding):
    base, manifest = native._registered(binding)
    selected, roster = _source(base, manifest)
    path = verified_reference(manifest["frames"], base)
    return transition.score(binding["match_id"], _project(_frames(path), selected, roster))


def coverage(workers=1):
    if type(workers) is not int or not 1 <= workers <= 4:
        raise ValueError("Expected one to four workers")
    sources = native.load_development_sources()
    if (
        len(sources) != 140
        or len({r["match_id"] for r in sources}) != 140
        or any(r["partition"] != "development" or r["build"] != 6999 for r in sources)
    ):
        raise ValueError("Expected 140 original development bindings")
    games = {}
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for binding, game in zip(sources, pool.map(_measure, sources), strict=True):
            if game["match_id"] != binding["match_id"]:
                raise ValueError("Mismatched development projection")
            games[str(game["match_id"])] = game
    return {
        "schema": "carry-transition-coverage/1",
        "development_only": True,
        "source_sha256": native.CLOSEOUT["sha256"],
        "build": 6999,
        "real_fits": 0,
        "start": transition.START,
        "stop_exclusive": transition.STOP,
        **transition.aggregate(games),
    }


def verify(result):
    """Check the full time series, including gaps and per-side denominators."""
    published = native.ROOT / "docs/acceptance/carry-transition-coverage-001.json"
    if json_bytes(result) != read_source_bytes(published):
        raise ValueError("Transition coverage differs from the published report")
    return {
        "sha256": digest(result),
        "matches": result["matches"],
        "team_seconds": result["all"]["seconds"],
        "real_fits": result["real_fits"],
    }
