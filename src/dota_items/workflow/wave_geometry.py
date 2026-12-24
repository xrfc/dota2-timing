"""Two non-interchangeable, read-only analyses of opening-wave geometry."""

from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from hashlib import sha256
from pathlib import Path

from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.data.wave import forecast as wave_access
from dota_items.data.wave import history as wave_history
from dota_items.data.wave import tracks as wave_axis
from dota_items.data.wave import tracks as wave_membership
from dota_items.data.wave import tracks as wave_tracks
from dota_items.modeling.awareness import wave_metric_audit, wave_retreat_bounds
from dota_items.storage import json_bytes
from dota_items.workflow import lane_forecast_cases as cases
from dota_items.workflow import lane_forecast_inputs as archive

ROOT = Path(__file__).resolve().parents[3]
PILOT = "f1b7917655b27530421acdba6be3d57d4293438f075bdef727a2f2d9ff97dbf3"
ABLATION = "8acf5a29da565609d2e90a48c6aa4114da5a14fb709a5b1413bda48b9739f91e"
SCREEN = dict(considered=5040, eligible=2727, no_actor=1309, no_front=1004)


def _summary(name, expected):
    data = read_source_bytes(ROOT / "docs" / "acceptance" / name)
    if sha256(data).hexdigest() != expected:
        raise ValueError("Public development report changed")
    return parse_source_json(data)


def _pilot_reports():
    pilot = _summary("lane-forecast-pilot-001.json", PILOT)
    ablation = _summary("wave-state-ablation-001.json", ABLATION)
    if (
        pilot["scope"] != "pilot"
        or pilot["development_only"] is not True
        or pilot["matches"] != ablation["matches"]
        or any(ablation["source"][k] != pilot[k] for k in ("frozen_sha256", "results_sha256"))
    ):
        raise ValueError("Different pilot population")
    return pilot, ablation


def metrics():
    """Reconcile paired measures and calibration summaries without any replay or fitting."""
    pilot, ablation = _pilot_reports()
    return {
        **wave_metric_audit.summarize(pilot, ablation),
        "sources": {"pilot": PILOT, "ablation": ABLATION},
        "builds": pilot["builds"],
        "real_fits": 0,
    }


def public():
    pilot, ablation = _pilot_reports()
    report = wave_retreat_bounds.diagnose(ablation)
    phases = {}
    for index in range(3):
        key = "phase_" + str(index)
        group = pilot["tasks"]["meeting"]["strata"][key]
        paired = pilot["pilot_posthoc"]["meeting_lr_state_vs_simple_accuracy"][key]
        if (
            paired["rows"] != group["scored"]
            or group["selected"] != group["scored"] + group["unknown"]
        ):
            raise ValueError("Paired control does not cover the selected phase")
        phases[str(index)] = {
            **{k: group[k] for k in ("selected", "scored", "unknown")},
            "candidates": 360,
            "actual": [group["counts"][str(i)] for i in range(3)],
            "A0_vs_simple": paired,
        }
    totals = report["overall"]
    if any(
        sum(s[k] for s in phases.values()) != totals[k] for k in ("selected", "scored", "unknown")
    ):
        raise ValueError("Pilot phase totals changed")
    return {
        **report,
        "phases": phases,
        "development_only": True,
        "real_fits": 0,
        "sources": {"pilot": PILOT, "ablation": ABLATION},
        "builds": pilot["builds"],
        "screening": pilot["screening"],
    }


def _match(mid, *, members=False, measure_axis=False, measure_access=False):
    # Bind both predictions to the unmodified #90 decision record before
    # loading follow-up evidence or using the other side to identify a cohort.
    views, evidence, registered, _ = archive.wave(mid, followup=False)
    packets, screen = cases.blind_wave(mid, views, registered)
    signature = wave_membership.views_digest(views) if members else None
    del views, registered
    views, followup, pairs, deaths = archive.wave(mid, followup=True)
    if evidence != followup:
        raise ValueError("Replay evidence changed between passes")
    labels = cases.reveal_wave(mid, views, packets, deaths, pairs)
    tracks = list(wave_tracks.trajectories(views, (pair[1] for pair in pairs.values())))
    records = []
    missing = Counter()
    for packet in packets:
        key = packet["id"]
        before, after = pairs[key]
        reason = labels[key]["meeting"]["reason"]
        if reason is not None:
            missing[reason] += 1
        # Do not retain frames, IDs of units or player data in the aggregate.
        records.append(
            (
                {
                    k: before[k]
                    for k in ("match", "team", "t", "lane", "id", "front", "claims", "fingerprint")
                },
                {
                    k: after[k]
                    for k in (
                        "match",
                        "team",
                        "start",
                        "end",
                        "id",
                        "checks",
                        "meeting",
                        "fingerprint",
                    )
                },
                {"features": packet["features"], "guesses": packet["guesses"]},
            )
        )
    if measure_access:
        arrivals = [
            wave_access.measure(packet, pairs[packet["id"]][1], labels[packet["id"]]["access"])
            for packet in packets
        ]
        return screen, records, tracks, missing, arrivals
    if members:
        measurements = [] if measure_axis else None
        comparisons = list(
            wave_membership.compare(views, packets, pairs, signature, axis_rows=measurements)
        )
        return (
            screen,
            records,
            tracks,
            missing,
            comparisons,
            measurements,
        )
    return screen, records, tracks, missing


def _replay(workers, *, member_rows=None, axis_rows=None, access_rows=None):
    if type(workers) is not int or not 1 <= workers <= 4:
        raise ValueError("Use one to four workers")
    matches = archive.historical_matches()
    if len(set(matches)) != 140 or len(matches) != 140:
        raise ValueError("Need the complete 140-match development roster")
    screening, reasons = Counter(), Counter()
    records, paths = [], []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        if axis_rows is not None and member_rows is None:
            raise ValueError("Need verified members before measuring axis")
        calculate = (
            _match
            if member_rows is None
            else partial(_match, members=True, measure_axis=axis_rows is not None)
        )
        if access_rows is not None:
            if member_rows is not None:
                raise ValueError("Use separate access and membership checks")
            calculate = partial(_match, measure_access=True)
        for item in pool.map(calculate, matches):
            screen, rows, tracks, missing = item[:4]
            if access_rows is not None:
                access_rows.extend(item[4])
            if member_rows is not None:
                member_rows.extend(item[4])
            if axis_rows is not None:
                axis_rows.extend(item[5])
            screening.update(screen)
            reasons.update(missing)
            records.extend(rows)
            paths.extend(tracks)
    report = wave_history.summarize(records)
    group = report["overall"]
    if (
        screening != SCREEN
        or len(records) != SCREEN["eligible"]
        or len(paths) != 2 * len(records)
        or (group["scored"], group["scored_matches"], group["unknown"]) != (2268, 140, 459)
        or group["actual"] != [970, 645, 653]
        or group["models"]["legacy"]["correct"] != 971
        or reasons.total() != group["unknown"]
    ):
        raise ValueError("Different #90 coverage, labels, or scoring population")
    result = {
        **report,
        "screening": dict(screening),
        "unknown_reasons": dict(reasons),
        "trajectories": wave_tracks.summarize(paths),
        "matches": len(matches),
        "build": 6999,
        "development_only": True,
        "real_fits": 0,
        "sources": {
            "frozen": archive.WAVE.frozen_sha256,
            "published": archive.WAVE.published_sha256,
        },
    }
    return result, records


def historical(workers=1):
    return _replay(workers)[0]


def _verified_history(report):
    verified = verify("historical", report)
    if verified["sha256"] != "182d4799b2b0290c1f2e0a0dba21140ed433e48e46b64caa01032aa82c7b79a6":
        raise ValueError("Historical baseline is not the original development publication")
    return {
        "historical_sha256": verified["sha256"],
        **{k: report[k] for k in ("sources", "build", "matches", "development_only", "real_fits")},
    }


def _member_report(report, rows):
    identity = _verified_history(report)
    return {
        "schema": "wave-history-members/1",
        **identity,
        "lanes": wave_membership.summarize_membership(rows, report["trajectories"]),
    }


def members(workers=1):
    """Only reconcile members from verified original development trajectories."""
    rows = []
    report, _ = _replay(workers, member_rows=rows)
    return _member_report(report, rows)


def axis(workers=1):
    """Do not interpret lengths until both earlier reports have been reproduced."""
    rows, measurements = [], []
    report, _ = _replay(workers, member_rows=rows, axis_rows=measurements)
    registered = _member_report(report, rows)
    checksum = verify("members", registered)["sha256"]
    if checksum != "5e45497f3e277d9211ba22657b3721fb168109ddd675f4f156da836093f2249d":
        raise ValueError("Unexpected published membership audit")
    return {
        **registered,
        "schema": "wave-history-axis/1",
        "membership_sha256": checksum,
        "nominal_10s": wave_axis.NOMINAL,
        "lanes": wave_axis.summarize_axis(
            measurements, report["trajectories"], registered["lanes"]
        ),
    }


def access(workers=1):
    """Keep arrival labels separate from the geometry of missed positive examples."""
    return _measure_access(workers, [])


def _measure_access(workers, rows):
    report, _ = _replay(workers, access_rows=rows)
    identity = _verified_history(report)
    result = wave_access.summarize(rows)
    observed = result["observed"]
    pair = result["paired_to_always_reached"]["static"]
    if (
        result["eligible"] != {"cases": 2727, "matches": 140}
        or result["scored"] != {"cases": 2128, "matches": 140}
        or [observed[k]["cases"] for k in wave_access.OUTCOMES] != [1977, 151, 140, 459]
        or pair["lost_reached"] - pair["corrected_outside"] != 345
        or pair["lost_reached"] != result["missed"]["all"]["cases"]
    ):
        raise ValueError("Different historical access counts")
    return {"schema": "wave-history-access/1", **identity, **result}


def stops(workers=1):
    """Do not publish stop diagnostics on a changed baseline."""
    report, records = _replay(workers)
    return {
        "schema": "wave-history-stops/1",
        **_verified_history(report),
        **wave_history.summarize_stops(records),
    }


def _stop_identity(report, records):
    identity = _verified_history(report)
    reference = verify(
        "stops",
        {"schema": "wave-history-stops/1", **identity, **wave_history.summarize_stops(records)},
    )
    if reference["sha256"] != "424751d1db2ce97f7c7f04b21cae5380c89330346e3272e5de15007fe6933c24":
        raise ValueError("Original stop summary required")
    return {**identity, "stops_sha256": reference["sha256"]}


def clocks(workers=1):
    """Audit the timing terms without scoring an expired stop as a predicted contact."""
    report, records = _replay(workers)
    return {
        "schema": "wave-history-clocks/1",
        **_stop_identity(report, records),
        **wave_history.summarize_clocks(records),
    }


def thresholds(workers=1):
    """Bind the diagnostic to the original history and stopping-point reports."""
    report, records = _replay(workers)
    return {
        "schema": "wave-history-thresholds/1",
        **_stop_identity(report, records),
        **wave_history.summarize_thresholds(records),
    }


def directions(workers=1):
    """Count paired changes and the original hold proportion on the common score mask."""
    report, records = _replay(workers)
    return {
        "schema": "wave-history-directions/1",
        **_stop_identity(report, records),
        **wave_history.summarize_directions(records),
    }


def windows(workers=1):
    """Explain what the original incomplete positive windows can and cannot change."""
    rows = []
    current = _measure_access(workers, rows)
    digest = verify("access", current)["sha256"]
    if digest != "cd6b1091740b03af77c97c2260fe43a133c6c2be2f0699d43b5edf598189b87c":
        raise ValueError("Original access table required")
    return {
        "schema": "wave-history-access-windows/1",
        "real_fits": 0,
        "matches": current["matches"],
        "development_only": True,
        "access_sha256": digest,
        "build": current["build"],
        **wave_access.summarize_windows(rows, current),
    }


def verify(cohort, result):
    """Compare the entire deterministic output, with no cross-cohort fallback."""
    reports = {
        "public": "wave-pilot-bounds-003.json",
        "metrics": "wave-metrics-003.json",
        "historical": "wave-history-003.json",
        "stops": "wave-stops-003.json",
        "thresholds": "wave-thresholds-003.json",
        "clocks": "wave-clocks-003.json",
        "members": "wave-members-003.json",
        "axis": "wave-axis-003.json",
        "access": "wave-access-003.json",
        "windows": "wave-access-windows-003.json",
        "directions": "wave-directions-003.json",
    }
    if cohort not in reports:
        raise ValueError("Unknown wave cohort")
    expected = read_source_bytes(ROOT / "docs" / "acceptance" / reports[cohort])
    if json_bytes(result) != expected:
        raise ValueError(f"{cohort} wave analysis differs from the published report")
    return {
        "cohort": cohort,
        "matches": result["matches"],
        "sha256": sha256(expected).hexdigest(),
        "real_fits": result["real_fits"],
    }
