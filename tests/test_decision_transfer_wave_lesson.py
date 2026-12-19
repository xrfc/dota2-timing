"""Bind the offline lesson's diagrams to the registered, after-answer 008 export."""

import json
import re
from base64 import b64encode
from collections import Counter
from hashlib import sha256
from pathlib import Path

from decision_loopback import cli, running_service

from dota_items.contracts.decision_match import clock
from dota_items.storage import digest
from dota_items.workflow.decision_transfer_audit import transfer_audit

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "learning/exercises/transfer-waves.html"
REGISTER = ROOT / "docs/acceptance/decision-progression-20261217-008/manifest.json"


def projection(report):
    """These exercises have one horizontal lane, at most one pair, and whole-second events."""
    rows = []
    for game in report["games"]:
        for item in game["starts"]:
            if item["topic"] != "wave":
                continue
            state = item["state"]
            second = item["second"]
            guess = item["timing"]
            assert guess["span"] == 30 and guess["wait"] == 0
            assert not item["late"] and item["outcome"] != "conflict"
            evidence = item["witnesses"]
            keys = [event["kind"] for event in evidence]
            assert keys in (
                [],
                ["close"],
                ["join", "opposing"],
                ["join", "opposing", "position"],
            )
            if evidence:
                stamp = evidence[0]["occurred"]
                assert list(clock(stamp[0])) == stamp and second < stamp[0] <= second + 30
                assert all(e["occurred"] == e["received"] == e["known"] == stamp for e in evidence)
            if keys == ["close"]:
                assert item["complete"] and stamp[0] == second + 30
            if "join" in keys:
                assert all(
                    e["batch"] == state["batch"] + 1 and e["site"] == "lane" for e in evidence
                )
                assert evidence[0]["target"] != evidence[1]["target"]
            if not evidence:
                assert item["observer"] == "missing" and not item["complete"]
            front = state["sites"]["front"] if state["xy"] else None
            points = [state["xy"], *(e["xy"] for e in evidence)]
            assert all(xy[1] == front[1] for xy in points if xy)
            rows.append(
                dict(
                    match=item["match_id"],
                    second=second,
                    offset=item["offset"],
                    team=item["team"],
                    batch=state["batch"],
                    hero=state["xy"],
                    front=front,
                    speed=state["speed"],
                    eta=state["wave_eta"],
                    travel=guess["paths"][0]["duration"] if guess["paths"] else None,
                    prediction=guess["prediction"],
                    outcome=item["outcome"],
                    complete=item["complete"],
                    evidence=[[e["kind"], e["occurred"][0], e["xy"], e["id"]] for e in evidence],
                )
            )
    return rows


def test_lesson_projects_exactly_the_registered_windows_without_imputing_later_evidence():
    report = transfer_audit(details=True)
    manifest = json.loads(REGISTER.read_bytes())
    (checksum,) = [
        v for k, v in manifest["commands"].items() if k.endswith(" transfer-audit --details")
    ]
    page = PAGE.read_text(encoding="utf-8")
    assert digest(report) == checksum and checksum in page
    (data,) = re.findall(r'<script id="records" type="application/json">(.*?)</script>', page, re.S)
    records = json.loads(data)
    assert len(records) == 96 and records == projection(report)
    assert [(q["match"], q["second"]) for q in records] == [
        (m, s) for m in range(501, 525) for s in (46, 47, 2140, 2141)
    ]
    assert [q["offset"] for q in records] == [0, 1] * 48
    # Check the teaching points straight from the coordinates and event clocks.
    observed = Counter()
    for q in records:
        events = q["evidence"]
        if len(events) == 3:
            (_, t, ally, _), (_, _, target, _), (_, _, hero, _) = events
            assert abs(ally[0] - target[0]) <= 250
            expected = "yes" if abs(hero[0] - target[0]) <= 500 else "no"
            if not q["offset"] and expected != q["prediction"]:
                observed[(q["prediction"], t - q["second"] - q["eta"])] += 1
        else:
            expected = "no" if len(events) == 1 else "unknown"
        assert q["outcome"] == expected
    assert observed["yes", 0] == 4
    assert sum(n for (guess, _), n in observed.items() if guess == "yes") == 18
    assert observed["no", -4] == 2


def test_lesson_is_a_separate_offline_asset():
    text = PAGE.read_text(encoding="utf-8")
    assert "default-src 'none'" in text
    for tag in ("script", "style"):
        (block,) = re.findall(f"<{tag}>(.*?)</{tag}>", text, re.S)
        fingerprint = b64encode(sha256(block.encode()).digest()).decode()
        assert f"{tag}-src 'sha256-{fingerprint}'" in text
    assert not re.search(r"<(?:script|img|iframe) [^>]*src=", text)
    with running_service(cli.make_center_server(0)) as fetch:
        for prefix in ("/", "/transfer/", "/match/", "/learning/exercises/"):
            assert fetch(prefix + PAGE.name)[0] == 404
