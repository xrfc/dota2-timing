"""Necessary consistency of published counts. No individual records or future identities."""

from collections import Counter
from copy import deepcopy
from hashlib import sha256
from itertools import product
from pathlib import Path

import pytest

from dota_items.data.source_io import parse_source_json, read_source_bytes

BANDS = (("1-5", 5), ("6-10", 5), ("11-20", 10))
OUTCOMES = (
    "same_immediate",
    "same_later",
    "other_immediate",
    "other_later",
    "unknown_end",
    "unknown_gap",
)
SIDES = ("all", "radiant", "dire")


ACCEPTANCE = Path(__file__).resolve().parents[1] / "docs/acceptance"
MINUTES = tuple(map(str, range(10, 15)))


def load():
    raw = {
        k: read_source_bytes(ACCEPTANCE / f"carry-transition-{k}-001.json")
        for k in ("coverage", "candidates", "retention", "front")
    }
    source = read_source_bytes(ACCEPTANCE / "review-study-development-20261203.json")
    source_hash = sha256(source).hexdigest()
    assert source_hash == "002fb5ff31b062be2a2f33a9411948b0f0537e41a656534ac1841b2ea8b50e03"
    reports = {k: parse_source_json(v) for k, v in raw.items()}
    for k, d in reports.items():
        assert d["schema"] == f"carry-transition-{k}/1"
        assert (d["start"], d["stop_exclusive"], d["build"], d["matches"]) == (600, 900, 6999, 140)
        assert d["source_sha256"] == source_hash
        assert d["development_only"] is True and d["real_fits"] == 0
        if k != "coverage":
            assert d["coverage_sha256"] == sha256(raw["coverage"]).hexdigest()
            assert d["team_seconds"] == 84000
    assert reports["retention"]["candidates_sha256"] == sha256(raw["candidates"]).hexdigest()
    assert reports["retention"]["changes_role_assignment"] is False
    return reports


def cells(table, path=()):
    if type(table) is int:
        assert table >= 0
        yield path, table
    else:
        for k, values in table.items():
            if k != "by_minute":
                yield from cells(values, path + (k,))


def additive(total, parts):
    expected = dict(cells(total))
    counts = Counter()
    for part in parts:
        groups = dict(cells(part))
        assert groups.keys() == expected.keys()
        counts.update(groups)
    assert dict(counts) == expected


def player_coverage():
    raw = read_source_bytes(ACCEPTANCE / "carry-transition-players-001.json")
    assert (
        sha256(raw).hexdigest()
        == "80fb9ce7cd573648e8314fa09bdf70e516663f9b8061773c6e182d3b48298d0a"
    )
    d = parse_source_json(raw)
    assert d.pop("schema") == "carry-transition-players/1"
    assert d.pop("observation_schema") == "transition-player/1"
    assert d.pop("source_sha256") == load()["coverage"]["source_sha256"]
    assert (
        d.pop("protocol_sha256")
        == "b62236da29bab3ff19d6c35bd1d595ddd03bbd097de05eb73dceddbe1608015c"
    )
    assert d.pop("development_only") is True and d.pop("role_inference") is False
    assert d.pop("real_fits") == 0 and d.pop("matches") == 140
    assert (d.pop("patch"), d.pop("build"), d.pop("start"), d.pop("stop_exclusive")) == (
        "7.42a",
        6999,
        600,
        900,
    )
    assert d.keys() == {"all", "by_side"} and d["by_side"].keys() == {"radiant", "dire"}
    return d


def test_anonymous_player_coverage_denominators_runs_and_sources():
    d = player_coverage()
    total = d["all"]
    assert total["statuses"] == dict(located=378793, dying=3629, dead=37578)
    assert total["longest_located_run_samples"]["300"] == 428
    assert total["adjacent_pairs"] == dict(continuous=376094, gap=42506)
    # Duration histograms can have different supports on the two sides.
    side_sum = sum((Counter(dict(cells(s))) for s in d["by_side"].values()), Counter())
    assert dict(side_sum) == dict(cells(total))
    for part in (total, *d["by_side"].values()):
        slots = 1400 if part is total else 700
        assert part["match_slots"] == slots
        assert part["player_seconds"] == 300 * slots == sum(part["statuses"].values())
        assert (
            part["adjacent_player_seconds"] == 299 * slots == sum(part["adjacent_pairs"].values())
        )
        assert part["entity_pairs"] == {"same": 299 * slots}
        assert tuple(part["statuses_by_minute"]) == MINUTES
        minutes = part["statuses_by_minute"].values()
        assert all(sum(m.values()) == 60 * slots for m in minutes)
        assert sum(map(Counter, minutes), Counter()) == part["statuses"]
        runs = part["located_run_samples"]
        gaps = part["gap_run_samples"]
        assert all(1 <= int(k) <= 300 for k in runs.keys() | gaps.keys())
        located = part["statuses"]["located"]
        assert sum(int(k) * v for k, v in runs.items()) == located
        assert sum(int(k) * v for k, v in gaps.items()) == 300 * slots - located
        assert located - sum(runs.values()) == part["adjacent_pairs"]["continuous"]
        longest = part["longest_located_run_samples"]
        assert sum(longest.values()) == slots and all(v <= runs[k] for k, v in longest.items())


@pytest.mark.parametrize(
    "h,radiant,dire,located,possible",
    [
        (6, 181194, 181574, 362768, 411600),
        (8, 178575, 178919, 357494, 408800),
        (20, 163305, 163582, 326887, 392000),
        (30, 151370, 151666, 303036, 378000),
    ],
)
def test_overlapping_windows_from_public_anonymous_runs(h, radiant, dire, located, possible):
    """One h-second span needs h+1 samples. No role, intent or label requirements."""
    report = player_coverage()
    assert radiant + dire == located
    for part, expected in (
        (report["all"], located),
        (report["by_side"]["radiant"], radiant),
        (report["by_side"]["dire"], dire),
    ):
        runs = part["located_run_samples"]
        starts = sum(max(int(length) - h, 0) * n for length, n in runs.items())
        # Count separately by possible end index inside a single uninterrupted run.
        by_end = sum(n for length, n in runs.items() for i in range(int(length)) if i >= h)
        assert by_end == starts == expected
        denominator = part["match_slots"] * (300 - h)
        assert denominator == (possible if part is report["all"] else possible // 2)
        assert 0 < starts < denominator


def check_retention(base, candidates, retention):
    for side in SIDES:
        observed = base[side]
        one = candidates[side]
        eligible = sum(n for _, n in cells(one["joint"]["inside"]))
        d = retention[side]
        assert d["proxy"] == observed["proxy"]
        assert d["team_seconds"] == observed["seconds"]
        assert d["single_candidate"] == one["seconds"]
        for cap in ("5", "10", "20"):
            a = d["limits"][cap]
            assert a["covered_with_proxy"] == observed["proxy"] + a["seconds"]["total"]
            assert a["covered_with_proxy"] + a["remaining_unknown"] == observed["seconds"]
            assert a["seconds"]["total"] <= eligible
            assert a["segments"]["total"] <= observed["proxy_in_lane"]
            assert a["segments"]["outcomes"]["unknown_gap"] == 0
        previous = {key: 140 for key in ("matches", "matches_with_conflict")}
        for label, _ in BANDS:
            part = d["age_bands"][label]
            assert part["matches_with_conflict"] <= part["matches"]
            for k, upper in (("matches", "total"), ("matches_with_conflict", "other")):
                assert part[k] <= min(previous[k], part["segments"][upper])
                previous[k] = part[k]
                if side == "all":
                    counts = [retention[s]["age_bands"][label][k] for s in ("radiant", "dire")]
                    assert max(counts) <= part[k] <= min(sum(counts), 140)


def check_length_bounds(result):
    """Every run continuing into the next age band filled the current band."""
    for side, outcome in product(SIDES, OUTCOMES):
        continuing = 0
        for label, width in reversed(BANDS):
            band = result[side]["age_bands"][label]
            runs = band["segments"]["outcomes"][outcome]
            seconds = band["seconds"]["outcomes"][outcome]
            assert 0 <= continuing <= runs
            minimum = runs + (width - 1) * continuing
            assert minimum <= seconds <= width * runs, (side, outcome, label, seconds, minimum)
            continuing = runs


def check_totals(result):
    for side in SIDES:
        table = result[side]
        previous = dict.fromkeys(OUTCOMES, 0)
        first = table["limits"]["5"]
        for (label, width), cap in zip(BANDS, ("5", "10", "20"), strict=True):
            band, limit = table["age_bands"][label], table["limits"][cap]
            assert first["segments"] == limit["segments"]
            for key in ("matches", "matches_with_conflict"):
                assert first[key] == limit[key]
            for outcome in OUTCOMES:
                increment = band["seconds"]["outcomes"][outcome]
                runs = band["segments"]["outcomes"][outcome]
                assert runs <= increment <= width * runs
                previous[outcome] += increment
            assert previous == limit["seconds"]["outcomes"]
            for stage, key in (("age_bands", label), ("limits", cap)):
                block = table[stage][key]
                for unit in ("seconds", "segments"):
                    total = block[unit]
                    parts = total["outcomes"]
                    for group in ("same", "other", "unknown"):
                        assert total[group] == sum(
                            n for name, n in parts.items() if name.startswith(group + "_")
                        )
                    assert total["total"] == sum(parts.values())
                    known = total["same"] + total["other"]
                    ratio = total["other"] / known if known else None
                    assert total["conflict_fraction_if_checked"] == ratio
                    if side == "all":
                        for name, n in parts.items():
                            assert n == sum(
                                result[s][stage][key][unit]["outcomes"][name]
                                for s in ("radiant", "dire")
                            )


def test_balanced_swap_still_implies_impossible_segment_lengths():
    result = load()["retention"]
    # Keep the denominators, ratios and all marginal totals.
    changed = deepcopy(result)
    for side, delta in (("dire", -1), ("radiant", 1)):
        for stage, key, sign in (
            ("age_bands", "6-10", 1),
            ("age_bands", "11-20", -1),
            ("limits", "10", 1),
        ):
            outcomes = changed[side][stage][key]["seconds"]["outcomes"]
            outcomes["other_later"] += sign * delta
            outcomes["other_immediate"] -= sign * delta
    assert changed["all"] == result["all"]
    check_totals(changed)
    with pytest.raises(AssertionError, match="dire.*other_later.*6-10.*25.*26"):
        check_length_bounds(changed)


def test_registered_outcome_counts_are_possible_in_every_band():
    tables = load()
    result = tables["retention"]
    check_totals(result)
    check_retention(tables["coverage"], tables["candidates"], result)
    check_length_bounds(result)


def test_all_candidate_and_front_cells_reconcile_across_sides_and_minutes():
    tables = load()
    for name in ("candidates", "front"):
        groups = tables[name]
        for side in SIDES:
            overall = groups[side]["joint"] if name == "candidates" else groups[side]
            assert set(groups[side]["by_minute"]) == set(MINUTES)
            additive(overall, groups[side]["by_minute"].values())
        for minute in MINUTES:
            additive(
                groups["all"]["by_minute"][minute],
                (groups[side]["by_minute"][minute] for side in ("radiant", "dire")),
            )
    candidates = tables["candidates"]
    front = tables["front"]
    rows = tables["coverage"]["by_second"]
    assert [row["t"] for row in rows] == list(range(600, 900))
    for side in SIDES:
        one = candidates[side]
        assert sum(n for _, n in cells(one["joint"])) == one["seconds"]
        assert one["seconds"] == tables["coverage"][side]["proxy_statuses"]["one_candidate"]
    for side, minute in product(SIDES, MINUTES):
        joint = candidates[side]["by_minute"][minute]
        no_proxy = front[side]["by_minute"][minute]["no_proxy"]
        visible = sum(n for k, n in cells(joint) if k[-1] == "both_visible")
        count = sum(n for _, n in cells(joint))
        assert visible <= no_proxy["both"]
        assert count - visible <= sum(no_proxy.values()) - no_proxy["both"]
        if side == "all":
            assert count == sum(
                row["proxy_statuses"].get("one_candidate", 0)
                for row in rows
                if row["t"] // 60 == int(minute)
            )
    assert (
        candidates["matches_with_either_side"] + candidates["matches_with_both_sides"]
        == candidates["all"]["with_one_candidate"]
        == sum(candidates[k]["with_one_candidate"] for k in ("radiant", "dire"))
    )
