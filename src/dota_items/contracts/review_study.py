"""Registered 7.42a research protocol; standard-library, no data or fitting I/O."""

import hashlib
import math
from dataclasses import asdict, dataclass

SCHEMA = "review-study-742a/1"
PATCH = "7.42a"
SEED = 191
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
PRIMARY_TASKS = ("income_creep_30", "income_neutral_30", "risk_death_30")
LIMITS = {
    "development_matches": 140,
    "evaluation_matches": 60,
    "pilot_matches": 30,
    "download_attempts": 300,
    "metadata_requests": 600,
    "candidate_pages": 60,
    "download_bytes": 20 * 1024**3,
    "derived_bytes": 60 * 1024**3,
}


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
        raise ValueError("Unregistered 7.42a review task")
    return next(task for task in _TASKS if task.name == name)


def _match(match):
    if type(match) is not int or match <= 0:
        raise ValueError("Match must be a positive integer")
    return match


def partition_for(match):
    """Allocate before observing replay contents; quotas never change assignment."""
    digest = hashlib.sha256(f"review-742a-partition-v1:{_match(match)}".encode()).digest()
    return "development" if int.from_bytes(digest, "big") % 10 < 7 else "evaluation"


def fold_for(match):
    digest = hashlib.sha256(f"review-742a-fold-v1:{_match(match)}".encode()).digest()
    return int.from_bytes(digest, "big") % 5


@dataclass(frozen=True)
class CaseKey:
    match: int
    hero: str
    t: int

    def __post_init__(self):
        _match(self.match)
        if type(self.hero) is not str or not self.hero.strip():
            raise ValueError("Hero must be nonempty")
        if type(self.t) is not int or self.t < 0:
            raise ValueError("Decision time must be a nonnegative integer")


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
        raise ValueError("Features must be finite numbers or explicit None")


def validate_example(example, task):
    if type(task) is not Task or task != task_spec(task.name):
        raise ValueError("Task differs from registered semantics")
    if type(example) is not Example or type(example.key) is not CaseKey:
        raise ValueError("Expected a keyed review Example")
    if type(example.fold) is not int or example.fold != fold_for(example.key.match):
        raise ValueError("Match fold differs from the registered development rule")
    if len(example.static) != 7 or len(example.sequence) != 3:
        raise ValueError("Expected seven static features and three historical frames")
    for value in example.static:
        _feature(value)
    for frame in example.sequence:
        if len(frame) != 7:
            raise ValueError("Each historical frame requires seven features")
        for value in frame:
            _feature(value)
    value = example.target
    if value is not None:
        if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            raise ValueError("Target must be nonnegative finite numeric or None")
        if task.kind in ("behavior", "risk") and value not in (0, 1):
            raise ValueError("Binary task requires 0, 1 or None")
        if task.condition_on_action and example.action not in ACTIONS:
            raise ValueError("Conditional income target requires a recognized route")
    return example


def experiment_spec():
    return {
        "schema": SCHEMA,
        "patch": PATCH,
        "population": {
            "min_avg_rank_tier": 70,
            "game_mode": 22,
            "lobby_type": 7,
            "min_duration_seconds": 900,
            "position": 1,
        },
        "partition": {
            "id": "review-742a-partition-v1",
            "unit": "match",
            "development_buckets": list(range(7)),
            "modulus": 10,
        },
        "split": {"id": "review-742a-fold-v1", "folds": 5, "unit": "match"},
        "limits": dict(LIMITS),
        "history_offsets": list(HISTORY_OFFSETS),
        "static_features": list(STATIC_FEATURES),
        "sequence_features": list(SEQUENCE_FEATURES),
        "actions": list(ACTIONS),
        "tasks": [asdict(task) for task in _TASKS],
        "primary_tasks": list(PRIMARY_TASKS),
        "income": "classified_counter_increment_from_t; creep_includes_enemy_summons",
        "risk": "death_event_in_(t,t+horizon]; independent_of_observed_route",
        "unknown": "retain_population; missing_targets_never_imputed",
        "models": ["mean", "tree", "sequence"],
        "seed": SEED,
        "tree": {
            "max_iter": 100,
            "max_leaf_nodes": 15,
            "min_samples_leaf": 20,
            "learning_rate": 0.1,
            "early_stopping": False,
        },
        "sequence": {
            "filters": 8,
            "width": 2,
            "max_iter": 1000,
            "ftol": 1e-8,
            "optimizer": "L-BFGS-B",
            "successful_optimization_required": True,
        },
        "promotion": {
            "minimum_relative_improvement": 0.05,
            "match_bootstrap_replicates": 5000,
            "family_alpha": 0.05,
            "primary_comparisons": 3,
            "paired_delta": "candidate_minus_baseline; upper_one_sided_bound_below_zero",
            "secondary_regression_allowed": 0.0,
            "calibration_edges": [0, 0.2, 0.4, 0.6, 0.8, 1],
            "minimum_matches": 20,
            "minimum_deaths": 30,
            "minimum_death_matches": 10,
            "minimum_examples_per_route": 20,
            "minimum_matches_per_route": 5,
        },
        "evaluation": {
            "uses": 1,
            "candidate_selection": "development_only",
            "same_valid_examples": True,
            "match_equal_weight": True,
        },
        "historical_holdout_reuse": False,
        "retain_compressed_demo": True,
        "cross_patch_training": False,
    }
