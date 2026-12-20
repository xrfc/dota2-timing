"""Expand hand-authored exercises into raw orders and independently timed facts.

Offsets below are from the chapter anchor. The two adjacent starts consume the
same records, including the same source ordinal and absolute confirmation tick.
There are no primary answers, predictions, or selected clips here.
"""

from dota_items.contracts.decision_match import CUTS, Event, clock, cohort

_ALLY = (200, 3)
_FOE = (210, 5)
_CAMP = (421, 9)


class _Stream:
    def __init__(self, start, state, base):
        self.start = start
        self.state = state
        self.group = cohort(start.index)
        self.base = base
        self.focus = tuple(state["target"] or ())
        self.rows = []

    def at(self, seconds, step=0):
        return clock(self.start.anchor + seconds, step)

    def point(self, name):
        return tuple(self.state["sites"][name])

    def add(
        self,
        seconds,
        kind,
        site=None,
        *,
        target=None,
        value=None,
        xy=None,
        batch=None,
        step=0,
        known=None,
    ):
        t = self.at(seconds, step)
        if xy is None and site:
            xy = self.point(site)
        self.rows.append(
            Event(
                self.start.player,
                self.start.index,
                self.base + len(self.rows),
                self.state["life"],
                kind,
                t,
                t,
                known or t,
                target=target,
                site=site,
                xy=xy,
                value=value,
                batch=self.group if batch is None else batch,
            )
        )

    def seal(self):
        for t in sorted(CUTS):
            if not any(
                e.occurred <= self.at(t) and (e.kind == "gap" or e.known > self.at(t))
                for e in self.rows
            ):
                self.add(t, "close")


def instructions(start, state, action):
    b = _Stream(start, state, 1)
    if action == "-":
        return ()
    if start.topic == "opening":
        b.add(2, "move", action)
    elif start.topic == "hit":
        if action == "cover":
            b.add(1, "cast", "lane", target=_ALLY, value=45, step=5)
        b.add(2, "attack", "front", target=b.focus)
    elif start.topic == "wave":
        if action == "pull":
            b.add(2, "move", "camp")
        else:
            b.add(2, "hold", "lane")
    elif start.topic == "support":
        b.add(2, "walk" if action == "walk" else "teleport", "support", target=b.focus)
        if action == "retry":
            b.add(6, "teleport", "support", target=b.focus)
    elif start.topic == "exit":
        b.add(1, "move", "camp", batch=9, step=1)
        b.add(6, "attack", "camp", target=_CAMP, batch=9, step=3)
    elif action == "home":
        b.add(2, "guard", "home")
    elif action == "push":
        b.add(2, "push", "high", target=b.focus)
    else:
        b.add(2, "withdraw", "retreat")
    return tuple(b.rows)


def _meeting(b, action, event):
    first = b.start.topic == "opening"
    group = b.group + int(not first)
    if action == "pull":
        for index in (301, 302):
            member = (index, b.group)
            b.add(3, "pulling", "lane", target=member)
            b.add(6, "pulling", "camp", target=member)
        b.add(7, "neutral", "camp", target=(411, b.group))
        b.add(7, "engaged", "camp", target=(301, b.group), value=21)
    at, x, distance = event
    sign = 1 if b.start.player.observer_team == 2 else -1
    y = b.point("lane")[1]
    b.add(at, "join", "lane", batch=group, target=(301, group), xy=(sign * (x - 91), y))
    b.add(
        at, "opposing", "lane", batch=group, target=(311 if first else 318, group), xy=(sign * x, y)
    )
    if distance is not None:
        b.add(
            at,
            "station" if first else "position",
            "lane",
            batch=group,
            xy=(sign * (x - distance), y),
        )


def _projectile(b, event):
    number = 730
    b.add(3, "launch", "front", target=b.focus, value=number, step=5)
    if event == "gap":
        b.add(4, "gap", value=1)
        return
    impact = 7 if event == "late" else 4
    b.add(impact, "impact", "front", target=b.focus, value=number, step=2)
    b.add(impact, "lethal", "front", target=b.focus, value=number, step=3)
    if event != "empty":
        confirmation = b.at(8, 3) if event == "late" else None
        b.add(impact, "payment", "lane", target=b.focus, value=43, step=5, known=confirmation)
    if event == "double":
        b.add(impact, "payment", "lane", target=b.focus, value=39, step=9)


def _support(b, action, event):
    kind, at = event
    if action in ("tp", "retry"):
        b.add(2, "channel", "support", target=b.focus, step=6)
    if kind == "cancel":
        b.add(at, "cancel", "support", target=b.focus)
        return
    if kind in ("retry", "cross"):
        b.add(4, "cancel", "support", target=b.focus)
        if kind == "retry":
            b.add(6, "channel", "support", target=b.focus, step=6)
    if kind == "leave":
        b.add(at - 2, "ally_left", "support", target=_ALLY)
    if kind == "end":
        b.add(at - 1, "objective_end", "objective", target=b.focus)
    b.add(at, "arrive", "support", target=b.focus)
    b.add(at + 1, "damage", "support", target=b.focus, value=87)


def _retreat(b, event):
    kind, at = event
    if kind == "escape":
        b.add(at, "escape", "retreat")
    elif kind == "defend":
        b.add(at, "defend", "home", target=(291, b.group), value=64)
    elif kind == "stop":
        b.add(at, "taken", "high", target=_FOE, value=107)
    else:
        b.add(3, "contact", "high", target=b.focus, value=131)
        if kind == "buyback":
            b.add(at, "buyback", "high", target=_FOE)
        else:
            b.add(at, "death")


def _farm(b, event):
    clear, wave, receipt = event
    lane, camp = b.point("lane"), b.point("camp")
    next_group = b.group + 1
    member = (371, next_group)
    cash = max(wave + 2, clear + 5)
    for t in range(1, cash + 1):
        if receipt == "gap" and t == clear + 1:
            b.add(t, "gap", value=0)
            return
        # Walk to the camp in four whole steps, stay through its clearance
        # and return in four more. Both views include the same turn.
        progress = min(4, t - 1, max(0, 4 + clear - t))
        xy = tuple(x + round((y - x) * progress / 4) for x, y in zip(lane, camp, strict=True))
        where = "lane" if progress == 0 else "camp" if progress == 4 else None
        b.add(t, "position", where, value=b.state["health"], xy=xy)
        if t <= clear and (t >= 5 or b.state["units"]):
            b.add(t, "neutral", "camp", target=_CAMP, value=340 if t < 7 else 93, batch=9)
        if t == clear:
            b.add(t, "damage", "camp", target=_CAMP, value=93, batch=9, step=2)
            b.add(t, "payment", "camp", target=_CAMP, value=35, batch=9, step=3)
            b.add(t, "clear", "camp", batch=9, step=4)
        if t >= wave:
            b.add(t, "next", "lane", target=member, value=80, batch=next_group)
    if receipt != "miss":
        b.add(cash, "payment", "lane", target=member, value=46, batch=next_group, step=4)
    if receipt == "double":
        b.add(cash, "payment", "lane", target=member, value=42, batch=next_group, step=6)


def outcomes(start, state, action, event):
    b = _Stream(start, state, 100)
    if event == "gap" and start.topic != "hit":
        b.add(2, "gap", value=0)
    elif isinstance(event, list) and event[0] == "gap":
        b.add(event[1], "gap", value=0)
    elif start.topic in ("opening", "wave"):
        _meeting(b, action, event)
    elif start.topic == "hit":
        if action == "-":
            b.add(2, "gap", value=0)
        else:
            _projectile(b, event)
    elif start.topic == "support":
        _support(b, action, event)
    elif start.topic == "exit":
        _farm(b, event)
    else:
        _retreat(b, event)
    b.seal()
    return tuple(b.rows)
