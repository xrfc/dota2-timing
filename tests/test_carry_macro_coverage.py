"""Arithmetic identities, lost joins and I/O boundaries for the real public summaries."""

import json
import runpy
import sys
from collections import Counter
from itertools import product

import pytest

from dota_items.data import carry_macro_coverage as coverage
from dota_items.storage import json_bytes
from dota_items.workflow import carry_macro as workflow

ROOT = workflow.ROOT
CLI = ROOT / "scripts/review_carry_macro.py"
PUBLIC = ROOT / "docs/acceptance"
RESULT = ROOT / workflow.RELEASE / "coverage.json"


def test_the_public_path_reads_the_plan_and_only_its_six_inputs(monkeypatch):
    reads = []
    real_read = workflow.read_source_bytes

    def audited(path):
        reads.append(path)
        return real_read(path)

    monkeypatch.setattr(workflow, "read_source_bytes", audited)
    monkeypatch.setattr(workflow, "local", lambda: pytest.fail("must not touch local data"))
    data = workflow.public()
    plan = PUBLIC / "carry-macro-plan-001.json"
    names = json.loads(plan.read_bytes())["inputs"]
    assert len(reads) == 7 and set(reads) == {plan, *(PUBLIC / name for name in names)}
    assert json_bytes(data) == RESULT.read_bytes()
    window = data["all_slots_600_to_899"]
    assert window["camp"]["first_contact"] == 10536
    assert window["camp"]["contact_damage_receipt"] == 3242
    assert {k: v["located"] for k, v in window["windows"].items()} == {
        "6": 362768,
        "20": 326887,
        "30": 303036,
    }
    for row in window["windows"].values():
        assert row["tail"] + row["gap"] + row["located"] == row["starts"] == 420000
        assert 0 <= row["without_jump"]["min"] <= row["without_jump"]["max"] <= row["located"]


def test_position_one_aggregate_has_independent_denominators():
    data = workflow.public()
    position = data["position_one_from_900"]
    groups = position["groups"]
    assert position["match_seconds"] == 2067
    assert groups["known_route"]["both_complete"] == dict(cases=925, matches=137)
    assert groups["unknown_route"]["both_complete"] == dict(cases=1116, matches=138)
    assert groups["ambiguous_geometry"]["both_complete"]["cases"] == 870
    assert groups["all"]["only_20"] == 11 and groups["all"]["only_30"] == 5
    assert groups["all"]["neither"] == 17
    assert position["matches_by_observed_route"]["both_complete"] == dict(
        both=96, lane_only=39, jungle_only=2, neither=3
    )
    assert data["camp_distance"]["matches_with_both_routes_in_each_band"] == dict(min=23, max=54)
    assert data["visibility"]["no_position_and_both_outcomes"] == dict(min=741, max=774)
    assert data["visibility"]["all_hidden_and_known_route"] == dict(min=0, max=484)


def test_direction_is_not_a_receipt_and_missing_endpoints_are_not_zeros():
    result = workflow.public()["neutral_income_30"]
    assert result["all"]["move_to_jungle"] == dict(
        observed=180,
        positive=129,
        zero=51,
        missing=0,
    )
    assert result["all"]["stay_lane"] == dict(observed=747, positive=316, zero=431, missing=10)
    assert result["matches_with_positive_income"]["both"] == 67
    assert result["folds"] == result["folds_with_paid_stays_and_unpaid_moves"] == 5
    assert result["near"]["move_to_jungle"]["positive"] == 68
    assert result["far"]["stay_lane"]["observed"] == 443
    for band in ("near", "far", "all"):
        for row in result[band].values():
            assert row["positive"] + row["zero"] == row["observed"]
    metrics = json.loads((PUBLIC / "review-camp-distance-20261210.json").read_bytes())["metrics"]
    report = json.loads((PUBLIC / "carry-route-coverage-001.json").read_bytes())
    with pytest.raises(ValueError):
        report["groups"]["move_to_jungle"]["30"]["income_available"]["cases"] -= 1
        coverage._neutral_income(metrics, report)
    report["groups"]["move_to_jungle"]["30"]["income_available"]["cases"] += 1
    with pytest.raises(ValueError):
        metrics["folds"][0]["positive_amount"]["move_to_jungle"]["all"]["cases"] += 1
        coverage._neutral_income(metrics, report)


def test_lost_joins_cover_every_small_configuration():
    for n in range(6):
        universe = set(range(n))
        sets = [{i for i, keep in enumerate(mask) if keep} for mask in product((0, 1), repeat=n)]
        found = {}
        for left, right in product(sets, repeat=2):
            size = len(left & right)
            found.setdefault((len(left), len(right)), set()).add(size)
            known = {"cases": len(left) + len(right), "matches": len(left | right)}
            observed = coverage._overlap(
                {"matches": len(left), "cases": len(left)},
                {"matches": len(right), "cases": len(right)},
                known,
                n,
            )
            assert observed == dict(
                both=size,
                lane_only=len(left - right),
                jungle_only=len(right - left),
                neither=len(universe - left - right),
            )
        for (a, b), results in found.items():
            assert coverage._bounds(a, b, n) == {"min": min(results), "max": max(results)}


def test_window_limits_cover_all_jump_placements_in_small_runs():
    sources = json.loads((PUBLIC / "carry-transition-resources-001.json").read_bytes())["all"]
    for lengths in ((8,), (2, 4, 3), (1, 1, 6)):
        size = sum(lengths)
        edges = size - len(lengths)
        for mask in product((0, 1), repeat=edges):
            jumps = sum(mask)
            players = dict(
                match_slots=1,
                statuses={"located": size, "dead": 300 - size},
                located_run_samples=Counter(lengths),
                adjacent_pairs={"continuous": edges, "gap": 299 - edges},
                entity_pairs={"same": 299},
            )
            sources["camp"].update(
                continuous=edges - jumps, jump=jumps, gap=299 - edges, seconds=300
            )
            result = coverage._positions(players, sources, (1, 2, 3, 6))
            for horizon, window in result["windows"].items():
                h = int(horizon)
                offset = valid = 0
                for length in lengths:
                    valid += sum(
                        not any(mask[i : i + h]) for i in range(offset, offset + length - h)
                    )
                    offset += length - 1
                assert window["without_jump"]["min"] <= valid <= window["without_jump"]["max"]


@pytest.mark.parametrize("name", ["carry-macro-plan-001.json", "carry-route-coverage-001.json"])
def test_payload_mutation_fails_before_projection(monkeypatch, name):
    real_read = workflow.read_source_bytes
    monkeypatch.setattr(
        workflow, "read_source_bytes", lambda p: real_read(p) + (b" " if p.name == name else b"")
    )
    with pytest.raises(ValueError, match="Changed"):
        workflow.public()


def test_equal_sizes_do_not_make_different_sources_joinable():
    plan = json.loads((PUBLIC / "carry-macro-plan-001.json").read_bytes())
    tables = {k: json.loads((PUBLIC / k).read_bytes()) for k in plan["inputs"]}
    tables["carry-route-coverage-001.json"]["publication_sha256"] = "0" * 64
    with pytest.raises(ValueError):
        coverage.summarize(plan, tables)


def test_cli_fails_closed_and_does_not_echo_decoder_data(monkeypatch, capsys):
    def fail():
        print("private details")
        print("raw events", file=sys.stderr)
        raise ValueError("sensitive packet")

    main = runpy.run_path(str(CLI))["main"]
    monkeypatch.setattr(workflow, "local", fail)
    assert main(["--fixture"]) == 1
    out, err = capsys.readouterr()
    assert (
        not out and "未通过" in err and not any(k in err for k in ("private", "raw", "sensitive"))
    )
    with pytest.raises(SystemExit):
        main(["--fixture", "--check"])


def test_invalid_join_and_marginals_are_rejected():
    with pytest.raises(ValueError):
        coverage._bounds(12, 3, 10)
    lane = dict(cases=5, matches=5)
    with pytest.raises(ValueError):
        coverage._overlap(lane, lane, dict(cases=10, matches=3), 10)
