"""Exercise footer identity and event-clock checks without decoding another replay."""

import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("gem")
script = Path(__file__).resolve().parents[1] / "scripts" / "audit_projectile_development.py"
spec = importlib.util.spec_from_file_location("dev_identity", script)
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def inputs():
    players = []
    footer_rows = []
    for i, name in enumerate(
        ("tiny", "mars", "bane", "puck", "luna", "ursa", "kez", "lina", "slark", "doom_bringer")
    ):
        hero = "npc_dota_hero_" + name
        players.append(
            {
                "account_id": i + 1,
                "player_slot": i if i < 5 else i + 123,
                "hero_id": audit.hero_meta(hero)["id"],
            }
        )
        footer_rows.append(
            SimpleNamespace(
                game_team=2 if i < 5 else 3, hero_name=hero, steamid=76561197960265729 + i
            )
        )
    footer = SimpleNamespace(
        match_id=15, leagueid=3, game_mode=2, game_winner=2, player_info=list(reversed(footer_rows))
    )
    metadata = {
        "match_id": 15,
        "leagueid": 3,
        "game_mode": 2,
        "radiant_win": True,
        "players": players,
        "duration": 200,
    }
    return footer, metadata


def test_footer_joins_by_identity_and_reports_clock_bounds():
    footer, meta = inputs()
    counts = {"launch": [899, 900, 1000, 7100], "explicit_destroy": [902]}
    result = audit.compare(
        footer, {5: {(900, 100.0)}, 6: {(7100, 300.0)}}, {7023}, {1 / 30}, counts, [], meta
    )
    assert result["status"] == "passed"
    assert result["wire_projectile_envelopes_in_game"] == {"launch": 2, "explicit_destroy": 1}
    meta["players"][1]["hero_id"] = meta["players"][0]["hero_id"]
    assert len(audit.roster_slots(footer, meta)) == 9


@pytest.mark.parametrize(
    "markers", [{5: set(), 6: {(30, 1.0)}}, {5: {(1, 1.0), (2, 2.0)}, 6: {(50, 3.0)}}]
)
def test_missing_or_ambiguous_wire_start_is_not_a_duration(markers):
    footer, meta = inputs()
    result = audit.compare(footer, markers, {7023}, {1 / 30}, {}, [], meta)
    assert result["status"] == "review" and result["difference_s"] is None


def test_swapped_validation_plan_fails_before_match_access(tmp_path, monkeypatch):
    plan = script.parents[1] / "configs/replay/projectile-flight-plan-001.json"
    (tmp_path / "plan.json").write_bytes(plan.read_bytes().replace(b"validation", b"development"))
    monkeypatch.setattr(audit, "audit", lambda *args: pytest.fail("Match inputs were accessed"))
    with pytest.raises(ValueError, match="checksum"):
        audit.main(["--root", str(tmp_path), "--output", str(tmp_path / "out" / "report.json")])
    assert not (tmp_path / "out").exists()
