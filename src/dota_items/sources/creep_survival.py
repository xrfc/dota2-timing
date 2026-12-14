"""Observe target survival 15 unpaused 30-Hz ticks after a registered launch message.

Anchor health is the latest entity snapshot before the reception packet's deltas. The
outcome uses packet-end snapshots. Require an alive anchor and continuous observations
of the exact entity index, serial and class. Record the first explicit dying/dead state
after the anchor and by the horizon, or a positive-HP, living sample on or immediately
after the horizon with uninterrupted same-entity life. Consecutive packets are at most
two ticks apart (15 Hz replay at 30 Hz simulation). A death interval straddling the
horizon or an unordered launch-packet death stays unknown. Missing packet intervals,
ambiguous states, disappearance, reuse and game end before the horizon are unknown.
Nothing here attributes a killing blow or predicts another action.
"""

import math
from collections import Counter
from pathlib import Path

from dota_items.sources.gem_replay import prepared_demo
from dota_items.sources.projectile_flights import Tracker, entity_ref, field
from dota_items.sources.review_study_clock import (
    ClockCollector,
    _index,
    _raw_time,
    parser_identity,
)
from dota_items.storage import file_hash

HORIZON_TICKS = 15
SCHEMA = "lane-creep-survival-at-reception-plus-15-ticks/1"


def snapshot(parser, shot):
    index = int(shot["target_id"].split("-")[0])
    entity = parser.entity_manager.find(index) if parser.entity_manager else None
    if entity is None or not entity.active:
        return None, None, "target_absent"
    if entity_ref(entity) != shot["target_id"] or entity.get_class_name() != shot["target_class"]:
        return None, None, "target_reused"
    hp, life = entity.get("m_iHealth"), entity.get("m_lifeState")
    if type(hp) is not int or type(life) is not int:
        return hp, life, "missing_life_fields"
    if life == 0 and hp > 0:
        return hp, life, "alive"
    if life in (1, 2) and hp <= 0:
        return hp, life, "dead"
    return hp, life, "ambiguous_life_fields"


def update(track, tick, raw, state):
    row = track["row"]
    hp, life, kind = state
    previous = track["previous"]
    prior_packet = track.get("previous_packet", tick)
    if (
        raw is None
        or not prior_packet <= tick <= prior_packet + 2
        or (previous is not None and not previous <= raw <= previous + 2)
    ):
        row["reason"] = "clock_gap"
        return True
    if previous is None:
        row["anchor_clock_tick"] = raw
    elapsed = raw - row["anchor_clock_tick"]
    if kind not in ("alive", "dead"):
        row["reason"] = kind
        return True
    if kind == "dead" and elapsed == 0:
        row["reason"] = "death_unordered_with_launch"
        return True
    if kind == "dead" and elapsed > HORIZON_TICKS:
        row["reason"] = "death_interval_crosses_horizon"
        row.update(previous_clock_tick=previous, evidence_tick=tick, evidence_clock_tick=raw)
        return True
    if kind == "dead" or elapsed >= HORIZON_TICKS:
        row.update(
            label=kind,
            reason="confirmed_death" if kind == "dead" else "alive_at_or_just_after_horizon",
            previous_clock_tick=previous,
            previous_packet_tick=prior_packet,
            previous_hp=track["hp"],
            previous_life_state=0,
            evidence_tick=tick,
            evidence_clock_tick=raw,
            evidence_hp=hp,
            evidence_life_state=life,
        )
        return True
    track.update(previous=raw, previous_packet=tick, hp=hp)
    return False


def observe(archive, scratch, match_id, expected_archive, expected_shots=None):
    from gem.parser import ReplayParser
    from gem.proto import dota_usermessages_pb2 as dota
    from gem.proto import netmessages_pb2 as net

    if file_hash(archive) != expected_archive:
        raise ValueError("Replay differs from registered source")
    shots = Tracker()
    rows, pending, intervals = [], [], set()
    kinds = {
        dota.DOTA_UM_TE_Projectile: dota.CDOTAUserMsg_TE_Projectile,
        dota.DOTA_UM_TE_ProjectileLoc: dota.CDOTAUserMsg_TE_ProjectileLoc,
    }

    class Parser(ReplayParser):
        def _on_server_info(self, message):
            intervals.add(field(message, "tick_interval"))
            super()._on_server_info(message)

        def _dispatch_inner(self, kind, body):
            type_id, payload = kind, body
            if kind == net.svc_UserMessage:
                message = net.CSVCMsg_UserMessage.FromString(body)
                kind, body = message.msg_type, message.msg_data
            # Reuse the registered recognition logic only. Do not extract impact proxies
            # or pass destroy messages to the original tracker's matching routine.
            if kind in kinds and shots.launch(self, kinds[kind].FromString(body)) == "candidate":
                shot = shots.shots[-1]
                hp, life, state = snapshot(self, shot)
                target = self.entity_manager.find(int(shot["target_id"].split("-")[0]))
                row = {
                    "shot_id": shot["shot_id"],
                    "launch_tick": self.tick,
                    "source_id": shot["source_id"],
                    "target_id": shot["target_id"],
                    "anchor_hp": hp,
                    "anchor_max_hp": target.get("m_iMaxHealth"),
                    "anchor_life_state": life,
                    "label": "unknown",
                    "reason": "incomplete_window" if state == "alive" else "anchor_" + state,
                }
                rows.append(row)
                if state == "alive":
                    pending.append({"shot": shot, "row": row, "previous": None})
            return super()._dispatch_inner(type_id, payload)

    def end(tick):
        if not pending:
            return
        current, net, fields = clock.ends[-1]
        if tick != current:
            raise ValueError("Entity and clock callbacks refer to different packets")
        raw = _raw_time(fields, net) if fields is not None else None
        pending[:] = [
            item for item in pending if not update(item, tick, raw, snapshot(parser, item["shot"]))
        ]

    with prepared_demo(archive, scratch) as replay:
        parser = Parser(str(replay))
        clock = ClockCollector(parser)
        parser._on_packet_end(end)
        parser.parse()
        identity = parser_identity(parser)
    if (
        len(intervals) != 1
        or None in intervals
        or not math.isclose(intervals.pop(), 1 / 30, abs_tol=1e-6)
    ):
        raise ValueError("Unverified server tick interval")
    mapping, _, _ = _index(clock.starts, clock.ends, identity)
    if identity["match_id"] != match_id:
        raise ValueError("Replay embedded ID differs from requested match")
    stop = identity["post_game_tick"]
    rows = [r for r in rows if identity["game_start_tick"] <= r["launch_tick"] < stop]
    if expected_shots is not None:
        keys = ("shot_id", "launch_tick", "source_id", "target_id")

        def anchors(records):
            return [tuple(row[k] for k in keys) for row in records]

        if anchors(rows) != anchors(expected_shots):
            raise ValueError("Development launch identities differ from registered observations")
    for row in rows:
        if row.get("anchor_clock_tick") is not None:
            if mapping[row["launch_tick"]][2] != row["anchor_clock_tick"]:
                raise ValueError("Anchor clock does not reproduce")
            if row["anchor_clock_tick"] + HORIZON_TICKS >= mapping[stop][2]:
                row.update(label="unknown", reason="horizon_at_or_after_game_end")
    return {
        "schema": SCHEMA,
        "match_id": identity["match_id"],
        "build": identity["game_build"],
        "horizon_game_seconds": 0.5,
        "archive_sha256": expected_archive,
        "extractor_sha256": file_hash(Path(__file__)),
        "labels": dict(Counter(r["label"] for r in rows)),
        "reasons": dict(Counter(r["reason"] for r in rows)),
        "shots": rows,
    }
