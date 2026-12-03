"""Two-pass capture keeps native timing separate from pre-update entity evidence."""

from copy import deepcopy
from types import SimpleNamespace

import pytest
from test_gem_camp_evidence import Entity, world
from test_review_study_projection import decoder_receipt

from dota_items.sources import review_study_capture as source
from dota_items.sources.review_study_clock import NATIVE_FIELDS


def runtime(monkeypatch, scene, steps=None, events=(), parse_error=None, second_change=None):
    steps = [(1, None, None), (31, None, None), (61, None, None)] if steps is None else steps
    instances = []

    class Parser:
        def __init__(self, path):
            instances.append(self)
            self.pass_number = len(instances)
            self.scene = deepcopy(scene)
            self.entity_manager, self.string_tables = self.scene.em, self.scene.tables
            self.rules = Entity(999, 1, "CDOTAGamerulesProxy", {})
            self.scene.em.entities.append(self.rules)
            self.scene.em.find_by_class_name = lambda name: next(
                (row for row in self.scene.em.entities if row.class_name == name), None
            )
            self.match_id, self.game_build = 123, 6999
            self.schema_game_build = 6999
            self.review_study_decoder_evidence = decoder_receipt()
            self.game_start_tick, self.post_game_tick, self.duration_s = 1, steps[-1][0], 2
            self.parse_error, self.truncated_at_tick = parse_error, 99 if parse_error else None
            self._net_tick_seen = True
            self.samples, self.packets, self.events = [], [], []
            self.game_clock = SimpleNamespace(game_seconds_at=lambda tick: 999)

        def on_tick_start(self, callback):
            self.samples.append(callback)

        def _on_packet_end(self, callback):
            self.packets.append(callback)

        def on_combat_log_entry(self, callback):
            self.events.append(callback)

        def parse(self):
            for index, (tick, before, after) in enumerate(steps):
                self.tick, self.net_tick = tick, tick + 2984
                self.game_time_s = 20 if index % 2 == 0 else 19
                if before:
                    before(self)
                for callback in self.samples:
                    callback(self.net_tick)
                if after:
                    after(self)
                fields = [False, 0, 0, 100.0]
                if self.pass_number == 2 and second_change:
                    second_change(self, index, fields)
                for name, value in zip(NATIVE_FIELDS, fields, strict=True):
                    self.rules.fields["m_pGameRules." + name] = value
                for entry in events:
                    if entry.tick == tick:
                        for callback in self.events:
                            callback(entry)
                for callback in self.packets:
                    callback(tick)

    monkeypatch.setattr(source, "_runtime", lambda: (Parser, "test-gem-root"))
    monkeypatch.setattr(source, "verify_compatibility", lambda root: "b" * 64)
    monkeypatch.setattr(source, "file_hash", lambda path: "a" * 64)
    return instances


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
    instances = runtime(monkeypatch, scene)
    result = source.capture_review_study("unpacked.dem")
    row = result["frames"][0]
    assert len(instances) == 2
    assert result["schema"] == "review-study-capture/3"
    assert result["game_build"] == 6999
    assert result["decoder_evidence"] == result["second_pass_decoder_evidence"] == decoder_receipt()
    assert row["heroes"][0]["player_slot"] == 129
    assert row["heroes"][0]["counters"] == dict(creep=100, neutral=0, last_hits=20)
    assert row["heroes"][0]["entity_serial"] == 439
    assert row["units"][0]["visibility_source"]["radiant"]["word"] == 1 << 63
    assert row["camps"][0]["x"] == 16385 and row["camps"][0]["build"] == 6999
    assert result["training_allowed"] is False
    assert result["parser_evidence"]["post_game_seconds"] == 2
    assert result["clock"]["gem_diagnostic"]["meaning"] == "comparison_only_not_clock_truth"


def test_missing_first_snapshot_is_not_filled_by_same_tick_duplicate_or_packet_end(monkeypatch):
    scene = world()
    runtime(
        monkeypatch,
        scene,
        [
            (
                1,
                lambda p: setattr(p, "entity_manager", None),
                lambda p: setattr(p, "entity_manager", p.scene.em),
            ),
            (1, None, None),
            (31, None, None),
            (61, None, None),
        ],
    )
    result = source.capture_review_study("unpacked.dem")
    assert len(result["frames"]) == 3
    assert result["frames"][0]["status"] == "missing_entity_manager"
    assert result["frames"][0]["heroes"] == []
    assert result["frames"][1]["heroes"]


def test_packet_end_entity_mutation_does_not_leak_into_tick_start_snapshot(monkeypatch):
    scene = world()
    scene.hero.fields["m_iHealth"] = 100
    runtime(
        monkeypatch,
        scene,
        [
            (1, None, lambda p: p.scene.hero.fields.update(m_iHealth=999)),
            (1, None, None),
            (31, None, None),
            (61, None, None),
        ],
    )
    result = source.capture_review_study("unpacked.dem")
    assert result["frames"][0]["heroes"][0]["health"] == 100
    assert result["frames"][1]["heroes"][0]["health"] == 999


def test_streamed_frames_and_gold_events_keep_reception_ticks_and_independent_wire_time(
    monkeypatch,
):
    entry = SimpleNamespace(
        log_type="GOLD",
        tick=31,
        game_time_s=0,
        timestamp_s=100.49,
        gold_reason=13,
        value=25,
        target_name="npc_dota_hero_sven",
    )
    runtime(monkeypatch, world(), events=[entry])
    frames = []
    result = source.capture_review_study("unpacked.dem", emit_frame=frames.append)
    assert "frames" not in result and result["frame_count"] == 3
    assert frames[0]["tick"] == 1 and frames[0]["net_tick"] == 2985
    event = result["events"][0]
    assert event["tick"] == 31 and event["t"] == 1
    assert event["wire_game_time_s"] == 0 and event["native_minus_wire_seconds"] == 1
    assert event["visible_radiant"] is None


@pytest.mark.parametrize(
    "change",
    [
        lambda p, index, fields: setattr(p, "game_build", 7000),
        lambda p, index, fields: fields.__setitem__(2, 1) if index == 2 else None,
    ],
)
def test_two_pass_identity_or_native_clock_change_is_rejected(monkeypatch, change):
    runtime(monkeypatch, world(), second_change=change)
    with pytest.raises(ValueError, match="changed between passes|[Dd]ecoder"):
        source.capture_review_study("unpacked.dem")


def test_incomplete_first_parse_never_enters_entity_pass(monkeypatch):
    instances = runtime(monkeypatch, world(), parse_error=RuntimeError("broken"))
    with pytest.raises(ValueError, match="Incomplete Gem"):
        source.capture_review_study("unpacked.dem")
    assert len(instances) == 1


def test_source_change_between_passes_is_rejected(monkeypatch):
    instances = runtime(monkeypatch, world())
    hashes = iter(("a" * 64, "c" * 64))
    monkeypatch.setattr(source, "file_hash", lambda path: next(hashes))
    with pytest.raises(ValueError, match="replay changed between"):
        source.capture_review_study("unpacked.dem")
    assert len(instances) == 1


def test_two_pass_schema_difference_is_rejected_even_with_same_terminal_build(monkeypatch):
    def change(parser, index, fields):
        parser.review_study_decoder_evidence["send_tables_sha256"] = "e" * 64

    runtime(monkeypatch, world(), second_change=change)
    with pytest.raises(ValueError, match="schema decoder changed between passes"):
        source.capture_review_study("unpacked.dem")
