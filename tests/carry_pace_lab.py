"""Cached immutable classroom inputs and outputs. Always construct fresh mutation cases."""

from functools import cache

from dota_items.data import carry_pace as pace
from dota_items.workflow import carry_pace_examples as x


@cache
def exercise():
    return pace.review(*x.example())


def first(result=None):
    return (result or exercise())["teams"][0]["timeline"]


def row(t):
    return first()["rows"][t - 600]


def gap(left, right, clock="farm"):
    found = [
        s
        for s in first()["clocks"][clock]["spans"]
        if (s["start"] - 1, s["end"] - 1) == (left, right)
    ]
    assert len(found) == 1
    return found[0]


def world(args=None, name="fake-0"):
    _, f, e = args or x.example()
    return pace.carry_relay.observer(pace.Observations(f, e), f, e, name)
