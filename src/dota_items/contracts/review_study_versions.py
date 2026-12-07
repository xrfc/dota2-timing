"""Versioned review specifications for engineering checks, without I/O or training.

The existing v1 protocol remains exact.  The new descriptor records the pending
candidate design; it grants neither real fitting nor independent evaluation.
"""

import hashlib
import json
from dataclasses import asdict, dataclass

from dota_items.contracts.review_study import SEED, TASK_NAMES, experiment_spec, fold_for, task_spec

LEGACY_SCHEMA = "review-study-742a/1"
ENGINEERING_SCHEMA = "review-study-engineering/2"
INNER_SPLIT = "review-742a-calibration-inner-v1"
CANDIDATE_NAMES = ("mean", "tree", "sequence", "two_stage_tree", "calibrated_sequence")


def canonical_bytes(value):
    """Use the existing persistent v1 protocol's canonical JSON representation."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False, indent=2).encode()


def protocol_digest(value):
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def require_digest(value, name="digest"):
    if (
        type(value) is not str
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise ValueError(f"{name} must be a lowercase SHA-256 digest")
    return value


@dataclass(frozen=True, slots=True)
class ComponentSpec:
    role: str
    family: str
    max_iter: int

    def __post_init__(self):
        if self.role not in ("base", "nonzero", "positive", "calibration"):
            raise ValueError("Unregistered component role")
        if self.family not in (
            "mean",
            "tree_classifier",
            "tree_regressor",
            "sequence",
            "sigmoid",
        ):
            raise ValueError("Unregistered component family")
        if type(self.max_iter) is not int or self.max_iter < 0:
            raise ValueError("Invalid component iteration budget")


@dataclass(frozen=True, slots=True)
class CandidateSpec:
    name: str
    task_name: str
    components: tuple[ComponentSpec, ...]
    inner_folds: int
    requires_raw_scores: bool
    status: str = "engineering-only"

    def __post_init__(self):
        if self.name not in CANDIDATE_NAMES or self.task_name not in TASK_NAMES:
            raise ValueError("Unregistered candidate or task")
        if type(self.components) is not tuple or not self.components:
            raise ValueError("Candidate requires an immutable component tuple")
        if any(type(component) is not ComponentSpec for component in self.components):
            raise ValueError("Candidate requires component specifications")
        if type(self.inner_folds) is not int or self.inner_folds not in (0, 3):
            raise ValueError("Only the fixed three-fold calibration plan is supported")
        if type(self.requires_raw_scores) is not bool or self.status != "engineering-only":
            raise ValueError("Candidate specifications do not grant research authorization")


def candidate_spec(name, task_name):
    task = task_spec(task_name)
    if name == "mean":
        components = (ComponentSpec("base", "mean", 0),)
    elif name == "tree":
        family = "tree_regressor" if task.kind == "income" else "tree_classifier"
        components = (ComponentSpec("base", family, 100),)
    elif name == "sequence":
        components = (ComponentSpec("base", "sequence", 1000),)
    elif name == "two_stage_tree" and task_name == "income_neutral_30":
        components = (
            ComponentSpec("nonzero", "tree_classifier", 100),
            ComponentSpec("positive", "tree_regressor", 100),
        )
    elif name == "calibrated_sequence" and task_name == "risk_death_30":
        components = (
            ComponentSpec("base", "sequence", 1000),
            ComponentSpec("calibration", "sigmoid", 1000),
        )
    else:
        raise ValueError("Candidate is not registered for this task")
    calibrated = name == "calibrated_sequence"
    return CandidateSpec(name, task_name, components, 3 if calibrated else 0, calibrated)


def validate_candidate_spec(value):
    if type(value) is not CandidateSpec or value != candidate_spec(value.name, value.task_name):
        raise ValueError("Candidate differs from its fixed engineering specification")
    return value


def calibration_inner_fold(match):
    if type(match) is not int or match <= 0:
        raise ValueError("Match must be a positive integer")
    value = hashlib.sha256(f"{INNER_SPLIT}:{match}".encode()).digest()
    return int.from_bytes(value, "big") % 3


def fit_seed(*, outer_fold=None, inner_fold=None):
    if outer_fold is not None and (type(outer_fold) is not int or not 0 <= outer_fold < 5):
        raise ValueError("Invalid outer fold")
    if inner_fold is not None and (type(inner_fold) is not int or not 0 <= inner_fold < 3):
        raise ValueError("Invalid inner fold")
    if inner_fold is None:
        return SEED if outer_fold is None else SEED + outer_fold
    return SEED + 20 + inner_fold if outer_fold is None else SEED + 5 + 3 * outer_fold + inner_fold


def fit_counts(spec, *, final=False):
    """Count fixed fitting operations, not attempts or a grant to run them."""
    validate_candidate_spec(spec)
    if type(final) is not bool:
        raise ValueError("final must be boolean")
    repetitions = 1 if final else 5
    if spec.name == "calibrated_sequence":
        return {"sequence": 4 * repetitions, "sigmoid": repetitions}
    counts = {}
    for component in spec.components:
        counts[component.family] = counts.get(component.family, 0) + repetitions
    return counts


def _matches(values):
    matches = tuple(values)
    if not matches or any(type(match) is not int or match <= 0 for match in matches):
        raise ValueError("Expected nonempty positive match identities")
    if len(set(matches)) != len(matches):
        raise ValueError("Duplicate match identity in split plan")
    return tuple(sorted(matches))


def training_plan(spec, matches, *, final=False):
    """Describe grouped fits without reading labels or invoking a learner.

    The caller validates data provenance and task support separately.  Every
    component learns preprocessing only from its listed training matches.
    """
    validate_candidate_spec(spec)
    if type(final) is not bool:
        raise ValueError("final must be boolean")
    matches = _matches(matches)
    folds = []
    for outer in (None,) if final else range(5):
        train = matches if outer is None else tuple(m for m in matches if fold_for(m) != outer)
        validation = () if outer is None else tuple(m for m in matches if fold_for(m) == outer)
        inner = []
        if spec.inner_folds:
            for index in range(spec.inner_folds):
                inner.append(
                    {
                        "fold": index,
                        "train_matches": [m for m in train if calibration_inner_fold(m) != index],
                        "score_matches": [m for m in train if calibration_inner_fold(m) == index],
                        "seed": fit_seed(outer_fold=outer, inner_fold=index),
                    }
                )
        folds.append(
            {
                "outer_fold": outer,
                "train_matches": list(train),
                "validation_matches": list(validation),
                "inner_folds": inner,
                "base_seed": fit_seed(outer_fold=outer),
            }
        )
    return {
        "schema": "review-study-fit-plan/1",
        "status": "engineering-only",
        "candidate": asdict(spec),
        "final": final,
        "fit_counts": fit_counts(spec, final=final),
        "folds": folds,
    }


def protocol_spec(version=ENGINEERING_SCHEMA):
    if version == LEGACY_SCHEMA:
        return experiment_spec()
    if version != ENGINEERING_SCHEMA:
        raise ValueError("Unknown review protocol version")
    specifications = []
    for task_name in TASK_NAMES:
        for name in CANDIDATE_NAMES:
            try:
                specifications.append(asdict(candidate_spec(name, task_name)))
            except ValueError:
                continue
    return {
        "schema": ENGINEERING_SCHEMA,
        "status": "engineering-only",
        "real_training_allowed": False,
        "independent_evaluation_allowed": False,
        "reference_protocol": experiment_spec(),
        "candidates": specifications,
        "new_candidate_budget": {"income_neutral_30": 1, "risk_death_30": 1},
        "candidate_execution": {
            "two_stage_tree": {
                "task": "income_neutral_30",
                "classifier_loss": "log_loss",
                "regressor_loss": "squared_error",
                "occurrence_target": "known_target > 0",
                "positive_pool": "known_target > 0",
                "output": "p * max(positive_prediction, 0)",
                "probability_threshold": None,
                "condition_on_action": "both_components",
                "sample_weight": "equal_per_case_within_component",
                "minimum_positive_cases": 40,
                "both_routes_require_positive_cases": True,
                "occurrence_requires_both_classes": True,
                "constant_fallback_allowed": False,
            },
            "calibrated_sequence": {
                "task": "risk_death_30",
                "raw_score": "sequence_logit",
                "output": "expit(a * raw_score + b)",
                "loss": "binary_cross_entropy",
                "sample_weight": "equal_per_case",
                "class_weight": None,
                "optimizer": "L-BFGS-B",
                "max_iter": 1000,
                "ftol": 1e-8,
                "initial_parameters": {"a": 1.0, "b": 0.0},
                "l2_regularization": 0.0,
                "base_sequence_l2_regularization": 0.01,
                "each_training_pool_requires_both_classes": True,
                "inner_oof_requires_complete_known_case_coverage": True,
                "reuse_global_oof_allowed": False,
                "successful_optimization_required": True,
            },
        },
        "candidate_failure": {
            "missing_targets": "exclude_from_fit; never_impute",
            "preprocessing_scope": "component_training_pool_only",
            "observed_training_features_required": True,
            "empty_validation_fold": "entire_candidate_ineligible",
            "component_failure": "entire_candidate_ineligible; retain_all_denominators",
            "automatic_retries": 0,
            "additional_candidate_search_allowed": False,
        },
        "calibration_split": {"id": INNER_SPLIT, "unit": "match", "folds": 3},
        "seed_rules": {
            "base": "191 + outer_fold; final: 191",
            "inner": "191 + 5 + 3 * outer_fold + inner_fold; final: 191 + 20 + inner_fold",
        },
    }


def resolve_protocol(value, *, expected_sha256):
    """Resolve only an exact known description, never a permissive schema match."""
    require_digest(expected_sha256, "expected protocol digest")
    if type(value) is not dict or type(value.get("schema")) is not str:
        raise ValueError("Expected a versioned review protocol object")
    expected = protocol_spec(value["schema"])
    if (
        canonical_bytes(value) != canonical_bytes(expected)
        or protocol_digest(value) != expected_sha256
    ):
        raise ValueError("Protocol differs from the exact registered description")
    return value["schema"]
