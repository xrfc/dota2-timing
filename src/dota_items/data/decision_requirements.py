"""Evidence for each retrospective rule, independent of weak receipt-level questions.

Each alternative needs every named channel. A bound prerequisite can be absent
on an individual start. Unbound channels are never inferred from proxies.
"""

from dataclasses import dataclass

from .decision_highlights import CUE_KINDS

# Only these channels can be measured from the current observation adapter.
BOUND = {
    "selected_entity": "heroes.observer_evidence + index/serial",
    "located": "own visible living hero, world x/y",
    "observed_life": "heroes.life_state and health",
    "unit_channel": "team-filtered heroes and units at tick start",
    "focus": "visible enemy lane unit, index/serial, position and health",
    "camp_geometry": "camps, native 6999 spawners, verified centres and own position",
    "adjacent": "same hero and continuous position over the first second",
    "continuous_6s": "seven same-generation positions",
    "continuous_8s": "nine same-generation positions",
    "continuous_20s": "21 same-generation positions",
    "last_hits_8s": "nine observed last-hit counters on the same hero",
}
# Availability statements apply only to the capture/3 contract and this adapter.
UNBOUND = {
    "wave": "bind observed unit generations to current and subsequent cohorts",
    "visits": "bind hero, departure, site, ordered entry/exit and interruptions",
    "sightings": "track team-visible enemies and last confirmed times",
    "support": "identify an observed ally and departure without inferring a role",
    "camp_seen": "bind starting team contact to a particular camp",
    "other_area": "bind uninterrupted movement to another observed group",
    "death": "join DEATH receipt to same-generation observations of life",
    "harm": "bind received DAMAGE to the selected hero and prove interval completeness",
    "money": "complete resource-specific income by occurrence, including known zero",
}
NOT_PROVIDED = {
    "tower": "no tower entities in the capture/3 frame selection",
    "unit_payment": "GOLD recipient and reason do not include the paid victim handle",
    "attack": "no attack/release/cancel stream in the capture event types",
    "damage_handles": "no attacker and target handles in captured DAMAGE fields",
    "clear": "no site-specific clear witness in capture events",
}
NATIVE_REVIEW = {
    "event_clocks": "verify occurrence and first knowledge independently of reception",
    "complete_log": "verify losses, delays and whether an absent event can certify zero",
    "attribution": "verify native attacker, target generation and payment attribution",
}
GROUPS = {
    "bound": BOUND,
    "adapter_unbound": UNBOUND,
    "not_provided": NOT_PROVIDED,
    "native_review": NATIVE_REVIEW,
}


@dataclass(frozen=True, slots=True)
class Rule:
    # Every path also requires the selected and located observer at the origin.
    paths: tuple[tuple[str, ...], ...]
    subjects: str
    interval: str
    fallback: str


RULES = {
    "survival": Rule(
        (
            ("continuous_6s", "harm", "event_clocks", "complete_log"),
            ("observed_life", "death", "event_clocks"),
        ),
        "own hero and harm source",
        "damage 6s or life-confirmed death up to 30s",
        "observed life transition only",
    ),
    "costly_hit": Rule(
        (
            (
                "focus",
                "continuous_6s",
                "unit_payment",
                "harm",
                "event_clocks",
                "attribution",
                "complete_log",
            ),
        ),
        "focused creep, payee and damage recipient",
        "credit and damage within 6s",
        "separate payment totals and damage receipts",
    ),
    "clear_and_catch": Rule(
        (
            (
                "unit_channel",
                "camp_geometry",
                "wave",
                "visits",
                "attack",
                "unit_payment",
                "clear",
                "event_clocks",
                "attribution",
            ),
        ),
        "last visit, attacked neutral and credited member of next wave",
        "departure through same-trip return and wave payment, up to 30s",
        "independent position, contact and payment evidence",
    ),
    "withdraw": Rule(
        (("adjacent", "continuous_8s", "tower", "harm", "death", "event_clocks", "complete_log"),),
        "enemy tower and own hero",
        "up to 4s tower motion, 8s no harm or death",
        "observed displacement without safety claim",
    ),
    "contest": Rule(
        (("unit_channel", "visits", "attack", "damage_handles", "event_clocks", "attribution"),),
        "own hero, other actor and same neutral generation",
        "at most 6s apart, continuous through both actions within 30s",
        "independent contact and packet facts",
    ),
    "late_wave": Rule(
        (
            (
                "unit_channel",
                "camp_geometry",
                "continuous_20s",
                "wave",
                "visits",
                "clear",
                "money",
                "event_clocks",
                "complete_log",
            ),
        ),
        "site visit and subsequent cohort",
        "at least two wave observations over clear and confirmation within 20s",
        "contact and income only, missed wave unknown",
    ),
    "tower": Rule(
        (("adjacent", "tower", "sightings"),),
        "enemy tower and two last-seen enemy heroes",
        "last seen at least 10s ago, up to 4s forward motion",
        "movement without attributing pressure",
    ),
    "support": Rule(
        (("adjacent", "tower", "support"),),
        "observed ally, allied presence and enemy tower",
        "departure in preceding 12s, up to 4s forward motion",
        "ally visibility only",
    ),
    "no_replacement": Rule(
        (("unit_channel", "continuous_20s", "wave", "money", "event_clocks", "complete_log"),),
        "departure and own lane and neutral income",
        "departure before 20s and both totals through 20s",
        "no inference of zero from missing receipts",
    ),
    "low_creep": Rule(
        (("focus", "continuous_8s", "last_hits_8s", "money", "event_clocks", "complete_log"),),
        "visible focused creep and own hero",
        "current health, 8s last hits and lane income",
        "weaker last-hit and receipt check only",
    ),
    "changed": Rule(
        (("unit_channel", "wave", "camp_seen", "sightings"),),
        "starting cohort, camp and later visible enemy",
        "contact at origin, new sighting in following action up to 30s",
        "individual visible observations only",
    ),
    "movement": Rule(
        (
            ("unit_channel", "wave"),
            ("camp_geometry", "visits", "attack", "event_clocks"),
            ("unit_channel", "wave", "other_area"),
        ),
        "departing wave, individual visit or other cohort",
        "observed action and subsequent movement up to 30s",
        "position changes only, no inferred intent",
    ),
}
COMMON = ("selected_entity", "located")


def paths(rule):
    return tuple(COMMON + required for required in rule.paths)


def material(kind, present):
    """Which registered *full* alternatives are observed on a single start?"""
    return tuple(i for i, path in enumerate(paths(RULES[kind])) if present.issuperset(path))


def record(counts, available):
    """Count intersections on the same player-second, never minima of marginal rates."""
    if available.keys() != BOUND.keys() or any(type(v) is not bool for v in available.values()):
        raise ValueError("Unregistered evidence binding")
    present = {k for k, v in available.items() if v}
    counts["combinations"][frozenset(present)] += 1
    counts["bindings"].update(present)
    for kind, rule in RULES.items():
        alternatives = paths(rule)
        counts["partial"][kind] += any(
            all(k in present for k in path if k in BOUND) for path in alternatives
        )
        counts["assessable"][kind] += bool(material(kind, present))


def verify(counts, scheduled):
    """Reconcile anonymous joint availability before discarding the histogram."""
    combinations = counts["combinations"]
    if sum(combinations.values()) != scheduled or any(
        type(keys) is not frozenset or not keys <= BOUND.keys() for keys in combinations
    ):
        raise ValueError("Unexpected evidence combinations")

    def covered(alternatives):
        return sum(
            n for keys, n in combinations.items() if any(needed <= keys for needed in alternatives)
        )

    for k in BOUND:
        if counts["bindings"][k] != covered(({k},)):
            raise ValueError("Bound evidence count differs from the observed combinations")
    for kind, rule in RULES.items():
        full = [set(p) for p in paths(rule)]
        partial = [p & BOUND.keys() for p in full]
        if counts["assessable"][kind] != covered(full) or counts["partial"][kind] != covered(
            partial
        ):
            raise ValueError("Rule count differs from the observed evidence combinations")


def matrix():
    keys = [k for fields in GROUPS.values() for k in fields]
    used = {key for rule in RULES.values() for path in paths(rule) for key in path}
    if RULES.keys() != set(CUE_KINDS) or len(keys) != len(set(keys)) or used != set(keys):
        raise ValueError("Incomplete rule or evidence inventory")
    return dict(
        observer="selected hero and observer team, visible pre-update samples only",
        identity="same player, index and serial per entity. Names alone cannot identify a unit",
        clocks="game second, replay and net ticks. Separate occurrence, reception and knowledge",
        bindings=GROUPS,
        rules={
            k: dict(
                alternatives=paths(r),
                entities=r.subjects,
                interval=r.interval,
                fallback=r.fallback,
                regression=f"tests/test_decision_inventory.py::test_rule_evidence[{k}]",
            )
            for k, r in RULES.items()
        },
    )
