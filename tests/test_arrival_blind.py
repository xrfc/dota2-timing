"""Synthetic-only tests for the selection, disclosure boundary and immutable feedback."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from dota_items.workflow.arrival_blind import VERDICTS, Session, project, select


def fixture_rows():
    rows = []
    for i in range(6):
        target = {
            "kind": "melee",
            "hp": 27,
            "max_hp": 550,
            "x": 108,
            "y": 103,
            "distance": 8.54,
            "range": 150,
            "damage": {"low": 30, "high": 40},
        }
        frame = {
            "t": 111 + i,
            "actor": {"id": "juggernaut", "x": 100, "y": 100},
            "allies": [],
            "enemies": [],
            "creeps": [],
            "unexpected": "FUTURE-SECRET",
        }
        key = [f"synthetic-{i}", 111 + i, "fake-target"]
        rows.append(
            {
                "key": key,
                "verdict": VERDICTS[i // 2],
                "mode": ("melee", "ranged")[i % 2],
                "match": i,
                "scene": project({"team": 2}, frame, target, {"juggernaut": "主宰"}),
                "replay": {
                    "headline": "合成时序结论",
                    "detail": "FUTURE-SECRET",
                    "assumptions": ["仅测试"],
                    "timeline": [],
                },
            }
        )
    return rows


def test_selected_cases_repeatably_cover_six_distinct_matches():
    rows = fixture_rows()
    picked = select(rows)
    assert picked == select(list(reversed(rows)))
    assert len({r["match"] for r in picked}) == 6
    assert {(r["verdict"], r["mode"]) for r in picked} == {
        (v, m) for v in VERDICTS for m in ("melee", "ranged")
    }
    for row in rows:
        row["match"] = 1
    with pytest.raises(ValueError, match="六场"):
        select(rows)


def test_only_observed_enemies_contribute_positions():
    frame = {
        "t": 110,
        "actor": {"id": "hero", "x": 0, "y": 0},
        "allies": [],
        "creeps": [],
        "enemies": [
            {
                "id": "one",
                "status": "missing",
                "x": 999,
                "y": 999,
                "last": {"t": 100, "x": 2, "y": 3},
            },
            {"id": "two", "status": "missing", "last": {"t": 111, "x": 2, "y": 4}},
        ],
    }
    target = fixture_rows()[0]["scene"]["target"] | {"damage": {"low": 3, "high": 4}}
    contacts = project({"team": 2}, frame, target, {})["contacts"]
    assert contacts == [{"name": "one", "age": 10, "x": 2, "y": 3}, {"name": "two", "age": None}]


def test_no_reveal_until_six_committed_answers_and_immutable_resumption(tmp_path):
    path = tmp_path / "answers.sqlite3"
    rows = select(fixture_rows())
    s = Session(path, "test", rows)
    answer = {"step": "answer", "action": "测试动作", "reason": "测试原因", "change": "测试条件"}
    with pytest.raises(ValueError):
        s.submit({**answer, "position": 0, "reason": ""})
    for i in range(6):
        with pytest.raises(ValueError, match="导出"):
            s.export()
        assert "FUTURE-SECRET" not in str(s.state()) and "key" not in s.state()
        with pytest.raises(ValueError):
            s.submit({"step": "feedback", "position": 0, "reflection": "提前作答"})
        s.submit({**answer, "position": i})
        with pytest.raises(ValueError):
            s.submit({**answer, "position": i})
    resumed = Session(path, "test", rows)
    assert resumed.state()["replay"]["detail"] == "FUTURE-SECRET"
    with pytest.raises(ValueError, match="另一组"):
        Session(path, "different", rows)
    for i in range(6):
        with pytest.raises(ValueError, match="导出"):
            resumed.export()
        resumed.submit({"step": "feedback", "position": i, "reflection": "合成测试"})
    assert s.state()["step"] == "done"
    assert s.export()["feedback_count"] == s.export()["answer_count"] == 6


def test_concurrent_submits_keep_first_answer(tmp_path):
    session = Session(tmp_path / "results.db", "test", select(fixture_rows()))

    def submit(action):
        try:
            session.submit(
                dict(step="answer", position=0, action=action, reason="测试", change="测试")
            )
            return True
        except ValueError:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(submit, ["a", "b"])) == 1
    assert session.state()["position"] == 1
