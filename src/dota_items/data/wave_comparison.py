"""Descriptive comparisons, never a change to the frozen wave forecasts.

The historical part accepts only summary tables. The rehearsal takes invented
prefixes and separate labels. It does not open a replay, choose a threshold or fit.
"""

from collections import Counter
from dataclasses import dataclass
from math import sqrt
from statistics import fmean

from dota_items.contracts.numeric import number

from .wave_forecast import MARCH
from .whole_wave_review import ANCHORS, SHIFT

DIRECTIONS = ("hold", "push", "retreat")
BINARY = ("not_push", "push")
BANDS = ("behind", "near", "ahead")
SIDES = ("radiant", "dire")


def _rate(n, d):
    return n / d if d else None


def scores(matrix, labels=DIRECTIONS):
    """Rows are truth, columns are prediction. Leave undefined rates empty."""
    size = len(labels)
    if (
        size < 2
        or len(set(labels)) != size
        or len(matrix) != size
        or any(len(row) != size or any(type(x) is not int or x < 0 for x in row) for row in matrix)
    ):
        raise ValueError("Invalid confusion matrix")
    by_class = {}
    for i, label in enumerate(labels):
        tp = matrix[i][i]
        support = sum(matrix[i])
        predicted = sum(row[i] for row in matrix)
        by_class[label] = dict(
            support=support,
            predicted=predicted,
            tp=tp,
            fp=predicted - tp,
            fn=support - tp,
            precision=_rate(tp, predicted),
            recall=_rate(tp, support),
            f1=_rate(2 * tp, predicted + support),
        )
    n = sum(map(sum, matrix))
    recalls = [c["recall"] for c in by_class.values()]
    f1s = [c["f1"] for c in by_class.values()]
    return dict(
        classes=list(labels),
        confusion=matrix,
        by_class=by_class,
        scored=n,
        accuracy=_rate(sum(c["tp"] for c in by_class.values()), n),
        balanced_accuracy=fmean(recalls) if None not in recalls else None,
        macro_f1=fmean(f1s) if None not in f1s else None,
    )


def _binary(matrix):
    return [
        [matrix[0][0] + matrix[0][2] + matrix[2][0] + matrix[2][2], matrix[0][1] + matrix[2][1]],
        [matrix[1][0] + matrix[1][2], matrix[1][1]],
    ]


def _stratum(group):
    actual = group["actual"]
    models = group["models"]
    matrices = {
        "always_hold": [[n, 0, 0] for n in actual],
        **{k: models[k]["confusion"] for k in ("legacy", "mechanism")},
    }
    result = {}
    for name, matrix in matrices.items():
        tri = scores(matrix)
        if (
            list(map(sum, matrix)) != actual
            or tri["scored"] != group["scored"]
            or group["scored"] + group["unknown"] != group["selected"]
        ):
            raise ValueError("Directions do not share the same denominator")
        result[name] = dict(
            directions=tri,
            push_only=scores(_binary(matrix), BINARY),
            published_equal_match_direction_accuracy=models.get(name, {}).get("macro_accuracy"),
        )
    return dict(
        selected=group["selected"],
        unscored=group["unknown"],
        unscored_rate=_rate(group["unknown"], group["selected"]),
        scored_matches=group["scored_matches"],
        rules=result,
    )


def _paired_directions(history, directions):
    """Do not accept two consistent marginal totals as evidence of overlap."""
    for i, actual in enumerate(DIRECTIONS):
        values = directions["by_actual"][actual]
        table = values["legacy_by_mechanism"]
        scores(table)
        legacy = history["models"]["legacy"]["confusion"][i]
        mechanism = history["models"]["mechanism"]["confusion"][i]
        if (
            list(map(sum, table)) != legacy
            or list(map(sum, zip(*table, strict=True))) != mechanism
            or values["both_correct"] != table[i][i]
            or values["broken"] != legacy[i] - table[i][i]
            or values["fixed"] != mechanism[i] - table[i][i]
            or values["both_wrong"] != sum(legacy) - legacy[i] - mechanism[i] + table[i][i]
        ):
            raise ValueError("Mismatch in paired directions")


def published(history, directions, stops, thresholds):
    """Compare the binary position-only reference and the fixed propagation output.

    Changes can be identified exactly only after verifying the subset relation
    in every band. No joint tables by player, game or side are imputed.
    """
    if (
        history["classes"] != list(DIRECTIONS)
        or directions["classes"] != list(DIRECTIONS)
        or any(
            r["sources"] != history["sources"]
            or r["build"] != 6999
            or r["matches"] != 140
            or r["development_only"] is not True
            or r["real_fits"] != 0
            for r in (history, directions, stops, thresholds)
        )
    ):
        raise ValueError("Different public wave groups")
    total = history["overall"]
    overall = _stratum(total)
    _paired_directions(total, directions)
    sides = {name: _stratum(history["sides"][name]) for name in SIDES}
    bands = {name: _stratum(history["bands"][name]) for name in BANDS}
    for name, rule in overall["rules"].items():
        metrics = rule["directions"]
        r = directions["models"][name]
        matrix = metrics["confusion"]
        for partition in (sides, bands):
            rows = [g["rules"][name]["directions"]["confusion"] for g in partition.values()]
            if any(matrix[i][j] != sum(m[i][j] for m in rows) for i in range(3) for j in range(3)):
                raise ValueError("Wave strata do not reconcile")
        if (
            any(
                [metrics["by_class"][c][key] for c in DIRECTIONS] != r[key]
                for key in ("tp", "fp", "fn")
            )
            or metrics["accuracy"] != r["micro_accuracy"]
            or sum(r["unscored_predictions"]) + r["unscored_abstentions"] != total["unknown"]
        ):
            raise ValueError("Inconsistent original direction counts")
        rule["published_equal_match_direction_accuracy"] = r["macro_accuracy"]
        rule["unscored_predictions"] = r["unscored_predictions"]
    failed_initial = 0
    for band, g in bands.items():
        group = history["bands"][band]
        projection = thresholds["by_front"][band]
        stop = stops["bands"][band]["all"]
        matrix = g["rules"]["mechanism"]["directions"]["confusion"]
        hits = matrix[1][1]
        actual = sum(matrix[1])
        # Only separated reinforcements with the historical enemy fallback have this bound.
        if (
            stop["projection_at_selection"]["already_close"]
            or stop["selected"] != g["selected"]
            or stop["unknown"] != g["unscored"]
            or projection["selected"] != g["selected"]
            or projection["unknown"] != g["unscored"]
            or projection["above_required"]
            != stop["projection_at_selection"]["initial_above_threshold"]
            or sum(stop["projection_at_selection"].values()) != g["selected"]
            or sum(stop["projection_when_push"].values()) != actual
            or stop["projection_when_push"]["already_close"]
            or group["reinforcement"] != {"own_observed": g["selected"], "enemy_observed": 0}
            or not (
                hits
                == projection["correct_push"]
                <= projection["observed_push_above_required"]
                == stop["projection_when_push"]["initial_above_threshold"]
                <= actual
            )
            or actual != projection["observed_push"]
            or matrix[1] != stop["predicted_when_push"]
            or (
                band != "behind"
                and (any(row[1] for row in matrix) or stop["predicted_push_at_selection"])
            )
        ):
            raise ValueError("Cannot certify position subset or projection bound")
        blocked = actual - projection["observed_push_above_required"]
        g["initially_blocked_pushes"] = blocked
        g["other_missed_pushes"] = actual - hits - blocked
        g["published_push_recall"] = stop["by_match"]
        g["matches_with_push"] = stop["actual_push_matches"]
        g["matches_with_missed_push"] = stop["missed_push_matches"]
        failed_initial += blocked

    n = total["scored"]
    positives = total["actual"][1]
    home = history["bands"]["behind"]
    home_positive = home["actual"][1]
    home_negative = home["scored"] - home_positive
    reference = scores(
        [
            [n - positives - home_negative, home_negative],
            [positives - home_positive, home_positive],
        ],
        BINARY,
    )
    new = overall["rules"]["mechanism"]["push_only"]
    push = new["by_class"]["push"]
    unscored = directions["models"]["mechanism"]["unscored_predictions"][1]
    equal = stops["bands"]["all"]["all"]
    retained = push["predicted"] + unscored
    if (
        directions["scored"] != n
        or directions["selected"] != total["selected"]
        or directions["actual"] != total["actual"]
        or directions["unknown"] != total["unknown"]
        or equal["projection_when_push"]["initial_at_most_threshold"] != failed_initial
        or unscored > home["unknown"]
        or retained != equal["predicted_push_at_selection"]
        or retained != stops["bands"]["behind"]["all"]["predicted_push_at_selection"]
    ):
        raise ValueError("Unscored prompts do not reconcile")
    dropped = {
        k: [row[0], row[2]]
        for k, row in zip(DIRECTIONS, home["models"]["mechanism"]["confusion"], strict=True)
    }
    fixed = home_negative - push["fp"]
    broken = home_positive - push["tp"]
    pre = reference["by_class"]["push"]
    behind = bands["behind"]
    correct_matches = behind["published_push_recall"]["mechanism"]["correct_matches"]
    missed_matches = behind["matches_with_missed_push"]
    any_push = behind["matches_with_push"]
    return dict(
        overall=overall,
        bands=bands,
        sides=sides,
        published_equal_match_push_recall=equal["by_match"],
        matches_with_push=equal["actual_push_matches"],
        position_only=dict(
            posthoc=True,
            push_only=reference,
            unscored_alerts=home["unknown"],
            published_equal_match_binary_accuracy=None,
            by_side=None,
        ),
        change=dict(
            both_correct=n - positives - home_negative + push["tp"],
            both_wrong=positives - home_positive + push["fp"],
            fixed=fixed,
            broken=broken,
            dropped_by_actual_hold_or_retreat=dropped,
            unscored_removed=home["unknown"] - unscored,
            unscored_retained=unscored,
            behind_actual_push_matches=dict(
                hit_only=any_push - missed_matches,
                miss_only=any_push - correct_matches,
                hit_and_miss=correct_matches + missed_matches - any_push,
            ),
            precision_gain=push["precision"] - pre["precision"],
            recall_gain=push["recall"] - pre["recall"],
            accuracy_gain=new["accuracy"] - reference["accuracy"],
            balanced_accuracy_gain=new["balanced_accuracy"] - reference["balanced_accuracy"],
        ),
        missed=dict(
            initially_blocked=failed_initial, all=push["fn"], other=push["fn"] - failed_initial
        ),
        legacy_to_mechanism_by_actual=directions["by_actual"],
    )


@dataclass(frozen=True, slots=True)
class ToyAnchor:
    """Invented decisions. Guesses are supplied separately from later labels.

    offset uses signed (x+y)/sqrt(2) relative to the lane midpoint.
    own_progress uses signed x+y from spawn, if known at the anchor.
    """

    match: int
    side: str
    second: int
    offset: float
    own_progress: float | None
    legacy: str | None
    mechanism: str | None

    def __post_init__(self):
        if not (
            type(self.match) is int
            and self.match > 0
            and self.side in SIDES
            and type(self.second) is int
            and self.second in ANCHORS
            and number(self.offset)
            and (
                self.own_progress is None or number(self.own_progress) and self.own_progress >= 850
            )
            and all(v is None or v in DIRECTIONS for v in (self.legacy, self.mechanism))
        ):
            raise ValueError("Bad synthetic anchor")

    @property
    def key(self):
        return self.match, self.side, self.second

    def guesses(self):
        """Binary only. No inferred retreat label and no hidden enemy trajectory."""
        initial = None
        if self.own_progress is not None:
            initial = self.own_progress > 10 * MARCH + 2 * sqrt(2) * (SHIFT + self.offset)
        return dict(
            always_hold=False,
            position=self.offset < -SHIFT,
            initial=initial,
            legacy=None if self.legacy is None else self.legacy == "push",
            mechanism=None if self.mechanism is None else self.mechanism == "push",
        )


def paired_rehearsal(anchors, actual):
    """Exercise a prospective common-mask comparison with invented observations only.

    Missing predictions and missing labels have separate counts. Match means
    are taken after pairing, never over rows of a different denominator.
    """
    if type(anchors) is not tuple or any(type(a) is not ToyAnchor for a in anchors):
        raise ValueError("Expected a tuple of synthetic anchors")
    guesses = {a.key: a.guesses() for a in anchors}
    if len(guesses) != len(anchors):
        raise ValueError("Repeated decision")
    if type(actual) is not dict or any(
        type(k) is not tuple
        or len(k) != 3
        or type(k[0]) is not int
        or type(k[2]) is not int
        or k not in guesses
        or v is not None
        and v not in DIRECTIONS
        for k, v in actual.items()
    ):
        raise ValueError("Unknown synthetic outcome")
    names = ("always_hold", "position", "initial", "legacy", "mechanism")
    missing = {name: sum(row[name] is None for row in guesses.values()) for name in names}
    unscored = Counter()
    selected = []
    for key, g in sorted(guesses.items()):
        if actual.get(key) is None:
            unscored.update(name for name in names if g[name] is True)
        elif None not in g.values():
            selected.append((key, actual[key] == "push", g))
    sizes = Counter(k[0] for k, _, _ in selected)
    methods = {}
    for name in names:
        matrix = [[0, 0], [0, 0]]
        hits = Counter()
        fixes = breaks = 0
        for key, y, g in selected:
            matrix[int(y)][int(g[name])] += 1
            right = g[name] == y
            hits[key[0]] += int(right)
            fixes += right and g["position"] != y
            breaks += not right and g["position"] == y
        methods[name] = dict(
            push_only=scores(matrix, BINARY),
            missing_prediction=missing[name],
            alerts_without_label=unscored[name],
            fixed_vs_position=fixes,
            broken_vs_position=breaks,
            equal_match_accuracy=fmean(hits[m] / n for m, n in sizes.items()) if sizes else None,
        )
    return dict(
        synthetic_only=True,
        selected=len(anchors),
        scored=len(selected),
        matches=len(sizes),
        labels_missing=sum(actual.get(k) is None for k in guesses),
        methods=methods,
    )
