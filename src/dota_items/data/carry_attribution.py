"""One-sided, log-corroborated damage evidence for ranged launches (study 005).

A separately recorded amount is eligible only on a surviving target, never as a corrected
raw event or a physical hit. Attribution is resolved before any travel-time scoring.
"""

from collections import Counter, defaultdict

from . import carry_contact as strict


def _entity(handle):
    if type(handle) is not int or not 0 < handle < 0xFFFFFF:
        return None
    return f"{handle & 0x3FFF}-{handle >> 14}"


def _same_launch(launch, messages):
    if len(messages) != 1:
        return False
    [wire] = messages
    return (
        wire.get("is_attack") is True
        and wire.get("wire_launch_tick") == launch.get("wire_launch_tick")
        and type(launch.get("handle")) is int
        and type(wire.get("projectile_handle")) is int
        and wire["projectile_handle"] == launch["handle"]
        and type(wire.get("tick")) is int
        and type(wire.get("raw")) is int
        and wire["tick"] == launch["tick"]
        and wire["raw"] == launch["raw"]
        and _entity(wire.get("source_handle")) == launch["source_id"]
        and _entity(wire.get("target_handle")) == launch["target_id"]
    )


def _keys(shot, endpoint):
    return (
        ("alert", endpoint["witness_id"]),
        ("log", endpoint["combat_id"]),
        ("packet", shot["target_id"], endpoint["tick"]),
    )


def _index_matches(entity_id, index):
    if type(index) is not int or not isinstance(entity_id, str):
        return False
    ref, sep, serial = entity_id.partition("-")
    return bool(sep and serial.isdecimal() and ref == str(index) and 0 < index < 16384)


class _Evidence:
    def __init__(self, lane, native):
        self.interval = lane["interval_s"]
        self.packets = strict._Packets(lane["packets"])
        pairs, self.shared = strict._collect_events(native["events"], self.interval)
        self.witnesses = {e["event_id"]: (e, logs) for group in pairs.values() for e, logs in group}
        self.alerts = Counter()
        self.messages = defaultdict(list)
        for e in native["events"]:
            if e["kind"] == "native_launch" and type(e.get("launch_id")) is int:
                self.messages[e["launch_id"]].append(e)
            elif e["kind"] == "overhead" and e.get("alert_type") == 18:
                self.alerts[e.get("target_id"), e["tick"]] += 1

        self.launches = {}
        self.targets, self.unresolved = defaultdict(list), defaultdict(list)
        self.retired, self.dodged = defaultdict(list), defaultdict(list)
        for a in lane["attacks"]:
            if a["kind"] in ("projectile_reuse", "projectile_end"):
                self.retired[a["launch_id"]].append(a["tick"])
            elif a["kind"] == "projectile_dodge":
                self.dodged[a["target_id"]].append(a["tick"])
            elif a["kind"] == "projectile" and a["raw"] is not None:
                if type(a["launch_id"]) is not int or a["launch_id"] in self.launches:
                    raise ValueError("Repeated or invalid launch identity")
                self.launches[a["launch_id"]] = a
                self.targets[a["target_id"]].append(a)
                if a["target_id"] is None:
                    self.unresolved[a["source_id"]].append(a)

    def inspect(self, key):
        # The 004 status already requires an adjacent packet pair and a living target.
        alert, logs = self.witnesses[key]
        i = self.packets.index[alert["tick"]]
        target = alert["target_id"]
        before, after = (p["units"][target] for p in self.packets.rows[i - 1 : i + 1])
        drop = before["hp"] - after["hp"]
        direction = "low" if alert["amount"] < drop else "high"
        result = {"direction": direction, "log_status": "missing_or_ambiguous"}
        if len(logs) == 1 and self.shared[logs[0]["event_id"]] == 1:
            [log] = logs
            result["log_status"] = "other"
            if strict._plain(log):
                result.update(
                    log_status="ordinary",
                    matches_drop=log.get("amount") == drop,
                    matches_alert=log.get("amount") == alert["amount"],
                    matches_remaining=log.get("health") == after["hp"],
                )
        return result

    def assess(self, shot, key, check):
        alert, logs = self.witnesses[key]
        if check["direction"] != "low":
            return strict._unmeasured("opposite_direction")
        if alert["kind"] != "overhead" or type(alert["amount"]) is not int or alert["amount"] <= 0:
            return strict._unmeasured("not_positive_outgoing_alert")
        if check["log_status"] != "ordinary":
            return strict._unmeasured("log_" + check["log_status"])
        [log] = logs
        if (
            not check["matches_drop"]
            or not check["matches_remaining"]
            or type(log.get("health")) is not int
            or type(log.get("amount")) is not int
            or log["amount"] != alert["amount"] + 1
        ):
            return strict._unmeasured("combat_amount_or_remaining_hp_disagrees")
        if (
            type(log.get("tick")) is not int
            or type(log.get("raw")) is not int
            or log.get("tick") != alert["tick"]
            or log.get("raw") != alert["raw"]
            or log["wire_s"] / self.interval <= shot["raw"]
        ):
            return strict._unmeasured("log_clock_disagrees")
        target, source = shot["target_id"], shot["source_id"]
        idx = self.packets.index[alert["tick"]]
        launch = self.launches[shot["launch_id"]]
        if not _same_launch(launch, self.messages[shot["launch_id"]]):
            return strict._unmeasured("missing_or_conflicting_launch")
        if self.alerts[target, alert["tick"]] != 1:
            return strict._unmeasured("multiple_alerts_on_target_packet")
        if (
            alert.get("source_controller_class") != "CDOTAPlayerController"
            or not _index_matches(
                alert.get("source_controller_id"), alert.get("source_player_entindex")
            )
            or not _index_matches(target, alert.get("target_entindex"))
            or alert.get("source_controller_team") != launch["source_team"]
            or alert.get("controller_hero_team") != launch["source_team"]
            or alert.get("target_team") != launch["target_team"]
            or log.get("attacker_team") != launch["source_team"]
            or log.get("target_team") != launch["target_team"]
            or self.packets.rows[idx]["units"][target].get("team") != launch["target_team"]
        ):
            return strict._unmeasured("conflicting_team_or_controller")

        # Feed the independently verified log amount through the unchanged 004 gates.
        # Keep the observed alert intact and attach both values to any successful pair.
        verdict = strict._proxy(
            shot,
            {**alert, "amount": log["amount"]},
            logs,
            self.shared,
            self.targets[target],
            self.unresolved[source] + self.unresolved[None],
            self.retired[shot["launch_id"]] + self.dodged[target],
            self.packets,
        )
        if verdict["status"] == "paired":
            verdict["alert_amount"] = alert["amount"]
            verdict["launch_event_id"] = self.messages[shot["launch_id"]][0]["event_id"]
        return verdict


def _select(shot, attempts):
    if any(c["status"] == "paired" for c in shot["proxy_candidates"]):
        return strict._unmeasured("strict_endpoint_present")
    eligible = [a for a in attempts if a["status"] == "paired"]
    if len(eligible) > 1:
        return strict._unmeasured("multiple_admissible_witnesses")
    if eligible:
        return eligible[0]
    reasons = {r["status"] for r in attempts}
    if len(reasons) == 1:
        return strict._unmeasured(reasons.pop())
    return strict._unmeasured("several_rejections" if reasons else "no_one_point_candidate")


def _resolve(shots, selected):
    # Compute conflicts before assigning any endpoint so no iteration order breaks ties.
    occupied = Counter()
    for shot, new in zip(shots, selected, strict=True):
        for choice in (shot["endpoints"]["damage_proxy"], new):
            if choice["status"] == "paired":
                occupied.update(_keys(shot, choice))
    for shot, new in zip(shots, selected, strict=True):
        endpoints = shot["endpoints"]
        base = endpoints["damage_proxy"]
        if new["status"] == "paired" and any(occupied[k] > 1 for k in _keys(shot, new)):
            new = strict._unmeasured("reused_damage_evidence")
        endpoints["added"] = new
        endpoints["extended"] = new if new["status"] == "paired" else base
        isolated = (
            new["status"] == "paired"
            and not new["competing_launches_in_lookback"]
            and len(shot["proxy_candidates"]) == 1
        )
        endpoints["isolated"] = new if isolated else strict._unmeasured("not_isolated_addition")


def observe(lane, native, *, validation_protocol=None):
    """Return 004 measurements plus disjoint additions and the full eligible population."""
    original = strict.observe(lane, native, validation_protocol=validation_protocol)
    evidence = _Evidence(lane, native)
    checks, selected = {}, []
    for shot in original["shots"]:
        attempts = []
        for candidate in shot["proxy_candidates"]:
            if candidate.get("detail") != "alive_delta_diff_1":
                continue
            key = candidate["witness_id"]
            if key not in checks:
                checks[key] = evidence.inspect(key)
            verdict = evidence.assess(shot, key, checks[key])
            attempts.append({**verdict, "witness_id": key})
        shot["one_point_attempts"] = attempts
        selected.append(_select(shot, attempts))
    _resolve(original["shots"], selected)
    original["one_point_witnesses"] = [{"witness_id": k, **v} for k, v in sorted(checks.items())]
    return original
