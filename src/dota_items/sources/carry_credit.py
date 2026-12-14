"""Audit lane-creep deaths using entity-bound credit messages and independent team counters."""

from collections import Counter, defaultdict

from .gem_capture_v3 import LANE_CREEPS
from .projectile_flights import entity_ref, field

# Entity deltas and UI events may be separated by a single replay sampling interval (15 Hz).
PACKET_TOLERANCE = 2
TEAM_CLASSES = {"CDOTA_DataRadiant": 2, "CDOTA_DataDire": 3}
COUNTERS = {"last_hit": "m_iLastHitCount", "deny": "m_iDenyCount"}


def _close(a, b):
    return abs(a - b) <= PACKET_TOLERANCE


def _identity(parser, index):
    em = parser.entity_manager
    entity = em.find(index) if em and type(index) is int and index >= 0 else None
    return entity if entity and entity.active else None


def _credited_player(parser, index):
    controller = _identity(parser, index)
    if not controller or controller.get_class_name() != "CDOTAPlayerController":
        return None
    handle = controller.get("m_hAssignedHero")
    hero = parser.entity_manager.find_by_handle(handle) if type(handle) is int else None
    if (
        not hero
        or not hero.active
        or not hero.get_class_name().startswith("CDOTA_Unit_Hero_")
        or hero.get("m_iTeamNum") not in (2, 3)
        or controller.get("m_iTeamNum") != hero.get("m_iTeamNum")
    ):
        return None
    return {"hero_id": entity_ref(hero), "hero_team": hero.get("m_iTeamNum")}


def _roster(resource, team, slot, em):
    if not resource or not resource.active:
        return None
    matches = []
    for i in range(30):
        idx = f"{i:04d}"
        if (
            resource.get(f"m_vecPlayerData.{idx}.m_iPlayerTeam") != team
            or resource.get(f"m_vecPlayerTeamData.{idx}.m_iTeamSlot") != slot
        ):
            continue
        h = resource.get(f"m_vecPlayerTeamData.{idx}.m_hSelectedHero")
        e = em.find_by_handle(h) if type(h) is int else None
        if (
            e
            and e.active
            and e.get_class_name().startswith("CDOTA_Unit_Hero_")
            and (e.get("m_iTeamNum") == team)
        ):
            matches.append(entity_ref(e))
    if len(matches) == 1:
        return matches[0]
    return None


class CreditTracker:
    """Parent dispatches overhead messages pre-delta and calls sample at packet end."""

    def __init__(self, parser):
        self.parser = parser
        self.resource = None
        self.teams = {}
        self.creeps = {}
        self.prev_values = {}
        self.last_live = {}
        self.seen_dead = set()
        self.deaths = []
        self.signals = []
        self.deltas = []
        self.event_counts = Counter()
        self.previous_tick = None
        parser._on_entity_filtered(
            self.on_entity, class_names=(*LANE_CREEPS, *TEAM_CLASSES, "CDOTA_PlayerResource")
        )
        for name in ("entity_killed", "last_hit"):
            parser.on_game_event(name, self.on_kill)

    def on_entity(self, entity, op):
        cls = entity.get_class_name()
        if cls == "CDOTA_PlayerResource":
            self.resource = entity
        elif cls in TEAM_CLASSES:
            self.teams[TEAM_CLASSES[cls]] = entity
        elif self.parser.capturing:
            ident = entity_ref(entity)
            if not entity.active:
                # Leaving the entity stream breaks the preceding live observation.
                self.last_live.pop(ident, None)
                self.creeps.pop(ident, None)
            else:
                self.creeps[ident] = entity

    def on_overhead(self, msg):
        kind = field(msg, "message_type")
        if not self.parser.capturing or kind not in (0, 1):
            return
        target = _identity(self.parser, field(msg, "target_entindex"))
        if not target or target.get_class_name() not in LANE_CREEPS:
            return
        deny = kind == 1
        receiver = field(msg, "source_player_entindex" if deny else "target_player_entindex")
        hero = _credited_player(self.parser, receiver)
        self.signals.append(
            {
                "target_id": entity_ref(target),
                "tick": self.parser.tick,
                "signal": "deny_alert" if deny else "gold_alert",
                "kind": "deny" if deny else "last_hit",
                "amount": field(msg, "value"),
                "target_team": target.get("m_iTeamNum"),
                "hero_id": hero["hero_id"] if hero else None,
                "hero_team": hero["hero_team"] if hero else None,
            }
        )

    def on_kill(self, msg):
        if not self.parser.capturing:
            return
        name = msg.schema.name
        self.event_counts[name] += 1
        idx, error = msg.get_int32("EntKilled" if name == "last_hit" else "entindex_killed")
        victim = _identity(self.parser, idx) if not error else None
        if not victim or victim.get_class_name() not in LANE_CREEPS:
            return
        actor = None
        if name == "entity_killed":
            idx, error = msg.get_int32("entindex_attacker")
            actor = _identity(self.parser, idx) if not error else None
        self.signals.append(
            dict(
                target_id=entity_ref(victim),
                tick=self.parser.tick,
                signal=name,
                attacker_id=entity_ref(actor) if actor else None,
                attacker_class=actor.get_class_name() if actor else None,
            )
        )

    def sample(self, tick, raw):
        if not self.parser.capturing:
            return
        for ident, e in self.creeps.items():
            hp, life = e.get("m_iHealth"), e.get("m_lifeState")
            if type(hp) is not int or type(life) is not int:
                continue
            if e.active and hp > 0 and life == 0:
                self.last_live[ident] = tick
            elif hp == 0 and life in (1, 2) and ident not in self.seen_dead:
                self.seen_dead.add(ident)
                self.deaths.append(
                    dict(
                        target_id=ident,
                        target_team=e.get("m_iTeamNum"),
                        death_tick=tick,
                        death_raw_tick=raw,
                        previous_alive_tick=self.last_live.get(ident),
                    )
                )
        self.creeps.clear()
        for team, e in self.teams.items():
            if not e.active:
                continue
            for slot in range(5):
                for kind, field_name in COUNTERS.items():
                    key = (entity_ref(e), slot, kind)
                    val = e.get(f"m_vecDataTeam.{slot:04d}.{field_name}")
                    old = self.prev_values.get(key)
                    if type(val) is int and type(old) is int and val != old:
                        hero = _roster(self.resource, team, slot, self.parser.entity_manager)
                        self.deltas.append(
                            dict(
                                tick=tick,
                                previous_tick=self.previous_tick,
                                team=team,
                                slot=slot,
                                kind=kind,
                                hero_id=hero,
                                before=old,
                                after=val,
                                delta=val - old,
                            )
                        )
                    self.prev_values[key] = val
        self.previous_tick = tick

    def finish(self):
        rows = adjudicate(self.deaths, self.signals, self.deltas)
        return dict(
            schema="carry-lane-creep-credit/1",
            deaths=rows,
            counter_changes=self.deltas,
            game_events=dict(self.event_counts),
            signal_counts=dict(Counter(s["signal"] for s in self.signals)),
            statuses=dict(Counter(r["status"] for r in rows)),
            reasons=dict(Counter(r["reason"] for r in rows)),
            unbound_signals=[s for s in self.signals if s["target_id"] not in self.seen_dead],
        )


def adjudicate(deaths, signals, deltas):
    """A confirmed player is the beneficiary. Actual killing damage can be from an owned unit."""
    targets = defaultdict(list)
    for s in signals:
        targets[s["target_id"]].append(s)
    counters = defaultdict(list)
    for i, d in enumerate(deltas):
        counters[d["hero_id"], d["kind"]].append((i, d))
    claims = defaultdict(set)
    # Reserve each counter once, including competing alerts whose death snapshot was unavailable.
    for s in signals:
        if s["signal"] not in ("deny_alert", "gold_alert") or not s["hero_id"]:
            continue
        for i, d in counters[s["hero_id"], s["kind"]]:
            if _close(s["tick"], d["tick"]):
                claims[i].add(s["target_id"])

    results = []
    for death in deaths:
        ident, tick = death["target_id"], death["death_tick"]
        observed = [s for s in targets[ident] if _close(s["tick"], tick)]
        alerts = [s for s in observed if s["signal"] in ("gold_alert", "deny_alert")]
        killers = [s for s in observed if s["signal"] == "entity_killed" and s["attacker_id"]]
        row = dict(
            **death,
            status="unknown",
            reason="no_bound_credit",
            hero_id=None,
            hero_team=None,
            slot=None,
            kind=None,
            credit_type="unresolved",
            signals=observed,
            counter_evidence=[],
        )
        results.append(row)
        if death["previous_alive_tick"] is None or death["target_team"] not in (2, 3):
            row["reason"] = "missing_living_anchor_or_team"
            continue
        if not alerts:
            if (
                killers
                and all(k["attacker_class"] == "CDOTA_BaseNPC_Tower" for k in killers)
                and (len({k["attacker_id"] for k in killers}) == 1)
            ):
                row.update(status="confirmed", reason="tower_kill_event", credit_type="tower")
            continue
        identities = {(s["hero_id"], s["hero_team"], s["kind"]) for s in alerts}
        if len(identities) != 1:
            row.update(status="conflict", reason="disagreeing_target_credit")
            continue
        hero, team, kind = identities.pop()
        if not hero or team not in (2, 3):
            row["reason"] = "unresolved_alert_controller"
            continue
        if (team == death["target_team"]) != (kind == "deny") or any(
            s["target_team"] != death["target_team"] for s in alerts
        ):
            row.update(status="conflict", reason="credit_team_mismatch")
            continue
        if killers and any(k["attacker_class"] == "CDOTA_BaseNPC_Tower" for k in killers):
            row.update(status="conflict", reason="tower_event_and_player_credit")
            continue
        if any(
            k["attacker_class"]
            and k["attacker_class"].startswith("CDOTA_Unit_Hero_")
            and k["attacker_id"] != hero
            for k in killers
        ):
            row.update(status="conflict", reason="different_hero_in_killing_event")
            continue
        if kind == "last_hit" and any(
            type(s["amount"]) is not int or s["amount"] <= 0 for s in alerts
        ):
            row["reason"] = "missing_positive_bounty"
            continue
        candidates = [
            (i, d)
            for i, d in counters[hero, kind]
            if _close(tick, d["tick"]) and any(_close(s["tick"], d["tick"]) for s in alerts)
        ]
        row["counter_evidence"] = [d for _, d in candidates]
        if len(candidates) != 1:
            row["reason"] = (
                "missing_counter_change" if not candidates else "multiple_counter_changes"
            )
            continue
        i, d = candidates[0]
        if d["delta"] != 1 or claims[i] != {ident}:
            row["reason"] = "nonunique_counter_increment"
            continue
        if (
            d["previous_tick"] is None
            or not 0 <= d["tick"] - d["previous_tick"] <= PACKET_TOLERANCE
        ):
            row["reason"] = "counter_observation_gap"
            continue
        if d["team"] != team:
            row.update(status="conflict", reason="counter_team_mismatch")
            continue
        row.update(
            status="confirmed",
            reason="entity_alert_and_player_counter",
            hero_id=hero,
            hero_team=team,
            slot=d["slot"],
            kind=kind,
            credit_type="player",
        )
    return results
