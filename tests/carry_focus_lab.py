"""Independent classroom observations. No test can discover a replay."""

from functools import cache

from dota_items.data.carry_focus import review
from dota_items.data.carry_recovery import with_pace
from dota_items.workflow import (
    carry_defense_examples,
    carry_exit_examples,
    carry_pace_examples,
    carry_recovery_examples,
    carry_relay_examples,
    carry_response_examples,
    carry_routes_examples,
)

SOURCES = {
    "pace": carry_pace_examples,
    "recovery": carry_recovery_examples,
    "response": carry_response_examples,
    "exit": carry_exit_examples,
    "routes": carry_routes_examples,
    "relay": carry_relay_examples,
    "defense": carry_defense_examples,
}


@cache
def pair(group="pace"):
    return with_pace(*SOURCES[group].example())


@cache
def result(group="pace"):
    return review(*pair(group))


def team(group="pace"):
    return result(group)["teams"][0]["report"]


def classroom():
    return {k: result(k) for k in ("pace", "recovery")}


def choice(at, group="pace"):
    return next(c for c in team(group)["picks"] if c["question"]["at"] == at)
