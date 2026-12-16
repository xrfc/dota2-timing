"""Cross-check the independent calculators against the stable public vocabulary."""

import json
import shutil
import subprocess
from copy import deepcopy
from pathlib import Path

import pytest
from test_decision_service import running_service
from test_review_casebook import cli

from dota_items.contracts import decision_match as wire
from dota_items.data.decision_match_ranking import rank
from dota_items.data.decision_match_scores import blind_metrics
from dota_items.workflow.decision_center import UI
from dota_items.workflow.decision_match import MatchBook

PUBLIC = json.loads((UI / "match-contract-v1.json").read_text(encoding="utf-8"))


def test_schema_order_cohorts_and_clock_including_the_synthetic_pause():
    assert PUBLIC["schema"] == wire.SCHEMA == "carry-journey/1"
    assert PUBLIC["matches"] == list(wire.MATCHES)
    assert [m for m in wire.MATCHES if wire.player(m).observer_team == 3] == [PUBLIC["dire"]]
    assert PUBLIC["route"] == list(wire.ROUTE)
    assert PUBLIC["chapters"] == [
        [topic, second, wire.cohort(index)] for index, (topic, second) in enumerate(wire.CHAPTERS)
    ]
    assert PUBLIC["offsets"] == list(wire.OFFSETS)
    assert PUBLIC["spans"] == list(wire.SPANS)
    assert PUBLIC["actionSeconds"] == wire.ACTION_SECONDS
    assert wire.CUTS == {6, 7, 8, 9, 20, 21, 30, 31}
    for second in (0, 18, 41, 1142, 1143, 1144, 2321):
        time = PUBLIC["clock"]
        for step in (0, 1, 29):
            local = second * time["rate"] + time["origin"] + step
            pause = time["pauseTicks"] if second >= time["pauseAt"] else 0
            assert wire.clock(second, step) == (
                second,
                local,
                local + time["networkOffset"] + pause,
            )
    assert wire.clock(1143)[2] - wire.clock(1142, 29)[2] == 91


def test_each_topic_has_exact_actions_results_and_goal_names():
    assert PUBLIC["primary"] == {k: list(v) for k, v in wire.PRIMARY.items()}
    assert PUBLIC["goals"] == {k: list(v) for k, v in wire.GOALS.items()}
    for label, group in (("commands", wire.ACTION_KINDS), ("results", wire.RESULT_KINDS)):
        assert {k: sorted(v) for k, v in PUBLIC[label].items()} == {
            k: sorted(v) for k, v in group.items()
        }
    for label, kinds in (
        ("common", wire.COMMON_RESULTS),
        ("measured", wire.MEASURED),
        ("directed", wire.DIRECTED),
    ):
        assert sorted(PUBLIC[label]) == sorted(kinds)
    for index, (topic, _, _) in enumerate(PUBLIC["chapters"]):
        for kind in wire.FACTS | wire.COMMANDS | {"away", "rotate", "blind", "unregistered"}:
            assert wire.permits(index, kind, commands=True) == (kind in PUBLIC["commands"][topic])
            assert wire.permits(index, kind, commands=False) == (
                kind in PUBLIC["results"][topic] + PUBLIC["common"]
            )


@pytest.mark.parametrize("invalid", ["blind", "away", "rotate", "escape"])
def test_unsupported_kinds_cannot_enter_summary_or_scoring(invalid):
    book = MatchBook()
    row = next(r for r in book.witnesses(book.freeze(401)) if r[0]["item"]["second"] == 1140)
    p, _, o = row
    event = deepcopy(next(e for e in o["events"] if e["kind"] == "channel"))
    moment = list(wire.clock(1154))
    event.update(
        id=event["id"][:-4] + "7900", kind=invalid, occurred=moment, received=moment, known=moment
    )
    o["events"].append(event)
    o["events"].sort(key=lambda e: (e["known"], e["occurred"], e["id"]))
    with pytest.raises(ValueError, match="not permitted"):
        rank([row])
    with pytest.raises(ValueError, match="not permitted"):
        blind_metrics([p], [row])


def test_browser_vocabulary_and_unknown_conditions_match_the_public_file():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node is required for the independent contract consumer")
    with running_service(cli.make_center_server(0)) as fetch:
        status, _, data = fetch("/match-contract.js")
        assert status == 200
        html = fetch("/match/")[2]
        assert html.index(b"match-contract.js") < html.index(b"match-outcomes.js")
    subprocess.run(
        [node, Path(__file__).with_name("decision_match_protocol.cjs")],
        input=data,
        check=True,
        timeout=20,
    )
