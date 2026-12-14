import json

import pytest

from dota_items.data import carry_timing_models as model


def rows(mid, n, positive=True, form=True):
    return [
        {
            "match_id": mid,
            "tick": 15 * i,
            "actor_id": "12-3",
            "target_id": "34-5",
            "ranged": form,
            "features": {
                "hp_fraction": 0.25,
                "loss15": None,
                "later_killer": "deliberately ignored",
            },
            "labels": {
                "death": int(positive),
                "hp": float(not positive),
                "lh9": int(positive),
                "lh15": int(positive),
                "lh30": int(positive),
            },
        }
        for i in range(n)
    ]


def test_crossfit_only_uses_other_matches_and_validation_uses_training_parameters():
    games = {20: rows(20, 200, False, False), 10: rows(10, 65, True, True)}
    report, frozen = model.develop(games)
    assert report["folds"] == {"10": 0, "20": 1}
    first = report["matches"]["10"]["death"]["ranged"]
    assert first["scorable"] == 65
    assert first["models"]["v1"]["brier"] == pytest.approx((1 - 1 / 202) ** 2)
    assert first["models"]["v2"]["brier"] == pytest.approx((1 - 1 / 202) ** 2)
    second = report["matches"]["20"]["death"]["all"]["models"]["v2"]["brier"]
    assert report["summary"]["death"]["all"]["models"]["v2"]["brier"] == pytest.approx(
        (first["models"]["v2"]["brier"] + second) / 2
    )
    assert report["matches"]["10"]["hp"]["all"]["models"]["v1"]["mae"] == 0.25
    assert report["summary"]["lh30"]["all"]["positive"] == 65
    assert set(report["summary"]["lh9"]["all"]["models"]) == {
        "constant",
        "v1",
        "hp_tree",
        "v5",
        "v6",
    }
    restored = json.loads(json.dumps(frozen))
    assert model.validate(restored, {30: rows(30, 1)})["summary"]["death"]["all"]["models"]["v1"][
        "brier"
    ] == pytest.approx((1 - 66 / 267) ** 2)
    with pytest.raises(ValueError, match="development match"):
        model.validate(restored, {20: []})
    restored["tasks"]["lh9"]["constant"] = 0
    with pytest.raises(ValueError, match="changed"):
        model.validate(restored, {30: []})


def test_task_specific_missingness_attack_form_and_anchor_support():
    one = rows(1, 4, form=None)
    two = rows(2, 3, False, False)
    one[0]["labels"]["lh9"] = None
    one[1]["features"]["hp_fraction"] = None
    for row in two:
        row["labels"]["lh30"] = None
    report, _ = model.develop({1: one, 2: two})
    s = report["matches"]["1"]["lh9"]["unknown"]
    assert (s["rows"], s["known"], s["unknown"], s["missing_anchor_hp"], s["scorable"]) == (
        4,
        3,
        1,
        1,
        2,
    )
    assert not report["matches"]["1"]["lh30"]["all"]["models"]
    assert report["summary"]["lh30"]["all"]["models"]["v6"]["matches"] == 0
    assert report["summary"]["death"]["melee"]["models"]["v5"]["matches"] == 1


def test_version_uses_whitelist_and_preserves_actual_zero_versus_missing():
    games = {i: rows(i, 160) for i in (1, 2)}
    for rs in games.values():
        for j, r in enumerate(rs):
            r["features"]["own_flight"] = 0 if j % 2 else None
            r["labels"]["death"] = int(j % 2)
    report, frozen = model.develop(games)
    m = report["summary"]["death"]["all"]["models"]
    assert m["hp_tree"]["brier"] == m["v2"]["brier"] == 0.25
    assert m["v3"]["brier"] < 0.001
    assert frozen["tasks"]["death"]["v3"]["width"] == 2 * 9
    assert "later_killer" not in frozen["feature_names"]
    assert "later_killer" not in json.dumps(frozen["tasks"])


def test_row_identity_boundaries_and_stable_match_folds():
    many = {mid: rows(mid, 2) for mid in (6, 4, 5, 1, 3, 2)}
    report, _ = model.develop(many)
    assert report["folds"] == {"1": 0, "2": 1, "3": 2, "4": 3, "5": 4, "6": 0}
    assert model._metrics(
        model._numpy().array([0.2, 0.4, 1.0]), model._numpy().array([1.0, 0.0, 1.0]), "death"
    )["ece"] == pytest.approx(0.4)
    two = rows(2, 2)
    two[0]["tick"] = two[1]["tick"]
    with pytest.raises(ValueError, match="repeated"):
        model.develop({1: [], 2: two})
    with pytest.raises(ValueError, match="another match"):
        model.develop({1: rows(2, 1), 2: []})


def test_registered_contrasts_keep_small_matches_and_unassigned_deaths():
    groups = {i: rows(i, n) for i, n in ((1, 10), (2, 120), (3, 120))}
    for samples in groups.values():
        # Half of the known deaths have unknown credit, others are labelled own credit.
        for i, r in enumerate(samples):
            if i % 2:
                r["labels"]["lh15"] = None
    report, _ = model.develop(groups)
    # Replace only the descriptive scores in this synthetic report to pin the gate arithmetic.
    for mid, m in report["matches"].items():
        for task in ("death", "lh15"):
            s = m[task]["all"]["models"]
            s["hp_tree"] = {"brier": 0.3, "ece": 0.1}
            s["v5"] = {"brier": 0.2 if mid != "1" else 0.35, "ece": 0.105}
            if task == "lh15":
                s["v6"] = {"brier": 0.1, "ece": 0.12}
    gates = dict(
        minimum_scored_rows_per_match=100,
        minimum_positive_events_per_match_for_binary=5,
        minimum_supported_development_matches=2,
        minimum_macro_brier_reduction=0.001,
        minimum_macro_hp_mae_reduction=0.002,
        minimum_fraction_of_match_wins=2 / 3,
        maximum_macro_ece_increase=0.01,
        minimum_fraction_of_classifiable_deaths_for_lh15=0.35,
    )
    comparison = model.compare(report, gates)
    effect = comparison["primary"]["death"]["hp_tree"]
    assert (effect["supported_matches"], effect["matches"], effect["wins"]) == (2, 3, 2)
    assert effect["status"] == "passed"
    assert effect["mean_gain"] == pytest.approx(0.05)
    assert effect["mean_ece_increase"] == pytest.approx(0.005)
    assert comparison["lh15_credit"]["confirmed_deaths"] == 250
    assert comparison["lh15_credit"]["classifiable_deaths"] == 125
    assert comparison["lh15_credit"]["own_rate_bounds_among_confirmed_deaths"] == [0.5, 1]
    assert comparison["primary"]["lh15"]["v5"]["status"] == "insufficient_support"
    assert comparison["descriptive"]["death"]["all"]["v5_vs_v4"]["matches"] == 3
    assert comparison["descriptive"]["death"]["all"]["v5_vs_v1"]["matches"] == 3


def test_predict_reads_only_anchor_and_matches_rowwise_unadjusted_scores():
    class AnchorOnly(dict):
        def __getitem__(self, key):
            if key in ("labels", "window"):
                pytest.fail(f"inference requested {key}")
            return super().__getitem__(key)

        def get(self, key, default=None):
            if key in ("labels", "window"):
                pytest.fail(f"inference requested {key}")
            return super().get(key, default)

    training = {mid: rows(mid, 130) for mid in (1, 2)}
    # The nonmonotone synthetic labels deliberately exercise the separate horizon fits.
    for values in training.values():
        for i, r in enumerate(values):
            r["features"]["hp_fraction"] = 0.2 if i % 2 else 0.9
            r["labels"].update(lh9=1, lh15=0, lh30=None)
    _, frozen = model.develop(training)
    observed = rows(7, 3)
    observed[0]["features"]["hp_fraction"] = 0.9
    observed[2]["features"]["hp_fraction"] = None
    bare = [AnchorOnly({k: v for k, v in row.items() if k != "labels"}) for row in observed]
    results = model.predict(frozen, bare)
    assert len(results) == 3 and model.predict(frozen, []) == []
    assert results[0]["hp"]["v1"] == 0.9 and results[1]["hp"]["v1"] == 0.25
    assert all(v is None for task in results[2].values() for v in task.values())
    assert results[0]["lh9"]["v6"] > results[0]["lh15"]["v6"]
    assert results[0]["lh30"]["v6"] is None
    scored = model.validate(frozen, {7: observed})["matches"]["7"]
    for task in model.TASKS:
        for name, m in scored[task]["all"]["models"].items():
            actual = [r["labels"][task] for r in observed[:2]]
            predictions = [r[task][name] for r in results[:2]]
            if task == "hp":
                assert m["mae"] == pytest.approx(
                    sum(abs(p - y) for p, y in zip(predictions, actual, strict=True)) / 2
                )
            else:
                assert m["brier"] == pytest.approx(
                    sum((p - y) ** 2 for p, y in zip(predictions, actual, strict=True)) / 2
                )
    with pytest.raises(ValueError, match="another match"):
        model.predict(frozen, [bare[0], dict(bare[1], match_id=8)])
    with pytest.raises(ValueError, match="changed"):
        model.predict({**frozen, "model_sha256": "wrong"}, [])
