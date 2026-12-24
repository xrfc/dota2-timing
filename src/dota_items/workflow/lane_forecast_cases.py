"""Separate decision records and retrospective labels for the #89 and #90 tasks."""

from collections import Counter
from copy import deepcopy

from dota_items.data import lane_forecast
from dota_items.data import whole_wave_review as wave
from dota_items.data.wave import forecast as wave_forecast
from dota_items.data.wave import forecast as wave_observation

_CODES = {
    "meeting": {wave.MOVE[key]: code for key, code in wave_forecast.DIRECTIONS.items()},
    "access": {wave.ACCESS_NO: 0, wave.ACCESS_YES: 1},
}


def blind_knife(before):
    """Freeze a single carry decision without opening a follow-up file."""
    prediction = lane_forecast.predict(before)
    return {
        "id": before["id"],
        "match": int(before["assessment"]["match"]),
        "team": before["case"]["team"],
        "t": before["case"]["t"],
        **prediction,
    }


def reveal_knife(before, after):
    return lane_forecast.labels(before, after)


def blind_wave(mid, views, cases=None):
    """Screen both perspectives independently and predict from each visible 30 s prefix.

    A supplied historical inventory is mandatory in full, including when empty.
    Only its decision record (slot zero) is used in this pass.
    """
    if type(mid) is not int or mid <= 0 or set(views) != set(wave.LANES):
        raise ValueError("Expected one wave match and both team views")
    packets, screening = [], Counter()
    for team in wave.LANES:
        frames = views[team]
        stats = {}
        decisions = wave.freeze_match(mid, team, frames, screening=stats)
        screening.update(stats)
        timeline = {frame["t"]: frame for frame in frames}
        for before in decisions:
            key, t = before["id"], before["t"]
            if cases is not None and (
                key not in cases or wave._sha(cases[key][0]) != wave._sha(before)
            ):
                raise ValueError("Wave decision differs from the historical freeze")
            prefix = [timeline[s] for s in range(t - 29, t + 1) if s in timeline]
            packets.append(
                {
                    "id": key,
                    "match": mid,
                    "team": team,
                    "t": t,
                    "before": deepcopy(before),
                    **wave_forecast.predict(before, prefix),
                }
            )
    if cases is not None and set(cases) != {p["id"] for p in packets}:
        raise ValueError("Different historical wave case inventory")
    return packets, dict(screening)


def _labels(packet, after, index, deaths):
    before = packet["before"]
    result = wave_observation.diagnose(before, after, index, deaths)
    for check in after["checks"]:
        task = check["key"]
        for field in ("expected", "observed"):
            value = check[field]
            result[task][field] = None if value is None else _CODES[task][value]

    # Retrospective control only. Keep the hero at the decision second, changing
    # just the predicted meeting point and time to the observed ones.
    meeting = after["meeting"]
    oracle = None
    if meeting is not None:
        seconds = meeting["t"] - packet["t"]
        oracle = {
            key: wave_forecast.access_rule(packet["geometry"], meeting, seconds, dynamic=dynamic)
            for key, dynamic in (("static", False), ("reach", True))
        }
    result["access"]["oracle"] = oracle
    return result


def reveal_wave(mid, views, packets, deaths, cases=None):
    """Bind the exact blind inventory before using opposing cohort or future evidence."""
    reconstructed, _ = blind_wave(mid, views, cases)
    frozen = {packet["id"]: packet for packet in packets}
    if (
        len(frozen) != len(packets)
        or len(frozen) != len(reconstructed)
        or any(wave._sha(frozen.get(row["id"])) != wave._sha(row) for row in reconstructed)
    ):
        raise ValueError("Wave packets differ from the complete blind predictions")

    indexes = {
        team: wave.prepare_followup(team, views[team], views[5 - team]) for team in wave.LANES
    }
    labels = {}
    for key, packet in frozen.items():
        before = packet["before"]
        index = indexes[packet["team"]]
        after = wave.grade_wave(before, (), index=index)
        if cases is not None:
            publication = {**after, "before_sha256": before["fingerprint"]}
            if wave._sha(cases[key][1]) != wave._sha(publication):
                raise ValueError("Wave outcome differs from the historical follow-up")
        labels[key] = _labels(packet, after, index, deaths)
    return labels
