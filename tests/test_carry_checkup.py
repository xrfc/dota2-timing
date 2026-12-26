"""Offline unit & integration tests for 7.42a Position 1 checkup and replay pilot."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from dota_items.data.carry_checkup import (
    CHECKUP_SCHEMA,
    checkup_match,
    render_batch_html,
    render_checkup_html,
    summarize_checkups,
    synthetic_checkup_fixtures,
)
from dota_items.workflow.carry_checkup import (
    run_batch_checkup,
    run_single_checkup,
    run_synthetic_demo,
)

ROOT = Path(__file__).resolve().parents[1]


def test_synthetic_checkup_flags_high_cost_mistakes_and_clean_win():
    fixtures = synthetic_checkup_fixtures()
    win_report = checkup_match(fixtures[0][0], account_id=fixtures[0][1])
    loss_report = checkup_match(fixtures[1][0], account_id=fixtures[1][1])

    assert win_report["schema"] == CHECKUP_SCHEMA
    assert win_report["result"] == "win"
    assert win_report["hero"]["name_cn"] == "巨魔战将"
    assert win_report["findings"] == []

    assert loss_report["result"] == "loss"
    assert loss_report["hero"]["name_cn"] == "斯拉克"
    codes = {f["code"] for f in loss_report["findings"]}
    assert {
        "high_lh_low_gpm",
        "near_zero_tower_damage",
        "high_death_drag",
        "missing_bkb_vs_threats",
        "tempo_hero_battle_fury",
        "slark_missing_shard",
        "cross_bracket_pressure",
    } <= codes
    assert loss_report["match_context"]["regime"] == "duo_high_pressure"


def test_skill_build_and_hero_specific_item_rules():
    base_enemy = {"player_slot": 128, "hero_id": 26, "net_worth": 15000, "hero_damage": 12000}
    base_enemy2 = {"player_slot": 129, "hero_id": 14, "net_worth": 14000, "hero_damage": 11000}

    # Troll missing Melee Axes in L1-10
    troll = {
        "match_id": 1,
        "patch": 61,
        "duration": 2200,
        "radiant_win": True,
        "players": [
            {
                "player_slot": 0,
                "account_id": 42,
                "hero_id": 95,
                "kills": 10,
                "deaths": 3,
                "assists": 10,
                "last_hits": 350,
                "gold_per_min": 640,
                "net_worth": 22000,
                "hero_damage": 26000,
                "tower_damage": 11000,
                "item_0": 63,
                "item_1": 145,
                "item_2": 116,
                "ability_upgrades_arr": [5509, 5511, 5509, 5508, 5509, 5512, 5509, 5511, 5511],
            },
            base_enemy,
            base_enemy2,
        ],
    }
    troll_rep = checkup_match(troll, account_id=42)
    assert "troll_no_melee_axes_l10" in troll_rep["flags"]["skill_build"]

    # PA double farming items (bfury + mask_of_madness)
    pa = {
        "match_id": 2,
        "patch": 61,
        "duration": 1980,
        "radiant_win": False,
        "players": [
            {
                "player_slot": 0,
                "account_id": 42,
                "hero_id": 44,
                "kills": 2,
                "deaths": 9,
                "assists": 4,
                "last_hits": 255,
                "gold_per_min": 405,
                "net_worth": 13200,
                "hero_damage": 10500,
                "tower_damage": 0,
                "item_0": 63,
                "item_1": 145,
                "item_2": 172,
                "item_3": 116,
            },
            base_enemy,
            base_enemy2,
        ],
    }
    pa_rep = checkup_match(pa, account_id=42)
    assert "pa_double_farm_item" in pa_rep["flags"]["item_identity"]

    # Monkey King missing Jingu Mastery in L1-8 + Radiance without BKB
    mk = {
        "match_id": 3,
        "patch": 61,
        "duration": 2100,
        "radiant_win": False,
        "players": [
            {
                "player_slot": 0,
                "account_id": 42,
                "hero_id": 114,
                "kills": 0,
                "deaths": 10,
                "assists": 3,
                "last_hits": 240,
                "gold_per_min": 398,
                "net_worth": 13500,
                "hero_damage": 12000,
                "tower_damage": 0,
                "item_0": 63,
                "item_1": 137,
                "ability_upgrades_arr": [5716, 5721, 5716, 5721, 5716, 5725, 5716, 5721, 5723],
            },
            base_enemy,
            base_enemy2,
        ],
    }
    mk_rep = checkup_match(mk, account_id=42)
    assert "mk_no_jingu_l8" in mk_rep["flags"]["skill_build"]
    assert "mk_radiance_no_bkb" in mk_rep["flags"]["item_identity"]

    # Faceless Void with bfury + BKB + Skadi but no attack-speed/burst item
    void = {
        "match_id": 4,
        "patch": 61,
        "duration": 3000,
        "radiant_win": False,
        "players": [
            {
                "player_slot": 0,
                "account_id": 42,
                "hero_id": 41,
                "kills": 3,
                "deaths": 10,
                "assists": 11,
                "last_hits": 470,
                "gold_per_min": 525,
                "net_worth": 24000,
                "hero_damage": 18000,
                "tower_damage": 300,
                "item_0": 63,
                "item_1": 145,
                "item_2": 116,
                "item_3": 160,
            },
            base_enemy,
            base_enemy2,
        ],
    }
    void_rep = checkup_match(void, account_id=42)
    assert "void_low_chrono_dps" in void_rep["flags"]["item_identity"]


def test_html_renderers_cover_replay_statuses_and_batch_summary():
    fixtures = synthetic_checkup_fixtures()
    r1 = checkup_match(
        fixtures[0][0],
        account_id=fixtures[0][1],
        replay_evidence={
            "status": "ok",
            "game_build": 6999,
            "parser_version": "0.10.0",
            "minute_10": {"lh": 72, "net_worth": 4650},
            "key_purchases": [{"item_key": "bfury", "time_s": 845.0, "time_str": "14:05"}],
            "death_windows": [
                {
                    "time_s": 1320.0,
                    "time_str": "22:00",
                    "attacker": "npc_dota_hero_sand_king",
                    "phase": "15-35m 核心发力/防被抓窗口",
                }
            ],
        },
    )
    r2 = checkup_match(
        fixtures[1][0],
        account_id=fixtures[1][1],
        replay_evidence={
            "status": "decoder_incompatible",
            "game_build": 7046,
            "parser_version": "0.10.0",
            "truncated_at_tick": 4448,
            "error": "BufferReadError('insufficient buffer')",
        },
    )
    html_ok = render_checkup_html(r1)
    assert "14:05" in html_ok and "bfury" in html_ok and "22:00" in html_ok

    html_incompat = render_checkup_html(r2)
    assert "解码器版本不兼容" in html_incompat and "7046" in html_incompat

    summary = summarize_checkups([r1, r2])
    assert summary["total_matches"] == 2
    assert summary["bkb_split"]["with_bkb"] == {"wins": 1, "losses": 0}
    assert summary["bkb_split"]["without_bkb"] == {"wins": 0, "losses": 1}
    batch_html = render_batch_html(summary)
    assert "一号位批量赛后体检（2 场）" in batch_html


def test_workflow_and_cli_demo_end_to_end(tmp_path: Path):
    fixtures = synthetic_checkup_fixtures()
    matches_dir = tmp_path / "matches"
    matches_dir.mkdir()
    for match, _ in fixtures:
        (matches_dir / f"{match['match_id']}.json").write_text(json.dumps(match), encoding="utf-8")

    one_out = tmp_path / "one"
    rep = run_single_checkup(
        matches_dir / "9900000002.json",
        account_id=10001,
        output_dir=one_out,
    )
    assert rep["result"] == "loss"
    assert (one_out / "checkup.json").is_file()
    assert (one_out / "checkup.html").is_file()

    batch_out = tmp_path / "batch"
    summary = run_batch_checkup(
        sorted(matches_dir.glob("*.json")),
        account_id=10001,
        output_dir=batch_out,
    )
    assert summary["total_matches"] == 2
    assert (batch_out / "batch_checkup.json").is_file()
    assert (batch_out / "batch_checkup.html").is_file()

    demo_out = tmp_path / "demo"
    demo = run_synthetic_demo(demo_out)
    assert demo["total_matches"] == 2
    assert (demo_out / "demo_batch.html").is_file()

    proc = subprocess.run(
        [sys.executable, "scripts/carry_checkup.py", "demo"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    cli_data = json.loads(proc.stdout)
    assert cli_data["schema"] == "carry-checkup-batch/1"
    assert cli_data["total_matches"] == 2


def test_replay_pilot_surfaces_truncation_honestly(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    from contextlib import contextmanager

    import dota_items.sources.carry_replay_pilot as pilot

    dummy = tmp_path / "fake.dem"
    dummy.write_bytes(b"PBDEMS2" + b"\x00" * 16)

    @contextmanager
    def _fake_prepared(source: Path, scratch: Path):
        yield source

    class _TruncatedParser:
        def __init__(self, _path: str):
            self.game_build = 7049
            self.parse_error = RuntimeError("BufferReadError('truncated')")
            self.truncated_at_tick = 3822

        def parse(self) -> None:
            return None

    monkeypatch.setattr(pilot, "prepared_demo", _fake_prepared)
    monkeypatch.setitem(sys.modules, "gem", SimpleNamespace())
    monkeypatch.setitem(sys.modules, "gem.parser", SimpleNamespace(ReplayParser=_TruncatedParser))

    result = pilot.extract_carry_replay_evidence(dummy, tmp_path / "scratch", player_slot=0)
    assert result["status"] == "decoder_incompatible"
    assert result["game_build"] == 7049
    assert result["truncated_at_tick"] == 3822


def test_replay_pilot_midgame_context_and_subprocess_bridge(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    from contextlib import contextmanager

    import dota_items.sources.carry_replay_pilot as pilot

    dummy = tmp_path / "fake.dem"
    dummy.write_bytes(b"PBDEMS2" + b"\x00" * 16)

    @contextmanager
    def _fake_prepared(source: Path, scratch: Path):
        yield source

    class _OkParser:
        def __init__(self, _path: str):
            self.game_build = 7046
            self.parse_error = None
            self.truncated_at_tick = None

        def parse(self) -> None:
            return None

    # Synthetic gem.parse() output mimicking gem-dota 0.18.2 schema
    target_player = SimpleNamespace(
        player_id=0,  # Radiant slot 0
        hero_name="npc_dota_hero_slark",
        game_times_min=[0, 600, 900, 1200, 1500],
        lh_t_min=[0, 68, 120, 185, 240],
        net_worth_t_min=[600, 4400, 7200, 11200, 14800],
        tower_damage_t_min=[0, 200, 500, 500, 500],
        purchase_log=[
            SimpleNamespace(value_name="item_bfury", game_time_s=880.0, tick=30000),
            SimpleNamespace(value_name="item_black_king_bar", game_time_s=1320.0, tick=45000),
        ],
        # At tick 39000 (20:00), Radiant hero is in enemy side (wx=+3000, wy=+2000)
        # At tick 48000 (25:00), Radiant hero is in ally side (wx=-2500, wy=-2500)
        position_log=[
            (38970, 16384.0 + 3000.0, 16384.0 + 2000.0),
            (47970, 16384.0 - 2500.0, 16384.0 - 2500.0),
        ],
    )
    vis_events = [
        # Only 1 of 5 Dire enemies visible 5s before tick 39000 -> 4 missing!
        SimpleNamespace(tick=38000, player_id=5, radiant_state="visible", dire_state="visible"),
        SimpleNamespace(tick=38000, player_id=6, radiant_state="hidden", dire_state="visible"),
        SimpleNamespace(tick=38000, player_id=7, radiant_state="hidden", dire_state="visible"),
        SimpleNamespace(tick=38000, player_id=8, radiant_state="hidden", dire_state="visible"),
        SimpleNamespace(tick=38000, player_id=9, radiant_state="hidden", dire_state="visible"),
    ]
    combat_log = [
        # Illusion death must be ignored
        SimpleNamespace(
            log_type="DEATH",
            tick=36000,
            game_time_s=1100.0,
            target_name="npc_dota_hero_slark",
            attacker_name="npc_dota_hero_mars",
            target_is_illusion=True,
            will_reincarnate=False,
            assist_players=(),
        ),
        # 20:00 death in enemy side, 4 enemies missing, no BKB yet
        SimpleNamespace(
            log_type="DEATH",
            tick=39000,
            game_time_s=1200.0,
            target_name="npc_dota_hero_slark",
            attacker_name="npc_dota_hero_nyx_assassin",
            target_is_illusion=False,
            will_reincarnate=False,
            assist_players=(6, 7),
        ),
        # 25:00 death with BKB owned since 22:00 and never activated -> unused BKB
        SimpleNamespace(
            log_type="DEATH",
            tick=48000,
            game_time_s=1500.0,
            target_name="npc_dota_hero_slark",
            attacker_name="npc_dota_hero_queenofpain",
            target_is_illusion=False,
            will_reincarnate=False,
            assist_players=(8,),
        ),
    ]
    fake_parsed = SimpleNamespace(
        duration=2100,
        players=[target_player],
        hero_visibility_events=vis_events,
        combat_log=combat_log,
    )

    monkeypatch.setattr(pilot, "prepared_demo", _fake_prepared)
    monkeypatch.setitem(sys.modules, "gem", SimpleNamespace(parse=lambda _p: fake_parsed))
    monkeypatch.setitem(sys.modules, "gem.parser", SimpleNamespace(ReplayParser=_OkParser))

    ev = pilot.extract_carry_replay_evidence(dummy, tmp_path / "scratch", player_slot=0)
    assert ev["status"] == "ok"
    assert ev["minute_10"] == {"lh": 68, "net_worth": 4400}
    assert [m["minute"] for m in ev["milestones"]] == [10, 15, 20, 25]
    assert len(ev["death_windows"]) == 2
    d0, d1 = ev["death_windows"]
    assert d0["zone"] == "enemy_side"
    assert d0["enemies_visible_5s_before"] == 1
    assert d0["enemies_missing_5s_before"] == 4
    assert d0["bkb_state"] == "no_bkb"
    assert d1["zone"] == "ally_side"
    assert d1["bkb_state"] == "bkb_unused_on_death"
    assert ev["midgame_death_summary"] == {
        "window": "15-35m",
        "total_deaths": 2,
        "enemy_side_deaths": 1,
        "fog_deep_deaths": 1,
        "no_bkb_deaths": 1,
        "unused_bkb_deaths": 1,
        "dieback_deaths": 0,
    }

    # Verify checkup rules and HTML rendering consume the new replay context
    fixtures = synthetic_checkup_fixtures()
    report = checkup_match(fixtures[1][0], account_id=fixtures[1][1], replay_evidence=ev)
    assert "replay_fog_deep_death" in report["flags"]["replay_timeline"]
    assert "replay_bkb_unused_death" in report["flags"]["replay_timeline"]
    rendered = render_checkup_html(report)
    assert "关键节点进度" in rendered
    assert "可见 1 / 存活消失 4" in rendered
    assert "已有 BKB 且死前 95s 无开启记录" in rendered

    # Verify subprocess error handling when parser_python does not exist
    missing_py = tmp_path / "no-such-python"
    err = pilot.extract_carry_replay_evidence(
        dummy, tmp_path / "scratch2", player_slot=0, parser_python=missing_py
    )
    assert err["status"] == "subprocess_failed"
    assert err["parser_mode"] == "subprocess"


def test_replay_pilot_boundary_hardening(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Covers dieback, duplicate death dedup, pre-stream vision, empty hero_npc,
    negative clock phase, coordinate normalization and enemy respawn exclusion."""
    from contextlib import contextmanager

    import dota_items.sources.carry_replay_pilot as pilot

    assert pilot._phase_label(-24.0) == "赛前抢符期 (<00:00)"
    # Center-world coords like (5500, -5000) or (6000, 5800) must NOT be shifted by -16384.
    assert pilot._normalize_world_xy(5500.0, -5000.0) == (5500.0, -5000.0)
    assert pilot._normalize_world_xy(6000.0, 5800.0) == (6000.0, 5800.0)
    assert pilot._normalize_world_xy(16384.0 + 1200.0, 16384.0 - 800.0) == (1200.0, -800.0)

    dummy = tmp_path / "fake.dem"
    dummy.write_bytes(b"PBDEMS2" + b"\x00" * 16)

    @contextmanager
    def _fake_prepared(source: Path, scratch: Path):
        yield source

    class _OkParser:
        def __init__(self, _path: str):
            self.game_build = 7046
            self.parse_error = None
            self.truncated_at_tick = None

        def parse(self) -> None:
            return None

    target_player = SimpleNamespace(
        player_id=0,
        hero_name="npc_dota_hero_troll_warlord",
        game_times_min=[0, 600, 900, 1200, 1500, 1800, 2100],
        lh_t_min=[0, 55, 110, 170, 230, 290, 350],
        net_worth_t_min=[600, 3800, 6500, 9800, 13200, 16800, 20400],
        tower_damage_t_min=[0, 0, 200, 1200, 2400, 4200, 6500],
        purchase_log=[
            SimpleNamespace(value_name="item_black_king_bar", game_time_s=1500.0, tick=45000),
        ],
        buyback_log=[
            SimpleNamespace(tick=50000, game_time_s=1660.0),
        ],
        # Intentionally unsorted position_log
        position_log=[
            (51000, 2500.0, 2500.0),
            (30000, -4500.0, -4500.0),
        ],
    )
    enemy_p = SimpleNamespace(player_id=5, hero_name="npc_dota_hero_axe")
    # Visibility events start at tick 32000; an early death at tick 29000 must return None.
    vis_events = [
        SimpleNamespace(tick=32000, player_id=5, radiant_state="hidden", dire_state="visible"),
        SimpleNamespace(tick=32000, player_id=6, radiant_state="visible", dire_state="visible"),
        SimpleNamespace(tick=32000, player_id=7, radiant_state="hidden", dire_state="visible"),
        SimpleNamespace(tick=32000, player_id=8, radiant_state="hidden", dire_state="visible"),
        SimpleNamespace(tick=32000, player_id=9, radiant_state="hidden", dire_state="visible"),
    ]
    combat_log = [
        # Pre-stream death (before visibility index starts) -> vision must be None
        SimpleNamespace(
            log_type="DEATH",
            tick=30000,
            game_time_s=1000.0,
            target_name="npc_dota_hero_troll_warlord",
            attacker_name="npc_dota_hero_axe",
            target_is_hero=True,
            target_is_illusion=False,
            will_reincarnate=False,
            assist_players=(),
        ),
        # Duplicate DEATH emission 0.8s later with no buyback -> deduplicated
        SimpleNamespace(
            log_type="DEATH",
            tick=30024,
            game_time_s=1000.8,
            target_name="npc_dota_hero_troll_warlord",
            attacker_name="npc_dota_hero_axe",
            target_is_hero=True,
            target_is_illusion=False,
            will_reincarnate=False,
            assist_players=(),
        ),
        # Enemy Axe dies at 1690s, so at 1700s - 5s = 1695s Axe is dead (not missing alive)
        SimpleNamespace(
            log_type="DEATH",
            tick=50700,
            game_time_s=1690.0,
            target_name="npc_dota_hero_axe",
            attacker_name="npc_dota_hero_troll_warlord",
            target_is_hero=True,
            target_is_illusion=False,
            will_reincarnate=False,
            assist_players=(),
        ),
        # TP used 40s before dieback at 1700s (buyback was at 1660s -> dieback!)
        SimpleNamespace(
            log_type="ITEM",
            tick=49800,
            game_time_s=1660.0,
            attacker_name="npc_dota_hero_troll_warlord",
            inflictor_name="item_tpscroll",
        ),
        # Reincarnation death must be ignored
        SimpleNamespace(
            log_type="DEATH",
            tick=50900,
            game_time_s=1695.0,
            target_name="npc_dota_hero_troll_warlord",
            attacker_name="npc_dota_hero_axe",
            target_is_hero=True,
            target_is_illusion=False,
            will_reincarnate=True,
            assist_players=(),
        ),
        # True dieback at 1700s
        SimpleNamespace(
            log_type="DEATH",
            tick=51000,
            game_time_s=1700.0,
            target_name="npc_dota_hero_troll_warlord",
            attacker_name="npc_dota_hero_axe",
            target_is_hero=True,
            target_is_illusion=False,
            will_reincarnate=False,
            assist_players=(6, 7),
        ),
    ]
    fake_parsed = SimpleNamespace(
        duration=2200,
        players=[target_player, enemy_p],
        hero_visibility_events=vis_events,
        combat_log=combat_log,
    )
    monkeypatch.setattr(pilot, "prepared_demo", _fake_prepared)
    monkeypatch.setitem(sys.modules, "gem", SimpleNamespace(parse=lambda _p: fake_parsed))
    monkeypatch.setitem(sys.modules, "gem.parser", SimpleNamespace(ReplayParser=_OkParser))

    ev = pilot.extract_carry_replay_evidence(dummy, tmp_path / "scratch", player_slot=0)
    assert [m["minute"] for m in ev["milestones"]] == [10, 15, 20, 25, 30, 35]
    assert len(ev["death_windows"]) == 2
    d_early, d_dieback = ev["death_windows"]
    assert d_early["enemies_visible_5s_before"] is None
    assert d_early["enemies_missing_5s_before"] is None
    assert d_early["nearest_ally_tower_dist"] is not None
    assert d_dieback["is_dieback"] is True
    assert d_dieback["recent_buyback_delta_s"] == 40.0
    assert d_dieback["tp_state"] == "tp_recently_used_80s"
    assert d_dieback["enemies_dead_5s_before"] == 1
    assert d_dieback["enemies_missing_alive_5s_before"] == 3
    assert ev["midgame_death_summary"]["dieback_deaths"] == 1
    assert ev["midgame_death_summary"]["fog_deep_deaths"] == 0

    # Empty hero_name must never match arbitrary hero deaths
    target_player.hero_name = ""
    ev_empty = pilot.extract_carry_replay_evidence(dummy, tmp_path / "scratch3", player_slot=0)
    assert ev_empty["death_windows"] == []


def test_f2_selector_causal_isolation_dedup_and_empty_inputs():
    from dota_items.data.carry_checkup import (
        enrich_classified_record,
        evaluate_casebook_selector,
        extract_casebook_pre_signals,
        score_pre_decision_risk,
        select_casebook_mistakes,
        select_replay_decision_slices,
    )

    case_fog_deep = {
        "decision_key": {"match": 9001, "t": 1200, "hero": "npc_dota_hero_slark"},
        "hero_label": "斯拉克",
        "decision_map": {
            "observer_team": "radiant",
            "points": [
                {"kind": "self", "x": 1800.0, "y": 1400.0},
                {"kind": "ally", "x": -4000.0, "y": -3500.0},
            ],
        },
        "tower_context": {
            "towers": [{"lane": "mid", "state": "standing", "hero_distance": 1250.0}]
        },
        "enemy_contacts": {
            "observer_team": "radiant",
            "enemies": [
                {
                    "hero": "npc_dota_hero_axe",
                    "hero_label": "斧王",
                    "visibility": "hidden",
                    "last_seen": {"age_seconds": 22, "t": 1178, "x": 0.0, "y": 0.0},
                },
                {
                    "hero": "npc_dota_hero_lion",
                    "hero_label": "莱恩",
                    "visibility": "hidden",
                    "last_seen": {"age_seconds": 18, "t": 1182, "x": 100.0, "y": 100.0},
                },
                {
                    "hero": "npc_dota_hero_mars",
                    "hero_label": "玛尔斯",
                    "visibility": "hidden",
                    "last_seen": None,
                },
                {
                    "hero": "npc_dota_hero_puck",
                    "hero_label": "帕克",
                    "visibility": "hidden",
                    "last_seen": {"age_seconds": 10, "t": 1190, "x": 50.0, "y": 50.0},
                },
                {
                    "hero": "npc_dota_hero_sven",
                    "hero_label": "斯温",
                    "visibility": "visible",
                    "last_seen": {"age_seconds": 0, "t": 1200, "x": 6000.0, "y": 5000.0},
                },
            ],
        },
        "reasons": [
            {
                "code": "visible_lane_resources",
                "observed_at": 1200,
                "text": "眼前可见4个敌方兵线单位。",
            },
            {
                "code": "current_health_and_damage",
                "observed_at": 1200,
                "text": "当前生命为最大生命的92.0%；近4秒未记录到敌方英雄伤害（记录标记0）。",
            },
            # Future-timestamped reason MUST be ignored for causal safety
            {
                "code": "current_health_and_damage",
                "observed_at": 1205,
                "text": "当前生命为最大生命的5.0%；近4秒记录标记1。",
            },
        ],
    }

    pre = extract_casebook_pre_signals(case_fog_deep)
    assert pre["hp_pct"] == 92.0
    assert pre["recent_hero_damage_flag_4s"] == 0
    assert pre["enemies_missing_now"] == 4
    assert pre["threat_enemies_missing_12s"] == 3
    assert pre["bkb_state"] == "unknown"
    assert pre["allied_outer_tower_alive"] == "unknown"

    score_a = score_pre_decision_risk(pre)
    assert score_a["has_fog_overextension_signal"] is True

    # Causal invariance: altering action/outcome payloads must never alter pre-decision features.
    act_death = {"clip_id": "c1", "action": "stay_lane"}
    out_death = {
        "observations": [
            {"task": "risk_death_30", "value": 1, "missing_reason": None},
            {"task": "income_creep_30", "value": 0, "missing_reason": None},
            {"task": "income_neutral_30", "value": 0, "missing_reason": None},
        ]
    }
    out_safe = {
        "observations": [
            {"task": "risk_death_30", "value": 0, "missing_reason": None},
            {"task": "income_creep_30", "value": 240, "missing_reason": None},
            {"task": "income_neutral_30", "value": 60, "missing_reason": None},
        ]
    }
    rec_hit = enrich_classified_record(pre, act_death, out_death)
    rec_safe = enrich_classified_record(pre, act_death, out_safe)
    assert rec_hit["pre_risk_score"] == rec_safe["pre_risk_score"] == score_a["pre_risk_score"]
    assert rec_hit["is_actionable_mistake"] is True
    assert rec_hit["category"] == "fog_overextension_death"
    assert rec_safe["is_actionable_mistake"] is False

    # Dedup: two hits 20s apart collapse to 1; clean match returns empty list (abstention).
    rec_near = dict(rec_hit, clip_id="c2", t=1220, priority=rec_hit["priority"] - 1.0)
    picked = select_casebook_mistakes([rec_hit, rec_near], top_k=3, min_gap_seconds=45)
    assert [p["clip_id"] for p in picked] == ["c1"]
    assert select_casebook_mistakes([rec_safe], top_k=3, min_gap_seconds=45) == []

    # Category 2 (safe lane visible, low total income while alive)
    case_safe_miss = {
        **case_fog_deep,
        "decision_key": {"match": 9002, "t": 1000, "hero": "npc_dota_hero_sven"},
        "decision_map": {
            "observer_team": "radiant",
            "points": [
                {"kind": "self", "x": -3500.0, "y": -2500.0},
                {"kind": "ally", "x": -3200.0, "y": -2400.0},
            ],
        },
        "tower_context": {"towers": []},
        "reasons": [
            {
                "code": "visible_lane_resources",
                "observed_at": 1000,
                "text": "眼前可见4个敌方兵线单位。",
            },
            {
                "code": "current_health_and_damage",
                "observed_at": 1000,
                "text": "当前生命为最大生命的90.0%；记录标记0。",
            },
        ],
    }
    pre2 = extract_casebook_pre_signals(case_safe_miss)
    rec_cat2 = enrich_classified_record(
        pre2,
        {"clip_id": "c3", "action": "move_to_jungle"},
        {
            "observations": [
                {"task": "risk_death_30", "value": 0, "missing_reason": None},
                {"task": "income_creep_30", "value": 0, "missing_reason": None},
                {"task": "income_neutral_30", "value": 45, "missing_reason": None},
            ]
        },
    )
    assert rec_cat2["is_actionable_mistake"] is True
    assert rec_cat2["category"] == "inefficient_jungle_or_lane_miss"

    eval_out = evaluate_casebook_selector(
        [rec_hit, rec_near, rec_safe, rec_cat2], top_k=3, sensitivity_k=5
    )
    assert eval_out["real_fits"] == 0
    assert eval_out["corpus"]["matches"] == 2
    assert (
        eval_out["primary_k3"]["review_locator"]["strategies"]["f2_joint"]["match_equal_precision"]
        == 1.0
    )

    # Missing/incompatible replay degrades gracefully to empty decision slices
    assert select_replay_decision_slices(hero_id=93, hero_cn="斯拉克", replay_evidence=None) == []
    assert (
        select_replay_decision_slices(
            hero_id=93, hero_cn="斯拉克", replay_evidence={"status": "decoder_incompatible"}
        )
        == []
    )

    # Full replay evidence produces F1 four-column slices and renders in HTML
    slices = select_replay_decision_slices(
        hero_id=93,
        hero_cn="斯拉克",
        replay_evidence={
            "status": "ok",
            "milestones": [
                {"minute": 10, "lh": 50, "net_worth": 3500, "tower_damage": 0},
                {"minute": 15, "lh": 68, "net_worth": 4700, "tower_damage": 0},
            ],
            "death_windows": [
                {
                    "time_s": 1200.0,
                    "zone": "enemy_side",
                    "zone_label": "敌方半区",
                    "enemies_visible_5s_before": 1,
                    "enemies_missing_5s_before": 4,
                    "enemies_dead_5s_before": 0,
                    "enemies_missing_alive_5s_before": 4,
                    "nearest_ally_tower_dist": 4100.0,
                    "bkb_state": "no_bkb",
                    "bkb_label": "尚未拥有 BKB",
                    "tp_state": "no_recent_tp_use",
                    "tp_label": "死前 80s 无 TP 施放记录（库存未核）",
                    "assist_count": 3,
                    "attacker": "npc_dota_hero_nyx_assassin",
                    "is_dieback": False,
                    "recent_buyback_delta_s": None,
                },
                {
                    "time_s": 1700.0,
                    "zone": "river",
                    "zone_label": "河道附近",
                    "enemies_visible_5s_before": 2,
                    "enemies_missing_5s_before": 3,
                    "enemies_dead_5s_before": 0,
                    "enemies_missing_alive_5s_before": 3,
                    "nearest_ally_tower_dist": 2800.0,
                    "bkb_state": "bkb_unused_on_death",
                    "bkb_label": "已有 BKB 且死前 95s 无开启记录",
                    "tp_state": "tp_recently_used_80s",
                    "tp_label": "TP 可能处于冷却（死前 80s 内用过）",
                    "assist_count": 2,
                    "attacker": "npc_dota_hero_axe",
                    "is_dieback": True,
                    "recent_buyback_delta_s": 35.0,
                },
            ],
        },
    )
    assert len(slices) == 3
    assert any(s["category"] == "fog_overextension_death" for s in slices)
    assert any(s["category"] == "inefficient_jungle_or_lane_miss" for s in slices)
    assert any("买活死" in s["consequence"] for s in slices)

    fixtures = synthetic_checkup_fixtures()
    rep = checkup_match(
        fixtures[1][0],
        account_id=fixtures[1][1],
        replay_evidence={
            "status": "ok",
            "milestones": [
                {"minute": 10, "lh": 50, "net_worth": 3500, "tower_damage": 0},
                {"minute": 15, "lh": 68, "net_worth": 4700, "tower_damage": 0},
            ],
            "death_windows": [],
        },
    )
    assert len(rep["decision_slices"]) == 1
    assert "关键决策回看切片" in render_checkup_html(rep)
    assert "1. 时刻与地图位置" in render_checkup_html(rep)


def test_f2_public_summary_privacy_and_reproducibility():
    summary_path = ROOT / "docs/acceptance/carry-mistake-selector-20261226.json"
    assert summary_path.is_file()
    raw = summary_path.read_text(encoding="utf-8")
    data = json.loads(raw)
    assert data["schema"] == "carry-mistake-selector-eval/1"
    assert data["partition"] == "development_only"
    assert data["real_fits"] == 0
    assert data["evaluation_matches_touched"] == 0
    assert data["corpus"]["matches"] == 140
    assert data["corpus"]["total_clips"] == 2074
    # Ensure zero match_id / account_id fields leak into the tracked aggregate summary.
    for forbidden in ("match_id", "account_id", "player_slot", "steam_id"):
        assert forbidden not in raw
    # Verify provenance hashes match the current source files.
    import hashlib

    for rel, expected_sha in data["provenance"]["source_files_sha256"].items():
        actual_sha = hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()
        assert actual_sha == expected_sha, f"Stale F2 provenance SHA for {rel}"
