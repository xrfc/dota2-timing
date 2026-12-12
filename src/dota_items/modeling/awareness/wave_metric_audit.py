"""Public arithmetic only for the #94 and #95 three-way meeting reports.

No scoring rows are recovered. Check the reported intervals as inputs to
descriptive gates. Reproducing the bootstrap requires paired game scores.
"""

import math
from collections import Counter
from fractions import Fraction
from statistics import fmean

_EPS = 1e-12
_SIDES = ("radiant", "dire")
_METRICS = ("accuracy", "brier")
_PAIRS = {"both_correct", "both_wrong", "fixed", "broken"}
_ARMS = {f"A{i}" for i in range(8)} | {"D_front", "D_hp", "D_actor", "D_static"}


def _check(ok, what):
    if not ok:
        raise ValueError("Inconsistent public meeting " + what)


def _count(n):
    _check(type(n) is int and n >= 0, "count")
    return n


def _value(x, lo=0, hi=1):
    _check(type(x) in (int, float) and math.isfinite(x) and lo <= x <= hi, "metric")
    return x


def _near(x, y):
    _check(type(x) in (int, float) and math.isclose(x, y, abs_tol=_EPS, rel_tol=0), "arithmetic")


def _calibration(cal, n, accuracy):
    bins = cal["bins"]
    _check(cal["target"] == "top_label" and len(bins) == 5, "calibration target")
    _check(sum(_count(b["rows"]) for b in bins) == n, "calibration support")
    weights, hits, gaps = [], [], []
    for i, b in enumerate(bins):
        lo, hi = i / 5, (i + 1) / 5
        _check((b["lower"], b["upper"]) == (lo, hi), "bin edges")
        w, p, y = _value(b["match_weight"]), b["predicted"], b["observed"]
        if not b["rows"]:
            _check(w == 0 and p is None and y is None, "empty bin")
            continue
        _check(w > 0 and i > 0, "top-label mass")
        _value(p, max(lo, 1 / 3) - _EPS, hi + _EPS)
        weights.append(w)
        hits.append(w * _value(y))
        gaps.append(w * abs(p - y))
    _near(math.fsum(weights), 1)
    _near(accuracy, math.fsum(hits))
    _near(cal["ece"], math.fsum(gaps))
    _value(cal["micro_ece"])  # Generally only a range check.


def _score(row, support):
    table = row["confusion"]
    _check(
        len(table) == 3
        and all(len(r) == 3 for r in table)
        and [sum(map(_count, r)) for r in table] == support,
        "confusion rows",
    )
    correct = [r[i] for i, r in enumerate(table)]
    _value(row["macro"]["accuracy"])
    _value(row["macro"]["brier"], 0, 2)
    if "recall" in row:
        for c, n, recall in zip(correct, support, row["recall"], strict=True):
            _near(recall, c / n)
    else:
        _near(row["micro"]["accuracy"], sum(correct) / sum(support))
        _value(row["micro"]["brier"], 0, 2)
    return correct


def _same(row, other):
    _check(row["confusion"] == other["confusion"], "reference confusion")
    for k in _METRICS:
        _near(row["macro"][k], other["macro"][k])
        if "micro" in row:
            _near(row["micro"][k], other["micro"][k])


def _paired(pair, base, model):
    """Validate overlap within true classes even when global hit totals match."""
    _check(set(pair) == _PAIRS, "paired fields")
    n = sum(map(_count, pair.values()))
    a, b = base["confusion"], model["confusion"]
    joint = pair["both_correct"]
    low = high = 0
    for i, (r, s) in enumerate(zip(a, b, strict=True)):
        low += max(0, r[i] + s[i] - sum(r))
        high += min(r[i], s[i])
    _check(
        low <= joint <= high
        and n == sum(map(sum, a))
        and joint + pair["broken"] == sum(r[i] for i, r in enumerate(a))
        and joint + pair["fixed"] == sum(s[i] for i, s in enumerate(b)),
        "paired counts",
    )
    return pair["fixed"] - pair["broken"]


def _interval(values, limit):
    lower, upper = values
    _check(_value(lower, -limit, limit) <= _value(upper, -limit, limit), "interval order")
    return lower


def _gate(metric, result, base, model, micro_gain, *, pilot=False, self_pair=False):
    """The five folds have six scored games each, including on each side."""
    accuracy = metric == "accuracy"
    limit = 1 if accuracy else 2
    old, new = base["macro"][metric], model["macro"][metric]
    gain = result["gain"]
    _near(gain, new - old if accuracy else old - new)
    folds = result["fold_gains" if pilot else "folds"]
    _check(len(folds) == 5, "fold count")
    wins = sum(_value(x, -limit, limit) > _EPS for x in folds)
    _check(_count(result["wins"]) == wins, "winning folds")
    _near(gain, fmean(folds))
    lower = _interval(result["interval"], limit)
    if self_pair:
        _check(not any(folds) and not any(result["interval"]) and gain == 0, "self comparison")
    if accuracy:
        _near(result["micro_gain"], micro_gain)
        minimum = gain >= 0.02 - _EPS and micro_gain >= 0
    else:
        _near(result["relative_gain"], gain / old)
        minimum = result["relative_gain"] >= 0.05 - _EPS
    passed = wins >= 4 and lower > _EPS and minimum
    _check(result["passed" if pilot else "threshold_met"] is passed, "descriptive gate")
    return passed


def _frequency(meeting, actual):
    # Both sides in a held-out fold use one pooled training-row frequency vector.
    hist = meeting["historical"]
    n = sum(actual)
    _check(hist["matches"] == 30 and hist["rows"] == n, "historical coverage")
    groups, loss, confidence, fold_confidence = [], Fraction(), Fraction(), []
    for i, (fold, choice) in enumerate(zip(hist["folds"], meeting["choices"], strict=True)):
        _check(
            fold["fold"] == choice["fold"] == i
            and fold["matches"] == 6
            and choice["accuracy"] == "mechanism"
            and choice["brier"] == "frequency",
            "fold reference",
        )
        train = list(map(_count, choice["train_counts"]))
        test = [a - t for a, t in zip(actual, train, strict=True)]
        _check(min(test) >= 0 and sum(test) == fold["rows"], "held-out support")
        groups.append(test)
        p = [Fraction(t, sum(train)) for t in train]
        _check(p[0] > max(p[1:]) and Fraction(2, 5) <= p[0] < Fraction(3, 5), "frequency bin")
        fold_confidence.append(p[0])
        confidence += p[0] * sum(test)
        for label, count in enumerate(test):
            loss += count * sum((v - (label == k)) ** 2 for k, v in enumerate(p))
    _check(len(groups) == 5 and list(map(sum, zip(*groups, strict=True))) == actual, "fold totals")
    ref = meeting["references"]["brier"]
    _check(ref["confusion"] == [[v, 0, 0] for v in actual], "frequency predictions")
    _check(ref["calibration"]["bins"][2]["rows"] == n, "frequency calibration")
    # Every fold contributes six games, regardless of how many rows they contain.
    _near(ref["calibration"]["bins"][2]["predicted"], fmean(fold_confidence))
    brier, ece = float(loss / n), float(abs(confidence - actual[0]) / n)
    _near(ref["micro"]["brier"], brier)
    _near(ref["calibration"]["micro_ece"], ece)
    return dict(shared_by_sides=True, heldout_support=groups, micro_brier=brier, micro_ece=ece)


def _population(pilot, ablation, m):
    diag = ablation["diagnostics"]
    screen = pilot["screening"]
    _check(
        pilot["schema"] == "lane-forecast-summary/1"
        and pilot["scope"] == "pilot"
        and ablation["schema"] == "wave-state-ablation-report/1"
        and pilot["development_only"] is ablation["development_only"] is True
        and all(pilot[k] == ablation["source"][k] for k in ("frozen_sha256", "results_sha256"))
        and pilot["matches"] == ablation["matches"] == diag["paired"]["matches"] == 30
        and diag["classes"] == ["hold", "push", "retreat"]
        and set(diag["sides"]) == set(_SIDES)
        and set(ablation["arms"]) == _ARMS,
        "development sources",
    )
    _check(
        screen["considered"]
        == 1080
        == sum(_count(screen[k]) for k in ("no_actor", "no_front", "eligible"))
        and screen["eligible"] == ablation["selected"] == 567
        and ablation["scored"] == ablation["replication"]["rows"] == 455,
        "screening",
    )
    scopes = {"overall": dict(selected=567, scored=455, unknown=112, actual=[200, 131, 124])}
    layers = {"overall": m["coverage"]}
    reasons = Counter()
    for name, team in zip(_SIDES, ("team_2", "team_3"), strict=True):
        side, row = diag["sides"][name], m["strata"][team]
        _check(side["scored_matches"] == 30 and side["reasons"] == row["reasons"], "side coverage")
        reasons.update(row["reasons"])
        layers[name] = row
        scopes[name] = {k: _count(side[k]) for k in ("selected", "scored", "unknown")}
        scopes[name]["actual"] = list(map(_count, side["actual"]))
    _check(reasons == m["coverage"]["reasons"], "unknown reasons")
    for name, layer in layers.items():
        scope = scopes[name]
        _check(
            all(_count(layer[k]) == scope[k] for k in ("selected", "scored", "unknown"))
            and layer["counts"] == {str(i): x for i, x in enumerate(scope["actual"])}
            and layer["selected"] == layer["scored"] + layer["unknown"]
            and layer["scored"] == sum(scope["actual"])
            and _count(layer["missing_forecast"]) == 0
            and layer["missing_outcome"]
            == layer["unknown"]
            == sum(map(_count, layer["reasons"].values())),
            "class support",
        )
    _check(sum(scopes[s]["selected"] for s in _SIDES) == 567, "side totals")
    return scopes


def _pilot(m, actual):
    methods, refs, history = m["methods"], m["references"], m["historical"]
    _check(
        len(methods) == 16 and len(m["controls"]) == 10 and set(refs) == set(_METRICS),
        "method inventory",
    )
    n = sum(actual)
    calibrated = {
        "fixed": history["baseline"],
        "legacy": history["candidate"],
        "mechanism": refs["accuracy"],
        "frequency": refs["brier"],
        "lr_mechanism": {**methods["lr_mechanism"], "calibration": m["primary_calibration"]},
    }
    for name, row in calibrated.items():
        _score(row, actual)
        _same(row, methods[name])
        cal = row["calibration"]
        _calibration(cal, n, row["macro"]["accuracy"])
        _near(methods[name]["ece"], cal["ece"])
        if name in ("fixed", "legacy", "mechanism"):
            _near(cal["micro_ece"], 1 - row["micro"]["accuracy"])
    _paired(history["paired"], history["baseline"], history["candidate"])
    passed = {k: [] for k in _METRICS}
    net = {}
    for name, row in sorted(methods.items()):
        _score(row, actual)
        _value(row["ece"])
        if name in ("fixed", "legacy", "mechanism", "hold", "trend"):
            for weight in ("macro", "micro"):
                _near(row[weight]["brier"], 2 * (1 - row[weight]["accuracy"]))
            _near(row["ece"], 1 - row["macro"]["accuracy"])
        for k in _METRICS:
            pair = row[k]["paired"]
            gain = _paired(pair, refs[k], row)
            if k == "accuracy":
                net[name] = gain
            same = name == ("mechanism" if k == "accuracy" else "frequency")
            if same:
                _check(pair["fixed"] == pair["broken"] == 0, "reference pairing")
            if _gate(k, row[k], refs[k], row, gain / n, pilot=True, self_pair=same):
                passed[k].append(name)
    for name, control in m["controls"].items():
        base, model = (methods[x] for x in name.split("_to_"))
        diff = _paired(control["paired"], base, model)
        _near(control["gain"]["micro_accuracy"], diff / n)
        _near(control["gain"]["accuracy"], model["macro"]["accuracy"] - base["macro"]["accuracy"])
        _near(control["gain"]["brier"], base["macro"]["brier"] - model["macro"]["brier"])
    return dict(
        calibrations=len(calibrated),
        methods=len(methods),
        controls=len(m["controls"]),
        accuracy_net_correct=net,
        descriptive_passes=passed,
        primary_highest_bin=dict(m["primary_calibration"]["bins"][-1]),
    )


def _pool_confusion(groups):
    whole = groups["overall"]
    for i, r in enumerate(whole["confusion"]):
        for j, v in enumerate(r):
            _check(v == sum(groups[s]["confusion"][i][j] for s in _SIDES), "side confusion totals")


def _partition(groups, references):
    _pool_confusion(groups)
    whole = groups["overall"]
    for k in _METRICS:
        pooled = math.fsum(groups[s]["rows"] * groups[s]["micro"][k] for s in _SIDES)
        _near(whole["micro"][k], pooled / whole["rows"])
    for ref in references:
        for k, v in whole[ref]["paired"].items():
            _check(v == sum(groups[s][ref]["paired"][k] for s in _SIDES), "side paired totals")


def _ablation(m, a, scopes):
    arms, diag = a["arms"], a["diagnostics"]
    refs = {"overall": m["references"]}
    for side in _SIDES:
        models = diag["sides"][side]["models"]
        for row in models.values():
            _score(row, scopes[side]["actual"])
        refs[side] = {k: models["simple_" + k] for k in _METRICS}
        _same(refs[side]["accuracy"], models["mechanism"])
        _check(refs[side]["brier"]["confusion"] == models["fixed"]["confusion"], "side frequency")
        _same(models["lr_state"], arms["A0"][side])
    before, after = m["methods"]["lr_state"], arms["A0"]["overall"]
    _same(before, after)
    _near(before["ece"], after["calibration"]["ece"])
    _check(before["accuracy"]["paired"] == after["vs_simple"]["paired"], "A0 pairing")
    for k in _METRICS:
        _pool_confusion({s: row[k] for s, row in refs.items()})
        for old, new in (("fold_gains", "folds"), ("interval", "interval")):
            for x, y in zip(before[k][old], after["vs_simple"][k][new], strict=True):
                _near(x, y)
    by_ref, passes, nets = Counter(), {}, {}
    calibrations = self_pairs = 0
    for name, groups in sorted(arms.items()):
        _check(set(groups) == set(scopes), "scopes")
        references = ["vs_A0", "vs_simple"] + (["vs_A1", "vs_A2"] if name == "A3" else [])
        for scope, pop in scopes.items():
            row, n = groups[scope], pop["scored"]
            _check(_count(row["rows"]) == n and _count(row["matches"]) == 30, "arm coverage")
            correct = _score(row, pop["actual"])
            _calibration(row["calibration"], n, row["macro"]["accuracy"])
            calibrations += 1
            if name in ("A0", "A2", "A3"):
                pop[name] = dict(
                    correct=correct,
                    predicted=list(map(sum, zip(*row["confusion"], strict=True))),
                    match_accuracy=row["macro"]["accuracy"],
                    match_ece=row["calibration"]["ece"],
                )
            _check(
                {k for k in row if k.startswith("vs_")} == set(references), "comparison inventory"
            )
            for ref in references:
                comparison = row[ref]
                by_ref[ref] += 1
                base = (
                    refs[scope]
                    if ref == "vs_simple"
                    else dict.fromkeys(_METRICS, arms[ref[3:]][scope])
                )
                pair = comparison["paired"]
                net = _paired(pair, base["accuracy"], row)
                same = ref == "vs_" + name
                if same:
                    self_pairs += 1
                    _check(pair["fixed"] == pair["broken"] == 0, "self pairing")
                key = ref + "_" + scope
                nets.setdefault(key, {})[name] = net
                approved = passes.setdefault(key, {k: [] for k in _METRICS})
                for k in _METRICS:
                    if _gate(k, comparison[k], base[k], row, net / n, self_pair=same):
                        approved[k].append(name)
        _partition(groups, references)
    for k in _METRICS:
        gap = diag["paired"][k]
        for side in _SIDES:
            _near(gap[side + "_gain"], arms["A0"][side]["vs_simple"][k]["gain"])
        _near(gap["dire_minus_radiant"], gap["dire_gain"] - gap["radiant_gain"])
        _interval(gap["ci95"], 2 if k == "accuracy" else 4)
    return dict(
        calibrations=calibrations,
        comparisons=by_ref.total(),
        by_reference=dict(by_ref),
        self_comparisons=self_pairs,
        intervals=2 * by_ref.total(),
        separate_side_intervals=len(_METRICS),
        accuracy_net_correct=nets,
        descriptive_passes=passes,
    )


def summarize(pilot: dict, ablation: dict) -> dict:
    """Audit the published development summaries after upstream digest checks."""
    try:
        m = pilot["tasks"]["meeting"]
        scopes = _population(pilot, ablation, m)
        actual = scopes["overall"]["actual"]
        frequency = _frequency(m, actual)
        first = _pilot(m, actual)
        second = _ablation(m, ablation, scopes)
        return dict(
            schema="wave-metric-audit/1",
            task="meeting",
            development_only=True,
            matches=30,
            classes=list(ablation["diagnostics"]["classes"]),
            scopes=scopes,
            calibrations=first["calibrations"] + second["calibrations"],
            pilot=first,
            ablation=second,
            frequency=frequency,
            checked_from_bins=["match_weighted_accuracy", "match_weighted_top_label_ece"],
            not_reconstructed=[
                "case_probabilities",
                "general_micro_ece",
                "general_brier",
                "paired_game_bootstrap",
                "inner_fold_selection",
            ],
        )
    except (AttributeError, KeyError, IndexError, TypeError, ArithmeticError) as exc:
        raise ValueError("Malformed public meeting report") from exc
