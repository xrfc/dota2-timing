"""Reusable constructed observations. Treat the cached objects as read-only."""

from functools import cache

from dota_items.data import carry_defense as r
from dota_items.workflow import carry_defense_examples as x


def world(f, e):
    return r.relay.observer(r.Observations(f, e), f, e, "fake-0")


@cache
def sample():
    h, f, e = x.example()
    before = r.relay.review(h, f, e)
    projection = r.from_relay(before, h, f, e)
    return world(f, e), before, projection, {c["at"]: c for c in projection["teams"][0]["cases"]}


def pause(t, n=0):
    return sample()[-1][t]["pauses"][n]


def view(t, n=0):
    return pause(t, n)["view"]


def actual(t):
    return sample()[-1][t]["actual"]
