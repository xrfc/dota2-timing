"""Bind frozen survival shots to the native 00:00 inclusive to 10:00 exclusive game window."""

import argparse
import hashlib
import json
import math
import tempfile
from fractions import Fraction
from pathlib import Path

from dota_items.data.launch_creep_survival import MODEL, PROTOCOL, protocol, verify_freeze
from dota_items.sources.gem_replay import prepared_demo
from dota_items.sources.review_study_clock import ClockCollector, _index, parser_identity
from dota_items.storage import digest, file_hash
from dota_items.workflow.projectile_producer import producer
from dota_items.workflow.replay_collection import write_new

DURATION = 600
STAGE = Path(__file__).resolve().parents[1] / "docs/acceptance/new-replay-calibration-stage.json"
STAGE_SHA = "1f4f98a7ce46671bfe9ae9b695a81f1328fcfbfdf4a616733e8f62b7dbfd08c7"


def checked_bytes(path, expected):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError(f"File differs from registered SHA-256: {path}")
    return raw


def compare_original(source, survival, shots, start_s, interval, bounds):
    observations = json.loads(checked_bytes(source, survival["observations_sha256"]))
    if (
        observations["archive_sha256"] != survival["archive_sha256"]
        or observations["match_id"] != survival["match_id"]
    ):
        raise ValueError("V1 development observations use another source")
    return compare_development(observations, shots, start_s, interval, bounds)


def clock_engine(survival):
    actual = producer(__file__)
    original = survival["producer"]

    def relevant(engine):
        parser = dict(engine["parser"])
        for key in ("compat_path", "module_path", "parser_path"):
            parser.pop(key, None)
        return {
            **{k: engine[k] for k in ("python", "dependencies", "verified_resources")},
            "parser": parser,
            "sources": {
                k: engine["sources_sha256"][k]
                for k in (
                    "sources.review_study_clock",
                    "sources.gem_replay",
                    "sources.gem_capture",
                )
            },
        }

    verified = relevant(actual)
    if verified != relevant(original):
        raise ValueError("Native clock implementation or decoder differs from survival producer")
    return digest(verified)


def lane_bounds(start_s, interval_s):
    if (
        not math.isfinite(start_s)
        or start_s < 0
        or not math.isclose(interval_s, 1 / 30, rel_tol=0, abs_tol=1e-6)
    ):
        raise ValueError("Invalid native game-start time or inconsistent 30 Hz tick interval")
    start, tick = Fraction(start_s), Fraction(interval_s)
    return math.ceil(start / tick), math.ceil((start + DURATION) / tick)


def bind_shots(survival, mapping, bounds):
    bound, seen = [], set()
    for shot in survival["shots"]:
        key, tick = shot["shot_id"], shot["launch_tick"]
        if type(key) is not int or key in seen or tick not in mapping:
            raise ValueError("Missing launch packet or duplicate shot ID")
        raw = mapping[tick][2]
        if shot.get("anchor_clock_tick") is not None and raw != shot["anchor_clock_tick"]:
            raise ValueError("Survival clock differs from reconstructed pause-adjusted packet")
        seen.add(key)
        bound.append({"shot_id": key, "launch_tick": tick, "anchor_clock_tick": raw})
    return bound, sum(bounds[0] <= r["anchor_clock_tick"] < bounds[1] for r in bound)


def compare_development(observations, shots, start_s, interval_s, bounds):
    earlier = {s["shot_id"]: s for s in observations["shots"]}
    if len(earlier) != len(shots) or len(observations["shots"]) != len(shots):
        raise ValueError("Reference development shot inventory differs")
    largest = 0
    for row in shots:
        shot = earlier[row["shot_id"]]
        raw, reference = row["anchor_clock_tick"], shot["launch_game_s"]
        if shot["launch_tick"] != row["launch_tick"] or not math.isfinite(reference):
            raise ValueError("Reference development event or clock differs")
        error = abs(raw * interval_s - start_s - reference)
        if error > 1e-6 or (0 <= reference < DURATION) != (bounds[0] <= raw < bounds[1]):
            raise ValueError("Reference development time or window classification differs")
        largest = max(error, largest)
    return {"compared_shots": len(shots), "max_absolute_error_s": largest}


def measure(archive, scratch):
    from gem.parser import ReplayParser

    intervals = set()

    class Parser(ReplayParser):
        def _on_server_info(self, msg):
            if not msg.HasField("tick_interval"):
                raise ValueError("ServerInfo omits tick interval")
            intervals.add(msg.tick_interval)
            return super()._on_server_info(msg)

    class ClockOnly(ClockCollector):
        def combat(self, entry):
            pass  # Only game-rule time fields and tick callbacks are needed here.

    with prepared_demo(archive, scratch) as demo:
        parser = Parser(str(demo))
        clock = ClockOnly(parser)
        parser.parse()
        identity = parser_identity(parser)
    if len(intervals) != 1:
        raise ValueError("Server tick interval is missing or changed")
    mapping, _, summary = _index(clock.starts, clock.ends, identity)
    return identity, intervals.pop(), mapping, summary


def bind(root, mid, compare):
    spec = protocol()
    if mid in spec["development_ids"]:
        split = "development"
    elif mid in spec["validation_ids"]:
        split = "validation"
    else:
        raise ValueError("Match is outside the registered nine survival replays")
    if compare and split != "development":
        raise ValueError("V1 launch-time comparison is restricted to development")
    verify_freeze(root)
    model_sha = file_hash(root / MODEL)
    report_file = root / MODEL.parent / f"{split}.json"
    receipts = json.loads(checked_bytes(STAGE, STAGE_SHA))["local_receipts"]
    report_sha = receipts[report_file.relative_to(root).as_posix()]
    report = json.loads(checked_bytes(report_file, report_sha))
    if report["protocol_sha256"] != PROTOCOL or (
        split == "validation" and report["frozen_model_sha256"] != model_sha
    ):
        raise ValueError("Published report differs from the registered survival comparison")
    records = [r for r in report["matches"] if r["match_id"] == mid]
    if len(records) != 1:
        raise ValueError("Match has no unique registered survival record")
    raw = (root / "survival-15" / f"{mid}.json").read_bytes()
    survival_sha = hashlib.sha256(raw).hexdigest()
    survival = json.loads(raw)
    archive = root / "demos" / f"{mid}.dem.bz2"
    archive_sha = file_hash(archive)
    if (
        records[0]["observations_sha256"] != survival_sha
        or survival["match_id"] != mid
        or not archive_sha == records[0]["archive_sha256"] == survival["archive_sha256"]
    ):
        raise ValueError("Survival or replay differs from evaluated match")
    engine_sha = clock_engine(survival)
    out = root / "survival-lane-clock"
    out.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        identity, interval, mapping, summary = measure(archive, Path(tmp))
    if identity["match_id"] != mid or identity["game_build"] != survival["build"]:
        raise ValueError("Embedded match or build differs")
    start_s = summary["game_start_time_s"]
    bounds = lane_bounds(start_s, interval)
    shots, eligible = bind_shots(survival, mapping, bounds)
    result = {
        "schema": "survival-lane-clock/1",
        "match_id": mid,
        "build": survival["build"],
        "archive_sha256": archive_sha,
        "survival_sha256": survival_sha,
        "frozen_model_sha256": model_sha,
        "protocol_sha256": PROTOCOL,
        "binder_sha256": file_hash(Path(__file__)),
        "clock_engine_sha256": engine_sha,
        "report_sha256": report_sha,
        "game_start_time_s": start_s,
        "tick_interval_s": interval,
        "duration_s": DURATION,
        "start_clock_tick": bounds[0],
        "end_clock_tick_exclusive": bounds[1],
        "game_start_demo_tick": identity["game_start_tick"],
        "post_game_demo_tick": identity["post_game_tick"],
        "native_total_paused_ticks": summary["native_total_paused_ticks"],
        "launches_in_window": eligible,
        "shots": shots,
    }
    if compare:
        source = root / "observations" / f"{mid}.json"
        comparison = compare_original(source, survival, shots, start_s, interval, bounds)
        write_new(
            out / f"{mid}-development-check.json",
            {
                "schema": "survival-lane-clock-development-check/1",
                "match_id": mid,
                "archive_sha256": archive_sha,
                "survival_sha256": survival_sha,
                "reference_sha256": survival["observations_sha256"],
                **comparison,
            },
        )
    write_new(out / f"{mid}.json", result)
    return len(shots), eligible


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--match", type=int, required=True)
    parser.add_argument("--compare-development", action="store_true")
    args = parser.parse_args()
    n, early = bind(args.root, args.match, args.compare_development)
    print(f"{args.match}: {early}/{n} launches in [0, 600) game seconds")


if __name__ == "__main__":
    main()
