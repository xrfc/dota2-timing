"""Separate B5 research tasks; standard-library contracts, never training admission."""

import hashlib
import math
from dataclasses import asdict, dataclass

SCHEMA = "b5-farm-risk-experiment/1"
ACTIONS = ("stay_lane", "move_to_jungle")
STATIC_FEATURES = (
    "time",
    "front_distance",
    "visible_creeps",
    "hp_fraction",
    "mana",
    "ready_saves",
    "recent_damage",
)
SEQUENCE_FEATURES = (
    "visible_enemies",
    "nearest_visible_enemy",
    "nearest_ally",
    "missing_10s",
    "self_x",
    "self_y",
    "wave_front_distance",
)
HISTORY_OFFSETS = (-10, -5, 0)


@dataclass(frozen=True)
class Task:
    name: str
    kind: str
    target: str
    horizon: int | None
    condition_on_action: bool


_TASKS = (
    Task("behavior_route", "behavior", "move_to_jungle", None, False),
    *(
        Task(f"income_{kind}_{n}", "income", f"{kind}_{n}", n, True)
        for n in (30, 20)
        for kind in ("creep", "neutral")
    ),
    *(Task(f"risk_death_{n}", "risk", f"death_{n}", n, False) for n in (30, 20)),
)
TASK_NAMES = tuple(task.name for task in _TASKS)


def task_spec(name):
    if type(name) is not str or name not in TASK_NAMES:
        raise ValueError("unregistered B5 experiment task")
    return next(task for task in _TASKS if task.name == name)


def fold_for(match):
    if type(match) is not int or match <= 0:
        raise ValueError("match must be a positive integer")
    return int.from_bytes(hashlib.sha256(f"lane-study-v1:{match}".encode()).digest(), "big") % 5


@dataclass(frozen=True)
class CaseKey:
    match: int
    hero: str
    t: int

    def __post_init__(self):
        fold_for(self.match)
        if type(self.hero) is not str or not self.hero.strip():
            raise ValueError("hero must be nonempty")
        if type(self.t) is not int or self.t < 0:
            raise ValueError("decision time must be a nonnegative integer")


@dataclass(frozen=True)
class Example:
    key: CaseKey
    fold: int
    static: tuple
    sequence: tuple
    target: float | None
    action: str | None = None


def _feature(value):
    if value is not None and (type(value) not in (int, float) or not math.isfinite(value)):
        raise ValueError("features must be finite numbers or explicit None")


def validate_example(example, task):
    if type(task) is not Task or task != task_spec(task.name):
        raise ValueError("task differs from registered semantics")
    if not isinstance(example, Example) or type(example.key) is not CaseKey:
        raise ValueError("expected a keyed B5 Example")
    if type(example.fold) is not int or example.fold != fold_for(example.key.match):
        raise ValueError("match fold differs from the frozen development rule")
    if len(example.static) != 7 or len(example.sequence) != 3:
        raise ValueError("expected seven static features and three historical frames")
    for value in example.static:
        _feature(value)
    for frame in example.sequence:
        if len(frame) != 7:
            raise ValueError("each historical frame requires seven features")
        for value in frame:
            _feature(value)
    value = example.target
    if value is not None:
        if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            raise ValueError("target must be nonnegative finite numeric or None")
        if task.kind in ("behavior", "risk") and value not in (0, 1):
            raise ValueError("binary task requires 0, 1 or None")
        if task.condition_on_action and example.action not in ACTIONS:
            raise ValueError("conditional income target requires a recognized route")
    # Risk and behavior never inspect an observed-action field.
    return example


def experiment_spec():
    """Reviewable protocol: unresolved admission criteria cannot silently become defaults."""
    return {
        "schema": SCHEMA,
        "population": "u191-development-wave-1169-matches-15005-opportunities",
        "split": {"id": "lane-study-v1", "folds": 5, "unit": "match"},
        "history_offsets": list(HISTORY_OFFSETS),
        "static_features": list(STATIC_FEATURES),
        "sequence_features": list(SEQUENCE_FEATURES),
        "actions": list(ACTIONS),
        "unknown_action": "retain_population; exclude_behavior_and_conditional_income_only",
        "tasks": [asdict(task) for task in _TASKS],
        "income": "classified_counter_increment_from_t; creep_includes_enemy_summons",
        "risk": "death_event_in_(t,t+horizon]; independent_of_observed_route",
        "incomplete_windows": "missing_target; never_impute_survival_or_zero_income",
        "models": ["mean", "tree", "sequence"],
        "seed": 191,
        "max_iter": 100,
        "promotion": {
            "status": "not_registered",
            "minimum_effect": None,
            "allowed_regression": None,
            "independent_evaluation": None,
        },
        "runtime_verified": False,
        "recommendation_available": False,
    }
