"""Candidate pauses from visible conditions. No outcome, identity, or money in a question."""

from dataclasses import dataclass

from .carry_exit_actions import LOW_HP
from .carry_exit_window import QUIET
from .carry_recovery_choice import compare
from .transition_receipts import RESOURCES


@dataclass(frozen=True, slots=True)
class Fork:
    at: int
    stage: str
    origin: int
    theme: str
    cue: str
    call: str
    scene: dict
    prompt: dict


# Earlier buckets have a concrete time constraint, assignment change or conflicting job.
# The ordering is editorial, not a predicted value. No duration or payment breaks a tie.
PRIORITY = (
    ("failed", "deadline", "competing"),
    ("pressured", "shared", "cover", "objectives", "pursuit", "detour", "resource"),
    ("respond", "leave", "return", "together"),
)


def tier(cue):
    return next(i for i, group in enumerate(PRIORITY) if cue in group)


def _question(p, scene):
    stage, call = p["stage"], p["call"]
    if stage == "support":
        if p["eta"] is None or p["via"] not in ("tower", "walk"):
            return None
        if call == "competing":
            return "support", "competing"
        if call in ("support", "tight", "brief", "approach", "far"):
            urgent = p["severity"] in ("raised", "high") or scene["line"] or scene["wild"]
            return "support", "pressured" if urgent else "respond"
    if stage == "exit":
        if p["unavailable"] or p["disarmed"]:
            return None
        if call in ("chase", "cover"):
            return "fight", "pursuit" if call == "chase" else "cover"
        if call in ("push", "defend") and (scene["line"] or scene["wild"]):
            return "objective", "objectives"
        if call == "withdraw" and p["risk"] and (p["hot"] or p["urgent"]):
            return "fight", "leave"
    if stage == "route" and call in ("tower", *RESOURCES):
        if len(p["options"]) >= 2:
            if "tower" in p["options"]:
                return "objective", "objectives"
            return "route", "resource"
    if stage == "relay" and p["eta"] is not None:
        if call == "split" and p["ally"] is not None:
            return "relay", "shared"
        if call in ("camp", "back") and p["spare"] is not None:
            if p["room"] is not None or p["ready"]:
                return "relay", "detour"
    if stage == "defense" and call in ("tp", "cover", "trade", "farm"):
        return "defense", "failed"
    return None


def ordinary(at, scene, pauses):
    """The same call at different seconds can have different costs or options."""
    for p in pauses:
        if result := _question(p, scene):
            theme, cue = result
            yield Fork(at, p["stage"], p["origin"], theme, cue, p["call"], scene, p)


def returning(origin, scene, view):
    """Inspect a pause, independently of whether it eventually led to a last hit."""
    decision = compare(view)
    call = decision["call"]
    options = decision["available"]
    if not options:
        return None
    if call == "cover":
        theme, cue = "fight", "cover"
    elif call == "defend" or decision["reason"] == "relief":
        theme, cue = "objective", "objectives"
    elif call == "tower" or call in RESOURCES:
        if decision["reason"] == "deadline" or (
            decision["variant"] and any(r["margin"] is not None for r in decision["trials"])
        ):
            theme, cue = "objective", "deadline"
        elif view["push"] and view["push"]["ready"]:
            theme, cue = "objective", "objectives"
        elif len(options) > 1:
            theme, cue = "route", "resource"
        elif view["since"] >= QUIET:
            theme, cue = "recovery", "return"
        else:
            return None
    else:
        return None
    return Fork(
        view["at"], "recovery", origin, theme, cue, call, scene, dict(view=view, choice=decision)
    )


def both(scene):
    return bool(
        scene
        and scene["line"]
        and scene["wild"]
        and not scene["home"]
        and not scene["foes"]
        and not scene["fog"]
        and not scene["defend"]
        and (scene["hp"] or 0) > LOW_HP
    )


def crossroads(at, scene, prior):
    """A question only. A nearby unit does not establish a safe or feasible hit."""
    if both(scene) and not both(prior):
        return Fork(at, "nearby", at, "route", "together", "inspect", scene, {})
    return None
