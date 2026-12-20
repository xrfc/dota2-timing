"""Only classroom inputs. Use fresh frames for every counterfactual."""

from functools import cache

from dota_items.data import carry_recovery as recovery
from dota_items.data.carry_recovery_choice import compare
from dota_items.data.carry_recovery_options import freeze
from dota_items.workflow import carry_pace_examples as old
from dota_items.workflow import carry_recovery_examples as x


def world(args):
    _, f, e = args
    return recovery.observer(recovery.Observations(f, e), f, e, "fake-0")


@cache
def sample(prior=False):
    args = old.example() if prior else x.example()
    pace, report = recovery.with_pace(*args)
    cases = {c["at"]: c for c in report["teams"][0]["cases"]}
    return world(args), pace["teams"][0]["timeline"], report, cases


def case(at, prior=False):
    return sample(prior)[3][at]


def pause(at, elapsed=6):
    return case(at)["pauses"][elapsed - 1]


def decide(args, s, elapsed=6):
    w = world(args)
    v, _ = freeze(w, s, s + elapsed)
    return dict(view=v, choice=compare(v))


def rerun(args):
    h, f, e = args
    e.sort(key=lambda r: r["tick"])
    return {c["at"]: c for c in recovery.review(h, f, e)["teams"][0]["cases"]}


def counters(args):
    _, f, e = args
    paid = dict(creep=0, neutral=0)
    for t, b in f.items():
        b["heroes"]["fake-0"]["counters"].update(paid)
        for a in e:
            if a["t"] == t and a["log_type"] == "GOLD" and a["gold_reason"] in (13, 14):
                paid["creep" if a["gold_reason"] == 13 else "neutral"] += a["value"]


def unit(t, frames, team=3):
    return next(u for u in frames[t]["units"] if u["team"] == team)


def actor(t, frames):
    return frames[t]["heroes"]["fake-0"]
