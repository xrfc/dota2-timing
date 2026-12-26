"""Lightweight post-match Position 1 (Carry) checkup rules, F2 selector, and HTML renderer."""

from .evaluation import (
    EVALUATION_SCHEMA,
    enrich_classified_record,
    evaluate_at_k,
    evaluate_casebook_selector,
)
from .report import render_batch_html, render_checkup_html
from .rules import (
    ARCHETYPE_LABELS,
    CHECKUP_SCHEMA,
    HERO_ARCHETYPES,
    checkup_match,
    summarize_checkups,
    synthetic_checkup_fixtures,
)
from .selector import (
    CATEGORY_LABELS,
    FROZEN_CONFIG,
    SELECTOR_SCHEMA,
    SLICE_SCHEMA,
    classify_casebook_mistake,
    extract_casebook_pre_signals,
    score_pre_decision_risk,
    select_casebook_mistakes,
    select_replay_decision_slices,
)

__all__ = [
    "ARCHETYPE_LABELS",
    "CATEGORY_LABELS",
    "CHECKUP_SCHEMA",
    "EVALUATION_SCHEMA",
    "FROZEN_CONFIG",
    "HERO_ARCHETYPES",
    "SELECTOR_SCHEMA",
    "SLICE_SCHEMA",
    "checkup_match",
    "classify_casebook_mistake",
    "enrich_classified_record",
    "evaluate_at_k",
    "evaluate_casebook_selector",
    "extract_casebook_pre_signals",
    "render_batch_html",
    "render_checkup_html",
    "score_pre_decision_risk",
    "select_casebook_mistakes",
    "select_replay_decision_slices",
    "summarize_checkups",
    "synthetic_checkup_fixtures",
]
