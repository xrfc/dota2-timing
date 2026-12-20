"""Conditional, pre-action comparison of holding position and returning to a resource."""

from .carry_exit_evidence import STEP
from .carry_exit_window import QUIET, TEST_GAPS
from .carry_response_mobility import DELAYS
from .transition_receipts import RESOURCES

PATHS = ("direct", "detour")


def _hold(v, quiet):
    # Distinguish an unsafe position from an obligation to stay. Never tell a
    # controlled or threatened player to enter the fight to help a nearby ally.
    warnings = v["actor"]["warnings"]
    if "life_unknown" in warnings:
        return "check", "life_unknown"
    for flag in ("low", "fire", "burst"):
        if flag in warnings:
            return "leave", flag
    if v["exposed"]:
        return "leave", "exposed"
    if v["invulnerable"] or "control" in warnings:
        return "check", "control"
    if v["home"]:
        return "check", "home"
    if v["travel"]:
        return "check", "travel"
    if v["concealed"]:
        return "check", "hidden"
    if v["ally"]["pressure"]:
        return "cover", "ally"
    if v["ally"]["lost"]:
        return "check", "missing_ally"
    if v["arrival"] or v["ally"]["distant"]:
        return "check", "signal"
    if v["enemy"]:
        return "check", "enemy"
    if v["fog"]:
        return "check", "fog"
    if "hit" in warnings:
        return "check", "recent"
    if v["since"] < quiet:
        return "observe", "quiet"
    return None


def _projection(option, path, delay):
    if not option or option[path] is None:
        return None
    return round(option[path] + delay, 1)


def _margin(wave, path, delay):
    """Time at the tower-entry point, not travel to the creep's current position."""
    if not wave or wave["eta"] <= 0 or wave["risks"] or wave[path] is None:
        return None
    return round(wave["eta"] - wave[path] - delay, 1)


def _select(v, available, delay, path, quiet):
    if reason := _hold(v, quiet):
        return reason
    line = v["options"]["creep"]
    if v["defending"]:
        if v["defending"] == 1 and "creep" in available and line["relief"]:
            return "creep", "relief"
        return "defend", "falling"
    tower = v["push"]
    wave = line and line["wave"]
    now = _margin(wave, path, 0) if "creep" in available else None
    if wave and "creep" in available and wave["eta"] == 0:
        return "creep", "arrived"
    if now is not None and now >= 0 and now < delay:
        # This is an attainable deadline for the fixed trial, not a promise of gold.
        return "creep", "deadline"
    if tower and tower["ready"]:
        if line and line["tied"]:
            return "check", "uncertain_clock"
        if wave and "creep" in available and (now is None or now < 0):
            return "check", "uncertain_clock"
        return "tower", "siege"
    if not available:
        if any(o and "shared" in o["blocks"] for o in v["options"].values()):
            return "check", "shared"
        return "check", "no_path"
    if len(available) == 1:
        return available[0], "only"
    a, b = (v["options"][k] for k in ("creep", "neutral"))
    if a[path] == b[path]:
        return "creep", "tie"
    return ("creep" if a[path] < b[path] else "neutral"), "sooner"


def compare(view):
    """Keep every travel trial. Obligation and exposure take precedence over timing."""
    options = view["options"]
    wave = options["creep"] and options["creep"]["wave"]
    available = [k for k in RESOURCES if options[k] and not options[k]["blocks"]]
    trials = []
    for path in PATHS:
        for delay in DELAYS:
            call, reason = _select(view, available, delay, path, QUIET)
            trials.append(
                dict(
                    path=path,
                    delay=delay,
                    call=call,
                    reason=reason,
                    ready={k: _projection(options[k], path, delay) for k in RESOURCES},
                    margin=_margin(wave, path, delay) if "creep" in available else None,
                )
            )
    call, reason = _select(view, available, STEP, "direct", QUIET)
    sensitivity = {str(n): _select(view, available, STEP, "direct", n)[0] for n in TEST_GAPS}
    return dict(
        call=call,
        reason=reason,
        available=available,
        trials=trials,
        quiet=sensitivity,
        variant=any(row["call"] != call for row in trials),
    )
