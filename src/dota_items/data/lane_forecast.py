"""Development experiments on #89's published, separate before/after records.

These inputs measure visible opportunities. Base ranges omit modifiers, and
resource checks cannot establish cast success, attack timing or player intent.
"""

from . import lane_decision_assessment as legacy

_HEROES = ("actor", "partner", "opponent")


def _verify(before):
    if set(before) != {"id", "case", "context", "assessment"}:
        raise ValueError("expected a standalone lane decision record")
    case, context = before["case"], before["context"]
    frozen = legacy.freeze_decision(case, context)
    if (
        before["id"] != frozen["id"]
        or not frozen["match"].isdecimal()
        or int(frozen["match"]) <= 0
        or type(case["team"]) is not int
        or case["team"] not in (2, 3)
        or case["id"] != f"{frozen['match']}-{case['team']}-{case['t']}"
        or case["frames"][-1]["t"] != case["t"]
        or type(context["t"]) is not int
        or type(context.get("tick")) is not int
    ):
        raise ValueError("invalid lane decision identity or tick")
    # Compare canonical hashes so True and 1 cannot silently replace each other.
    if legacy._digest(frozen) != legacy._digest(before["assessment"]):
        raise ValueError("lane decision source or frozen assessment mismatch")
    # The new features also consume non-focal creeps and the context's mana.
    # Keep them tied to the same snapshot as the original five claims.
    frame = case["frames"][-1]
    for kind in ("heroes", "creeps"):
        ids = [u["id"] for u in frame[kind]]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate visible unit in lane decision")
    for role in _HEROES:
        state = context.get(role + "_state") or {}
        point = legacy._unit(frame, "heroes", case[role])
        team = 5 - case["team"] if role == "opponent" else case["team"]
        if point.get("team", team) != team or any(
            state[k] != point[k]
            for k in ("hp", "max_hp", "mana", "max_mana", "x", "y")
            if k in state and k in point
        ):
            raise ValueError("lane hero context differs from decision snapshot")
    return frozen


def _value(row, key):
    value = row.get(key)
    return value if legacy._number(value) and value >= 0 else None


def _difference(a, b):
    return a - b if a is not None and b is not None else None


def _fraction(row, key):
    value, maximum = _value(row, key), _value(row, "max_" + key)
    return value / maximum if maximum and value is not None else None


def _composition(frame, team, target):
    # Match the original opportunity radius and low-health screen. Neither is
    # evidence of the hero's actual damage or of securing this specific creep.
    result = {"target_hp": _value(target, "hp"), "target_hp_fraction": _fraction(target, "hp")}
    for side, number in (("ally", team), ("enemy", 5 - team)):
        nearby = [
            creep
            for creep in frame["creeps"]
            if creep.get("team") == number
            and (distance := legacy._distance(creep, target)) is not None
            and distance <= 850
        ]
        known = [c for c in nearby if _fraction(c, "hp") is not None]
        result[f"{side}_visible_creeps"] = len(nearby)
        result[f"{side}_low_creeps"] = sum(c["hp"] <= min(110, 0.25 * c["max_hp"]) for c in known)
        result[f"{side}_missing_creep_hp"] = len(nearby) - len(known)
        result[f"{side}_ranged_creeps"] = sum(c.get("kind") == "ranged" for c in nearby)
    return result


def _hero_features(context):
    result = {}
    for role in ("actor", "partner"):
        state = context.get(role + "_state") or {}
        mana = _value(state, "mana")
        reach = _value(state, "attack_range")
        base = state.get("attack_range_basis") == "build_6999_hero_base"
        result[f"{role}_base_range"] = reach if base and reach else None
        result[f"{role}_mana"] = mana
        result[f"{role}_mana_fraction"] = _fraction(state, "mana")
        # Count only visible, learned, activated, mana-consuming slots. Zero
        # cost can also describe a passive. No unverified cast ranges enter.
        slots = [
            s
            for s in state.get("abilities") or ()
            if _value(s, "level")
            and s.get("hidden") is False
            and s.get("activated") is True
            and _value(s, "mana_cost")
            and _value(s, "cd") is not None
        ]
        result[f"{role}_known_mana_slots"] = len(slots)
        result[f"{role}_funded_off_cd"] = (
            sum(s["cd"] == 0 and mana >= s["mana_cost"] for s in slots)
            if slots and mana is not None
            else None
        )
    return result


def _points(case, frame):
    return {
        role: legacy._unit(frame, "creeps" if role == "target" else "heroes", case[role])
        for role in (*_HEROES, "target")
    }


def predict(before):
    """Make five fixed guesses and numeric feature groups using decision-side data only."""
    frozen = _verify(before)
    case, context = before["case"], before["context"]
    frames = {frame["t"]: frame for frame in case["frames"]}
    frame = frames[case["t"]]
    now = _points(case, frame)
    past = _points(case, frames.get(case["t"] - legacy.LOOKBACK, {}))
    state = {
        "actor_target_distance": legacy._distance(now["actor"], now["target"]),
        "actor_opponent_distance": legacy._distance(now["actor"], now["opponent"]),
        "partner_opponent_distance": frozen["gap"],
    }
    history = {}
    for role in (*_HEROES, "target"):
        hp = _value(now[role], "hp")
        if role != "target":
            state[role + "_hp"] = hp
            state[role + "_hp_fraction"] = _fraction(now[role], "hp")
        history[role + "_hp_change"] = _difference(hp, _value(past[role], "hp"))
        history[role + "_displacement"] = legacy._distance(now[role], past[role])
    for role in ("actor", "partner"):
        old_distance = legacy._distance(past[role], past["opponent"])
        history[role + "_gap_change"] = _difference(
            state[role + "_opponent_distance"], old_distance
        )
        # Hold the opponent at their old position to isolate the ally's motion.
        history[role + "_withdrawal"] = _difference(
            legacy._distance(now[role], past["opponent"]), old_distance
        )

    hero = _hero_features(context)
    reach = hero["actor_base_range"]
    farm = _difference(reach, state["actor_target_distance"])
    pressure = _difference(reach, state["actor_opponent_distance"])
    net, _ = legacy._net_reach(context.get("actor_state") or {}, state["actor_opponent_distance"])
    mechanism = {
        "target_base_margin": farm,
        "opponent_base_margin": pressure,
        "grasp_in_base_range_and_ready": None if net is None else int(net),
    }
    # These fallbacks leave the original paired scoring mask untouched.
    guesses = {
        row["key"]: row["baseline"] if row["expected"] is None else row["expected"]
        for row in frozen["claims"]
    }
    if farm is not None:
        guesses["farm"] = farm >= 0
    if net or pressure is not None:
        guesses["pressure"] = net is True or pressure >= 0
    if history["partner_withdrawal"] is not None:
        guesses["separation"] = history["partner_withdrawal"] > 0
    for role, task in (("actor", "self_alive"), ("partner", "partner_alive")):
        hp, change = state[role + "_hp"], history[role + "_hp_change"]
        # Stress test one further burst of equal net loss, with no healing credit.
        margin = hp + min(0, change) if change is not None else None
        mechanism[role + "_burst_hp"] = margin
        if margin is not None:
            guesses[task] = margin > 0
    return {
        "features": {
            "state": state,
            "composition": _composition(frame, case["team"], now["target"]),
            "history": history,
            "hero": hero,
            "mechanism": mechanism,
        },
        "guesses": {task: {"mechanism": int(value)} for task, value in guesses.items()},
    }


def _missing(check, observations):
    key = check["key"]
    flags = []
    if check["expected"] is None:
        flags.append(
            {
                "farm": "missing_decision_positions",
                "pressure": "missing_actor_opponent_positions",
                "separation": "missing_partner_opponent_positions",
                "partner_alive": "missing_partner_hp_history",
                "self_alive": "missing_actor_hp_history",
            }[key]
        )
    if check["observed"] is None:
        flags.append(
            {
                "farm": "missing_last_hit_counter",
                "pressure": "uncertain_damage_attribution",
                "partner_alive": "missing_partner_life",
                "self_alive": "missing_actor_life",
                "separation": "missing_endpoint_gap"
                if observations.get("gap_end") is None
                else "missing_decision_gap",
            }[key]
        )
        if key == "separation" and observations.get("gap_end") is None:
            for role in ("partner", "opponent"):
                alive = (observations.get(role + "_state") or {}).get("alive")
                if alive is False:
                    flags.append(role + "_dead")
                elif alive is None:
                    flags.append(role + "_unobserved")
    return flags


def labels(before, after):
    """Reproduce #89 checks separately, retaining either source of unscorability."""
    frozen = _verify(before)
    obs = after["observations"]
    if (
        after["id"] != frozen["id"]
        or type(obs.get("start")) is not int
        or type(obs.get("end")) is not int
        or obs.get("start_tick") != before["context"]["tick"]
    ):
        raise ValueError("lane follow-up identity or tick mismatch")
    # #89 required both native endpoints, which establishes #87's
    # damage_window_known. grade_decision also checks event ticks and counters.
    reveal = {key: obs[key] for key in ("id", "start", "end", "last_hits", "damage_uncertain")}
    reveal["damage_window_known"] = True
    reveal["damage"] = [
        {key: event[key] for key in ("t", "attacker", "target", "value")} for event in obs["damage"]
    ]
    review = legacy.grade_decision(frozen, reveal, obs)
    if legacy._digest(review) != legacy._digest(after["review"]):
        raise ValueError("published lane review differs from frozen checks or observations")
    result = {}
    for check in review["checks"]:
        flags = _missing(check, obs)
        result[check["key"]] = {
            "expected": None if check["expected"] is None else int(check["expected"]),
            "observed": None if check["observed"] is None else int(check["observed"]),
            "reason": flags[0] if flags else None,
            "flags": flags,
        }
    return result
