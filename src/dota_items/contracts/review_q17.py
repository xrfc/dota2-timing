"""Authority for the single approved Q17 protocol, independent of run directories."""

import hashlib
import json

from dota_items.contracts.review_study_versions import candidate_spec, fit_seed

SCHEMA = "review-study-q17/1"
PROTOCOL_SHA256 = "e215c68e248b506c6a39b38e715275a3da0877874c18094878070e74c78f5572"


def approved_protocol(contents):
    if hashlib.sha256(contents).hexdigest() != PROTOCOL_SHA256:
        raise ValueError("Q17 protocol differs from the approved preregistration")
    return json.loads(contents)


def fit_slots(spec, fold):
    """Only these unique (role, seed) pairs can consume attempts in this step."""
    if spec not in (
        candidate_spec("two_stage_tree", "income_neutral_30"),
        candidate_spec("calibrated_sequence", "risk_death_30"),
    ):
        raise ValueError("Unapproved Q17 candidate")
    base = fit_seed(outer_fold=fold)
    slots = [(c.role, base) for c in spec.components]
    if spec.requires_raw_scores:
        slots.extend(("base", fit_seed(outer_fold=fold, inner_fold=j)) for j in range(3))
    return set(slots)
