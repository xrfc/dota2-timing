"""Descriptive sensitivity for authored cases. A game gets one vote or none."""

from fractions import Fraction

from dota_items.contracts.decision_match import CHAPTERS, PRIMARY

from .decision_match_scores import compare_guesses, total_scores

FORECASTS = ("timing", "original", "always_yes")
SELECTORS = ("spread", "ranked", "uniform")


def _rows(games, methods):
    values = {}
    for match, row in games.items():
        counts = [(row[k]["n"], row[k]["d"]) for k in methods]
        if len({d for _, d in counts}) != 1 or any(
            type(n) is not int or type(d) is not int or not 0 <= n <= d for n, d in counts
        ):
            raise ValueError("Missing or unpaired within-game denominator")
        if counts[0][1]:
            values[match] = {k: Fraction(n, d) for k, (n, d) in zip(methods, counts, strict=True)}
    return values


def _compare(values, methods, included):
    # Work in exact fractions even when the display would round two rates
    # to the same value. An undefined comparison never passes a check.
    rows = [values[m] for m in included if m in values]
    rates = {k: sum(r[k] for r in rows) / len(rows) if rows else None for k in methods}
    preferred, *others = methods
    margins = {}
    for other in others:
        difference = rates[preferred] - rates[other] if rows else None
        margins[other] = (
            dict(
                numerator=difference.numerator,
                denominator=difference.denominator,
                rate=round(float(difference), 6),
            )
            if rows
            else None
        )
    return dict(
        games=len(rows),
        rates={k: round(float(v), 6) if v is not None else None for k, v in rates.items()},
        margins=margins,
    )


def sensitivity(games, methods, blocks):
    """Recompute all contrasts, including omissions of games with no denominator."""
    population = [m for members in blocks.values() for m in members]
    if len(population) != len(games) or set(population) != games.keys():
        raise ValueError("Repeated, missing or unexpected game in transfer blocks")
    values = _rows(games, methods)
    all_games = sorted(games)
    overall = _compare(values, methods, all_games)
    by_block = {k: _compare(values, methods, ids) for k, ids in blocks.items()}
    omit_game = {
        str(m): _compare(values, methods, [j for j in all_games if j != m]) for m in all_games
    }
    omit_block = {
        k: _compare(values, methods, [j for j in all_games if j not in ids])
        for k, ids in blocks.items()
    }
    primary = methods[0]
    wins = {}
    for other in methods[1:]:
        differences = [row[primary] - row[other] for row in values.values()]
        wins[other] = dict(
            ahead=sum(d > 0 for d in differences),
            tied=sum(d == 0 for d in differences),
            behind=sum(d < 0 for d in differences),
        )

    def positive(row):
        return all(d and d["numerator"] > 0 for d in row["margins"].values())

    return dict(
        overall=overall,
        empty=[m for m in all_games if m not in values],
        wins=wins,
        by_block=by_block,
        without_game=omit_game,
        without_block=omit_block,
        checks=dict(
            overall=positive(overall),
            without_each_game=all(map(positive, omit_game.values())),
            without_each_block=all(map(positive, omit_block.values())),
        ),
    )


def forecast_metrics(games, predictions, plan):
    # Never choose a second by whether either forecast or the outcome was known.
    def offset(r):
        item = r[0]["item"]
        return item["second"] - CHAPTERS[item["index"]][1]

    blocks = plan["blocks"]
    first = {m: [r for r in rows if offset(r) == 0] for m, rows in games.items()}
    first_rows = [r for rows in first.values() for r in rows]
    both = [r for rows in games.values() for r in rows]
    second = [r for r in both if offset(r) == 1]
    claims = compare_guesses(first_rows, predictions)
    common = {m: compare_guesses(rows, predictions)["common"] for m, rows in first.items()}
    comparison = sensitivity(common, FORECASTS, blocks)
    rules = plan["forecast"]
    checks = dict(
        **comparison["checks"],
        enough_games=comparison["overall"]["games"] >= rules["min_games"],
        enough_per_block=all(
            group["games"] >= rules["min_per_block"] for group in comparison["by_block"].values()
        ),
        coverage=claims["timing"]["evaluable"]["n"] >= claims["original"]["evaluable"]["n"],
    )

    def topics(rows):
        return {
            t: compare_guesses([r for r in rows if r[0]["item"]["topic"] == t], predictions)
            for t in PRIMARY
        }

    subsets = {k: [r for m in ids for r in first[m]] for k, ids in blocks.items()}
    waves = {}
    for name, group in (("all", first_rows), ("wave", subsets["wave"])):
        waves[name] = {
            str(t): compare_guesses([r for r in group if r[0]["item"]["second"] == t], predictions)
            for topic, t in CHAPTERS
            if topic == "wave"
        }
    return dict(
        first=claims,
        second=compare_guesses(second, predictions),
        both=compare_guesses(both, predictions),
        by_topic=topics(first_rows),
        by_block={k: compare_guesses(rows, predictions) for k, rows in subsets.items()},
        premise=topics(subsets["premise"]),
        wave=waves,
        paired=comparison,
        gate=dict(checks=checks, passed=all(checks.values())),
    ), common


def _hits(rows, method, size):
    return {
        tuple(card["reference"])
        for row in rows
        for card in row["methods"][method][size]["selected"]
        if card["reference"] is not None
    }


def _changes(rows, size):
    references = {tuple(e["example"]) for row in rows for e in row["references"]}
    before, after = (_hits(rows, k, size) for k in ("ranked", "spread"))
    groups = {
        "both": before & after,
        "ranked_only": before - after,
        "spread_only": after - before,
        "neither": references - before - after,
    }
    return {
        k: dict(
            count=len(refs),
            risk=sum(r[3] == "risk" for r in refs),
            positive=sum(r[3] == "positive" for r in refs),
            examples=sorted(map(list, refs)),
        )
        for k, refs in groups.items()
    }


def _support(rows, size):
    hits = {method: _hits(rows, method, size) for method in SELECTORS}
    locations = []
    for row in rows:
        for entry in row["references"]:
            key = tuple(entry["example"])
            if key[1:] != (1140, "support", "risk"):
                continue
            # A miss with a retained candidate differs from failure to
            # qualify. Uniform sampling has no single rank across cutoffs.
            picked = {k: key in refs for k, refs in hits.items()}
            locations.append(
                dict(
                    match_id=key[0],
                    original_ranks=entry["ranks"],
                    picked=picked,
                    stage="candidate" if entry["ranks"] else entry["reason"],
                )
            )
    return dict(
        references=len(locations),
        hits={k: sum(r["picked"][k] for r in locations) for k in SELECTORS},
        dropped=[
            r["match_id"] for r in locations if r["picked"]["ranked"] and not r["picked"]["spread"]
        ],
        cases=locations,
    )


def _metric(rows, size, metric, blocks):
    return sensitivity(
        {r["match_id"]: {k: r["methods"][k][size][metric] for k in SELECTORS} for r in rows},
        SELECTORS,
        blocks,
    )


def review_metrics(rows, blocks):
    totals = total_scores(rows)
    pressure = [r for r in rows if r["match_id"] in blocks["pressure"]]
    comparisons = {}
    for size in ("top3", "top5"):
        comparisons[size] = dict(
            **{
                metric: _metric(rows, size, metric, blocks)
                for metric in ("recall", "risk_recall", "positive_recall")
            },
            changes=_changes(rows, size),
            support=_support(rows, size),
            pressure_support=_support(pressure, size),
        )
    primary = comparisons["top5"]
    risk = primary["risk_recall"]["overall"]["margins"]
    support = primary["support"]
    checks = dict(
        **primary["recall"]["checks"],
        risk=all(d is not None and d["numerator"] >= 0 for d in risk.values()),
        observed_support=support["hits"]["ranked"] > 0,
        retained_support=not support["dropped"],
    )
    # Triggers and default display counts describe the original list only.
    return dict(
        pooled=totals["methods"],
        original_counts=totals["counts"],
        empty_matches=totals["empty_matches"],
        references=totals["reference_count"],
        comparisons=comparisons,
        gate=dict(checks=checks, passed=all(checks.values())),
    )
