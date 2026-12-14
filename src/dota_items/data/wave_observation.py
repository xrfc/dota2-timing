"""Post-outcome diagnostics for the unchanged #90 meeting and access checks.

All fields in this module depend on follow-up evidence. None is a forecast input.
"""

from . import whole_wave_review as wave


def _verify(before, after, index):
    """Reproduce the old decision and grade from the same side and exact cutoff."""
    t, team, frames = before["t"], before["team"], index["frames"]
    if type(t) is not int or t not in wave.ANCHORS or team != index["team"]:
        raise ValueError("Unexpected wave anchor or perspective")
    history = [frames[s] for s in range(t - 29, t + 1) if s in frames]
    if any(
        type(frames[s]["t"]) is not int or frames[s]["t"] != s
        for s in range(t - 29, t + wave.HORIZON + 1)
        if s in frames
    ):
        raise ValueError("Misaligned wave observation clock")
    # Exactly 30 seconds contain only one possible decision second.
    if wave.freeze_match(before["match"], team, history) != [before]:
        raise ValueError("Decision differs from the frozen wave or its source history")
    if wave.grade_wave(before, (), index=index) != after:
        raise ValueError("Mismatched wave identity, follow-up data or original verdict")


def _meeting_gaps(before, after, frames):
    """Identify the first unverifiable bracket, not an inferred reason a unit vanished."""
    if after["meeting"] is not None:
        return []
    own, enemy = (after["cohorts"][side] for side in ("own", "enemy"))
    launch, end = before["launch"], after["end"]
    gaps = []
    if not own:
        gaps.append("own_cohort_unverified")
    if not enemy:
        gaps.append("enemy_cohort_unverified")
    missing = any(s not in frames for s in range(launch, end + 1))
    if gaps:
        return gaps + (["missing_frame"] if missing else [])

    # #90 discards a meeting that has already occurred by the anchor.
    if wave._meeting(frames, launch, end, own, enemy):
        return ["meeting_at_or_before_anchor"]
    last = None
    saw_pair = saw_contact = False
    for s in range(launch + 1, end + 1):
        pair = wave._closest(frames[s], own, enemy) if s in frames else None
        if pair is not None:
            saw_pair = True
            if pair[0] <= wave.CONTACT:
                saw_contact = True
                previous = frames.get(s - 1, {}).get("creeps", ())
                if last is None or any(wave._find(previous, key) is None for key in pair[1:3]):
                    gaps.append("contact_without_prior_separation")
                    break
        last = pair
    if not saw_pair:
        gaps.append("no_joint_observation")
    elif not saw_contact:
        gaps.append("no_contact_observed")
    elif not gaps:
        gaps.append("contact_not_sustained")
    if missing:
        gaps.append("missing_frame")
    return gaps


def _window(before, after, frames, deaths):
    evidence = after["access"]
    if after["meeting"] is None:
        return ["meeting_unverified"], None, None
    actor, foe = before["actor"], 5 - before["team"]
    start, stop = evidence["start"], evidence["end"]
    missing = set()
    if stop - start < 12:
        missing.add("window_truncated")
    for s in range(start, stop + 1):
        if s not in frames:
            missing.add("missing_frame")
            continue
        frame = frames[s]
        hero = wave._find(frame["heroes"], actor)
        dead = deaths is not None and (s, actor) in deaths
        if hero and dead:
            raise ValueError("Dead and living actor at the same sample")
        if not hero:
            missing.add("actor_dead" if dead else "actor_unobserved")
        if not any(
            c["team"] == foe and c["id"] in after["cohorts"]["enemy"] for c in frame["creeps"]
        ):
            missing.add("enemy_unobserved")
    # Fixed reporting priority for overlap. The flags retain every observed gap.
    order = (
        "actor_dead",
        "missing_frame",
        "window_truncated",
        "actor_unobserved",
        "enemy_unobserved",
    )
    return [name for name in order if name in missing], not missing, stop - start


def _diagnosis(check, gaps):
    missing_prediction = check["expected"] is None
    if missing_prediction:
        gaps.append("missing_prediction")
    if check["observed"] is None:
        reason = gaps[0]
    else:
        reason = "missing_prediction" if missing_prediction else None
    if (reason is not None) != (check["verdict"] == "unknown"):
        raise ValueError("Diagnosis and frozen scoring denominator disagree")
    return {"reason": reason, "flags": gaps}


def diagnose(before, after, index, deaths=None):
    """Explain missing labels without converting incomplete windows to negatives.

    Pass the matching prepare_followup index. Optional deaths contains (second,
    actor ID) pairs confirmed dead *at that snapshot*. Absence alone is ambiguous.
    A complete access window has 13 consecutive observations including both ends.
    Incomplete positive observations retain their original positive verdict.
    """
    _verify(before, after, index)
    meeting, access = after["checks"]
    frames = index["frames"]
    gaps, complete, seconds = _window(before, after, frames, deaths)
    return {
        "meeting": _diagnosis(meeting, _meeting_gaps(before, after, frames)),
        "access": {
            **_diagnosis(access, gaps),
            "complete": complete,
            "window_seconds": seconds,
            "touch_t": after["access"]["t"],
            "last_hits": after["access"].get("last_hits"),
        },
    }
