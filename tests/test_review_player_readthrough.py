import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from http.client import HTTPConnection
from pathlib import Path
from threading import Thread

import pytest

from dota_items.workflow import review_player_server as server
from dota_items.workflow.review_player_scoring import blank_sheet, score_summary
from dota_items.workflow.review_player_session import ReadingSession

RULES = json.loads(
    (Path(__file__).parents[1] / "configs/acceptance/review-player-readthrough.json").read_bytes()
)


@contextmanager
def running(tmp_path, monkeypatch):
    clip = {
        "clip_id": "a",
        "decision_key": {"t": 17, "hero": "hero", "match": "private"},
        "change_conditions": ["example"],
        "conditions": [],
        "model_readings": [],
        "reasons": [{"observed_at": None, "text": "hidden"}, {"observed_at": 17, "text": "fact"}],
    }
    source = {
        "review.json": json.dumps({"clips": [clip, dict(clip, clip_id="b")]}).encode(),
        "app.js": b'const heroNames = Object.freeze({"hero":"Hero",});',
        "style.css": b"",
        "after-action/a.json": b'{"action":null}',
        "after-outcome/a.json": b'{"observations":[]}',
    }
    reads = []

    def read(_, path):
        reads.append(path)
        return source[path]

    monkeypatch.setattr(server, "original_file", read)
    session = ReadingSession(tmp_path, "one-pack", ["a", "b"])
    with server.make_player_server(0, session, 0) as http:
        thread = Thread(target=http.serve_forever)
        thread.start()
        try:

            def request(path, body=None, **headers):
                with closing(HTTPConnection("127.0.0.1", http.server_port)) as client:
                    client.request(
                        "GET" if body is None else "POST",
                        path,
                        None if body is None else json.dumps(body),
                        {"Content-Type": "application/json", **headers},
                    )
                    response = client.getresponse()
                    data = response.read()
                    return response.status, json.loads(data) if data else None

            yield request, reads
        finally:
            http.shutdown()
            thread.join()


def test_single_case_blind_and_ordered(tmp_path, monkeypatch):
    with running(tmp_path, monkeypatch) as (request, reads):
        code, view = request("/review.json")
        assert code == 200 and [r["clip_id"] for r in view["clips"]] == ["a"]
        assert not any(word in json.dumps(view) for word in ("private", "example", "hidden"))
        assert request("/after-action/b.json")[0] == 404
        assert request("/scorecard.json")[0] == 404
        assert request("/after-outcome/a.json")[0] == request("/after-action/a.json")[0] == 409
        assert request("/action", {"number": 1})[0] == 409
        body = {"number": 1, "answers": [" x ", "y", "z"]}
        assert request("/lock", body, Origin="http://example.org")[0] == 403
        assert request("/lock", body, Host="example.org")[0] == 403
        assert request("/lock", body)[1]["answers"] == body["answers"]
        assert request("/lock", body)[0] == 409
        assert request("/action", {"number": 1})[0] == 409
        assert request("/clarify", {"number": 1, "answers": ["u", "v"]})[1]["stage"] == "clarified"
        assert request("/outcome", {"number": 1})[0] == 409
        assert request("/action", {"number": 1})[1]["stage"] == "action"
        assert request("/after-outcome/a.json")[0] == 409
        assert not any(path.startswith("after-") for path in reads)
        assert request("/after-action/a.json") == (200, {"action": None})
        assert request("/outcome", {"number": 1})[1]["stage"] == "outcome"
        assert request("/after-outcome/a.json") == (200, {"observations": []})
        assert request("/next", {"number": 1})[1]["number"] == 2
        assert request("/after-action/a.json")[0] == 404
        assert request("/lock", body)[0] == 409


def test_first_lock_survives_race_restart_and_pack_mismatch(tmp_path):
    session = ReadingSession(tmp_path, "id", ["a"])
    body = {"number": 1, "answers": [" A ", "B", "C"]}
    with pytest.raises(ValueError):
        session.transition("lock", {**body, "answers": ["A", " ", "C"]})

    def attempt(_):
        try:
            session.transition("lock", body)
            return 1
        except ValueError:
            return 0

    with ThreadPoolExecutor(2) as pool:
        assert sum(pool.map(attempt, range(2))) == 1
    assert ReadingSession(tmp_path, "id", ["a"]).current()["answers"] == body["answers"]
    with pytest.raises(ValueError):
        ReadingSession(tmp_path, "other", ["a"])


def test_scores_require_verbatim_eligible_round_and_two_independent_gates():
    sheet = blank_sheet("id", 8, RULES)
    records = [
        {"number": i, "first": ["a", "b", "c"], "follow_up": ["d", "e"], "stage": "done"}
        for i in range(1, 9)
    ]

    def result():
        return score_summary(sheet, records, RULES, "id")

    assert result()["passed"] is None and result()["points_on_scored_items"] is None
    for i, case in enumerate(sheet["cases"]):
        for k, mark in case["marks"].items():
            mark.update(
                point=int(k != "switch_condition" or i >= 6),
                evidence=[{"round": "first", "question": 1, "quote": "a"}],
                location_note="test",
            )
    assert result()["passed"] and result()["points_on_scored_items"] == 26
    assert result()["by_item"]["switch_condition"]["points"] == 2
    mark = sheet["cases"][0]["marks"]["risk_gate"]
    mark.update(point=0, evidence=[])
    assert not result()["passed"]
    mark.update(point=1, evidence=[{"round": "follow_up", "question": 2, "quote": "e"}])
    records[0]["stage"] = "locked"
    assert result()["passed"] is None
    mark["evidence"][0]["quote"] = "fabricated"
    with pytest.raises(ValueError):
        result()
    mark["evidence"][0]["quote"] = "e"
    sheet["cases"][0]["marks"]["switch_condition"]["evidence"] = mark["evidence"]
    with pytest.raises(ValueError):
        result()
