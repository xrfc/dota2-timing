"""Recompute what the six public tables say, without imputing any missing joins."""


def _require(ok):
    if not ok:
        raise ValueError("Incompatible public macro evidence")


def _bounds(a, b, total):
    """Possible intersection of two subsets of one finite population."""
    _require(all(type(x) is int and 0 <= x <= total for x in (a, b, total)))
    return {"min": max(0, a + b - total), "max": min(a, b)}


def _positions(players, resources, horizons):
    slots = players["match_slots"]
    statuses = players["statuses"]
    camp = resources["camp"]
    jumps = camp["jump"]
    runs = {int(length): n for length, n in players["located_run_samples"].items()}
    _require(
        sum(k * n for k, n in runs.items()) == statuses["located"]
        and sum((k - 1) * n for k, n in runs.items())
        == players["adjacent_pairs"]["continuous"]
        == camp["continuous"] + jumps
        and players["adjacent_pairs"]["gap"] == camp["gap"]
        and players["entity_pairs"] == {"same": slots * 299}
        and sum(statuses.values()) == slots * 300 == camp["seconds"]
    )
    windows = {}
    for h in horizons:
        # h+1 samples contain h steps. Each jump breaks at most h windows.
        # Even packing jumps into runs too short for a window, each remaining
        # jump belongs to at least one window. Each window holds at most h.
        located = sum(max(0, length - h) * n for length, n in runs.items())
        short = sum((length - 1) * n for length, n in runs.items() if length <= h)
        unavoidable = (max(0, jumps - short) + h - 1) // h
        windows[str(h)] = {
            "starts": slots * 300,
            "tail": slots * h,
            "gap": slots * (300 - h) - located,
            "located": located,
            "without_jump": {"min": max(0, located - h * jumps), "max": located - unavoidable},
        }
    follow = resources["camp_follow_up"]
    contact = follow["at_entry"] + follow["later"]
    joint = follow["at_entry_joint"] + follow["later_joint"]
    _require(
        follow["entries"]
        == camp["entered"]
        == contact + sum(follow[k] for k in ("truncated", "interrupted", "no_confirmed_contact"))
        and contact == resources["camp_first_contact_6s"]["windows"]
        and joint == resources["camp_first_contact_6s"]["joint"]
    )
    return {
        "slots": slots,
        "statuses": statuses,
        "jumps": jumps,
        "windows": windows,
        "camp": {**follow, "first_contact": contact, "contact_damage_receipt": joint},
    }


def _overlap(lane, jungle, known, matches):
    """Each case has one route, but a match may include both in distinct cases."""
    both = lane["matches"] + jungle["matches"] - known["matches"]
    _require(
        lane["cases"] + jungle["cases"] == known["cases"]
        and 0 <= both <= min(lane["matches"], jungle["matches"])
        and known["matches"] <= matches
    )
    return dict(
        both=both,
        lane_only=lane["matches"] - both,
        jungle_only=jungle["matches"] - both,
        neither=matches - known["matches"],
    )


def _routes(report, cases, matches):
    groups = report["groups"]
    totals = groups["all"]
    per_second = report["cases_per_match_second"]
    _require(
        totals["total"] == dict(cases=cases, matches=matches)
        and sum(per_second.values()) == report["match_seconds"]
        and sum(int(k) * n for k, n in per_second.items()) == cases
        and totals["both_complete"] == report["availability_20_to_30"]["available_to_available"]
    )
    rows = {}
    for key, group in groups.items():
        both = group["both_complete"]
        twenty, thirty = (group[h]["available"] for h in ("20", "30"))
        total = group["total"]
        _require(
            all(
                sum(
                    group[h][s]["cases"] for s in ("available", "truncated", "event_state_conflict")
                )
                == total["cases"]
                for h in ("20", "30")
            )
            and max(0, twenty["cases"] + thirty["cases"] - total["cases"])
            <= both["cases"]
            <= min(twenty["cases"], thirty["cases"])
        )
        rows[key] = {
            "total": total,
            "20": twenty,
            "30": thirty,
            "both_complete": both,
            "only_20": twenty["cases"] - both["cases"],
            "only_30": thirty["cases"] - both["cases"],
            "neither": total["cases"] + both["cases"] - twenty["cases"] - thirty["cases"],
        }
    overlap = {}
    reasons = ("ambiguous_geometry", "jump_before_commitment", "interrupted_before_commitment")
    for key in ("total", "20", "30", "both_complete"):
        known = rows["known_route"][key]
        unknown = rows["unknown_route"][key]
        _require(
            known["cases"] + unknown["cases"] == rows["all"][key]["cases"]
            and sum(rows[r][key]["cases"] for r in reasons) == unknown["cases"]
        )
        overlap[key] = _overlap(rows["stay_lane"][key], rows["move_to_jungle"][key], known, matches)
    return dict(
        match_seconds=report["match_seconds"],
        cases_per_match_second=per_second,
        groups=rows,
        matches_by_observed_route=overlap,
    )


def _distance(distances, routes):
    bands = distances["metrics"]["coverage"]
    results = {}
    _require(bands["unknown"]["cases"] == 0)
    for band in ("all", "near", "far"):
        row = bands[band]
        lane, jungle, unknown = (
            row["routes"][k] for k in ("stay_lane", "move_to_jungle", "unknown")
        )
        _require(unknown["cases"] + row["recognized"]["cases"] == row["cases"])
        results[band] = dict(
            cases=row["cases"],
            matches=row["matches"],
            stay_lane=lane,
            move_to_jungle=jungle,
            unknown_route=unknown,
            known_route=row["recognized"],
            matches_by_observed_route=_overlap(lane, jungle, row["recognized"], row["matches"]),
        )
    for key in ("stay_lane", "move_to_jungle", "unknown_route", "known_route"):
        _require(
            results["all"][key] == routes["groups"][key]["total"]
            and results["all"][key]["cases"]
            == sum(results[b][key]["cases"] for b in ("near", "far"))
        )
    # The two sets of matches with both actions inside a band are subsets
    # of matches with both actions anywhere. No same-player assumption.
    counts = [results[b]["matches_by_observed_route"]["both"] for b in ("near", "far", "all")]
    return {
        "near": results["near"],
        "far": results["far"],
        "matches_with_both_routes_in_each_band": _bounds(*counts),
    }


def _neutral_income(metrics, report):
    """Use the original route × positive-target cells. No reconstruction of individual rows."""
    stay, move = "stay_lane", "move_to_jungle"
    groups = report["groups"]
    # An unobserved move endpoint could be in either distance group. Only the
    # registered zero-missing move cohort permits subtraction within each band.
    _require(
        groups[move]["30"]["income_available"] == groups[move]["total"]
        and groups["known_route"]["30"]["income_available"]
        == metrics["coverage"]["all"]["known_income"]
        and groups[stay]["30"]["income_available"]["cases"] + groups[move]["total"]["cases"]
        == metrics["coverage"]["all"]["known_income"]["cases"]
    )

    def split(table, band):
        bucket = table["coverage"][band]
        earned = table["positive_amount"]
        available = bucket["known_income"]["cases"]
        known_moves = bucket["routes"][move]["cases"]
        by_route = {}
        for key, denominator in ((move, known_moves), (stay, available - known_moves)):
            total = bucket["routes"][key]["cases"]
            positive = earned[key][band]["cases"]
            _require(0 <= positive <= denominator <= total)
            by_route[key] = {
                "observed": denominator,
                "positive": positive,
                "zero": denominator - positive,
                "missing": total - denominator,
            }
        _require(
            sum(r["positive"] for r in by_route.values()) == earned["all"][band]["cases"]
            and sum(r["observed"] for r in by_route.values()) == available
        )
        return by_route

    results = {band: split(metrics, band) for band in ("all", "near", "far")}
    folds = metrics["folds"]
    _require(len(folds) == 5 and {fold["outer"] for fold in folds} == set(range(5)))
    counts = [split(fold, "all") for fold in folds]
    for route, row in results["all"].items():
        for k, v in row.items():
            _require(
                v
                == results["near"][route][k] + results["far"][route][k]
                == sum(part[route][k] for part in counts)
            )
    payments = metrics["positive_amount"]
    positive = _overlap(
        payments[stay]["all"],
        payments[move]["all"],
        payments["all"]["all"],
        groups["all"]["total"]["matches"],
    )
    return {
        **results,
        "matches_with_positive_income": positive,
        "folds": len(counts),
        "folds_with_paid_stays_and_unpaid_moves": sum(
            part[stay]["positive"] > 0 and part[move]["zero"] > 0 for part in counts
        ),
    }


def _visibility(context, routes):
    enemies = context["native_enemy_audit"]
    towers = context["tower_geometry_and_state"]
    counts = towers["counts"]
    groups = routes["groups"]
    total = groups["all"]["total"]["cases"]
    hidden, absent = enemies["all_five_hidden"], enemies["none_current_position"]
    _require(
        total == enemies["cases"] == counts["cases"]
        and hidden == counts["all_hidden"]
        and hidden <= absent <= total
        and 3 * total == counts["towers"] == sum(towers["states"].values())
    )
    return {
        "all_five_hidden": hidden,
        "no_current_enemy_position": absent,
        "all_hidden_near_standing_enemy_t1": counts[
            "all_hidden_and_live_t1_within_800_of_actor_or_creeps"
        ],
        "tower_states": towers["states"],
        "no_position_and_both_outcomes": _bounds(
            absent, groups["all"]["both_complete"]["cases"], total
        ),
        "all_hidden_and_known_route": _bounds(
            hidden, groups["known_route"]["total"]["cases"], total
        ),
    }


def summarize(plan, inputs):
    """Public tables are individually authenticated by the caller before projection."""
    players = inputs["carry-transition-players-001.json"]
    resources = inputs["carry-transition-resources-001.json"]
    report = inputs["carry-route-coverage-001.json"]
    context = inputs["review-casebook-enemy-context-20261210.json"]
    study = inputs["review-study-development-20261203.json"]
    distances = inputs["review-camp-distance-20261210.json"]
    cases, matches = study["development_cases"], study["development_matches"]
    sources = distances["sources"]
    pins = plan["inputs"]
    _require(
        (plan["patch"], plan["build"]) == ("7.42a", 6999)
        and all(
            (row["patch"], row["build"]) == (plan["patch"], plan["build"])
            for row in (players, resources, context, distances)
        )
        and all(
            row["development_only"] and not row["real_fits"] for row in (players, resources, report)
        )
        and players["source_sha256"]
        == resources["source_sha256"]
        == pins["review-study-development-20261203.json"]
        and resources["player_audit_sha256"] == pins["carry-transition-players-001.json"]
        and players["protocol_sha256"] == resources["protocol_sha256"]
        and all(
            (row["start"], row["stop_exclusive"], row["role_inference"]) == (600, 900, False)
            for row in (players, resources)
        )
        and matches == sources["development_matches"] == players["matches"] == resources["matches"]
        and players["all"]["match_slots"] == matches * 10
        and cases == sources["checked_cases"]
        and resources["camp_centres_sha256"] == sources["native_centres_sha256"]
        and report["publication_sha256"] == context["publication_sha256"]
        and context["holdout"] == study["evaluation_state"] == "sealed"
        and not study["evaluation_consumed"]
        and not distances["holdout_payloads_read"]
    )
    routes = _routes(report, cases, matches)
    return dict(
        schema="carry-macro-coverage/1",
        patch=plan["patch"],
        build=plan["build"],
        matches=matches,
        role_rule="U8_safelane_1_to_10min_lh15_gap25",
        all_slots_600_to_899=_positions(players["all"], resources["all"], plan["horizons"]),
        position_one_from_900=routes,
        camp_distance=_distance(distances, routes),
        neutral_income_30=_neutral_income(distances["metrics"], report),
        visibility=_visibility(context, routes),
        holdout="sealed",
        real_fits=0,
    )
