"""The new capture preserves identity, same-tick masks and missing endpoints."""

from types import SimpleNamespace

import pytest
from test_gem_camp_evidence import Entity, world

from dota_items.sources import review_study_capture as source


def runtime(monkeypatch, scene, steps, events=(), clock=None, parse_error=None):
    class Parser:
        def __init__(self, path):
            self.entity_manager, self.string_tables = scene.em, scene.tables
            self.match_id, self.game_build = 123, 6999
            self.parse_error, self.truncated_at_tick = parse_error, 99 if parse_error else None
            self.game_start_tick, self.post_game_tick, self.duration_s = 1, 999, 60
            self.times = {999: 60}
            self.game_clock = SimpleNamespace(
                game_seconds_at=lambda t: (
                    clock.get(t, self.times.get(t)) if clock is not None else self.times[t]
                )
            )

        def on_tick_start(self, callback):
            self.sample = callback

        def on_combat_log_entry(self, callback):
            self.combat = callback

        def parse(self):
            for second, tick, mutation in steps:
                self.game_time_s, self.tick = second, tick
                self.times[tick] = second
                if mutation:
                    mutation(self)
                self.sample(tick + 1000)
            for event in events:
                self.combat(event)

    monkeypatch.setattr(source, "_runtime", lambda: (Parser, "test-gem-root"))
    monkeypatch.setattr(source, "verify_compatibility", lambda root: "a" * 64)


def test_full_frame_captures_selected_roster_counters_entity_identity_and_native_camp(monkeypatch):
    scene = world()
    scene.dire.fields.update(
        {
            "m_vecDataTeam.0001.m_iCreepKillGold": 100,
            "m_vecDataTeam.0001.m_iNeutralKillGold": 0,
            "m_vecDataTeam.0001.m_iLastHitCount": 20,
        }
    )
    scene.em.entities.append(
        Entity(
            200,
            2,
            "CDOTA_NeutralSpawner",
            {
                "CBodyComponent.m_cellX": 128,
                "CBodyComponent.m_cellY": 128,
                "CBodyComponent.m_vecX": 1,
                "CBodyComponent.m_vecY": 2,
            },
        )
    )
    runtime(monkeypatch, scene, [(10, 20, None)])
    result = source.capture_review_study("unpacked.dem")
    row = result["frames"][0]
    assert result["game_build"] == 6999
    assert row["heroes"][0]["player_slot"] == 129
    assert row["heroes"][0]["counters"] == dict(creep=100, neutral=0, last_hits=20)
    assert row["heroes"][0]["entity_serial"] == 439
    assert row["units"][0]["visibility_source"]["radiant"]["word"] == 1 << 63
    assert row["camps"][0]["x"] == 16385
    assert row["camps"][0]["build"] == 6999
    assert result["training_allowed"] is False


def test_missing_opening_frame_is_not_replaced_by_later_same_second(monkeypatch):
    scene = world()
    runtime(
        monkeypatch,
        scene,
        [
            (10, 20, lambda p: setattr(p, "entity_manager", None)),
            (10, 21, lambda p: setattr(p, "entity_manager", scene.em)),
            (11, 22, None),
        ],
    )
    result = source.capture_review_study("unpacked.dem")
    assert len(result["frames"]) == 2
    assert result["frames"][0]["status"] == "missing_entity_manager"
    assert result["frames"][0]["heroes"] == []
    assert result["frames"][1]["heroes"]


def test_streamed_frames_and_gold_events_keep_independent_game_ticks(monkeypatch):
    scene = world()
    event = SimpleNamespace(
        log_type="GOLD", tick=31, gold_reason=13, value=25, target_name="npc_dota_hero_sven"
    )
    runtime(monkeypatch, scene, [(10, 20, None)], [event], clock={20: 10, 31: 11})
    frames = []
    result = source.capture_review_study("unpacked.dem", emit_frame=frames.append)
    assert "frames" not in result
    assert result["frame_count"] == 1
    assert frames[0]["tick"] == 20 and frames[0]["net_tick"] == 1020
    assert result["events"][0]["tick"] == 31 and result["events"][0]["t"] == 11
    assert result["events"][0]["visible_radiant"] is None


def test_source_refuses_final_clock_disagreement_and_incomplete_parse(monkeypatch):
    scene = world()
    runtime(monkeypatch, scene, [(10, 20, None)], clock={20: 11})
    with pytest.raises(ValueError, match="final clock"):
        source.capture_review_study("unpacked.dem")
    runtime(monkeypatch, scene, [(10, 20, None)], parse_error=RuntimeError("broken"))
    with pytest.raises(ValueError, match="Incomplete Gem"):
        source.capture_review_study("unpacked.dem")
