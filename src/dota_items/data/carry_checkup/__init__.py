"""Lightweight post-match Position 1 (Carry) checkup rules and HTML renderer."""

from .report import render_batch_html, render_checkup_html
from .rules import (
    CHECKUP_SCHEMA,
    HERO_ARCHETYPES,
    checkup_match,
    summarize_checkups,
    synthetic_checkup_fixtures,
)

__all__ = [
    "CHECKUP_SCHEMA",
    "HERO_ARCHETYPES",
    "checkup_match",
    "render_batch_html",
    "render_checkup_html",
    "summarize_checkups",
    "synthetic_checkup_fixtures",
]
