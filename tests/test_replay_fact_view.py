"""Privacy and HTML boundaries of the standalone replay observation renderer."""

import base64
import hashlib
import json
from copy import deepcopy
from html.parser import HTMLParser
from pathlib import Path

import pytest

from dota_items.data.replay_fact_view import render_report

ASSETS = Path(__file__).resolve().parents[1] / "scripts/replay_fact_report_assets"


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.tags = []
        self.scripts = []
        self.styles = []
        self.policy = None
        self.active = None
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        attrs = dict(attrs)
        if tag == "script":
            self.scripts.append({"attrs": attrs, "text": ""})
            self.active = self.scripts[-1]
        elif tag == "style":
            self.styles.append({"text": ""})
            self.active = self.styles[-1]
        elif tag == "meta" and attrs.get("http-equiv") == "Content-Security-Policy":
            self.policy = attrs["content"]

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.active = None

    def handle_data(self, data):
        if self.active is not None:
            self.active["text"] += data

    @property
    def data(self):
        return json.loads(self.scripts[0]["text"])


@pytest.fixture
def document():
    return {
        "schema": "replay-facts/1",
        "purpose": "engineering_fact_review",
        "match_id": 123,
        "patch": "7.42a",
        "game_build": 6999,
        "duration": 60,
        "checkpoint_seconds": 60,
        "omniscient": True,
        "observer_safe": False,
        "training_allowed": False,
        "action_advice_allowed": False,
        "scoring_allowed": False,
        "coverage": {"expected_rows": 61, "state_rows": 61, "extras_rows": 61},
        "heroes": [
            {
                "player_id": 0,
                "hero": "npc_dota_hero_axe",
                "team": 2,
                "checkpoints": [{"t": 0, "hp": 300, "mana": None, "cash_balance": -1}],
                "level_changes": [{"previous_t": 2, "t": 3, "from": 1, "to": 2}],
            }
        ],
    }


def render(document):
    return render_report(
        document,
        javascript=(ASSETS / "app.js").read_text(),
        stylesheet=(ASSETS / "style.css").read_text(),
    )


def test_only_display_fields_are_exported_without_mutating_document(document):
    secret = "PRIVATE_PLAYER_7654321"
    document["account_id"] = secret
    document["player_name"] = secret
    hero = document["heroes"][0]
    hero.update(account_id=secret, player_name=secret)
    point = hero["checkpoints"][0]
    point.update(account_id=secret, pos=[123, 456], items={"0": "item_boots", "account_id": secret})
    hero["missing_fields"] = {"hp": 2, "account_id": secret}
    document["coverage"]["account_id"] = secret
    document["diagnostics"] = {
        "quality_summary": {"status": "passed", "errors": [secret], "account_id": secret},
        "missing_fields": {"mana": 1, "player_name": secret},
    }
    document["provenance"] = {
        "manifest": {"path": "reports/bundle.json", "sha256": "abc", "account_id": secret},
        "sources": [{"role": "state", "path": "state.gz", "sha256": "def", "player_name": secret}],
        "producer": {"schema": "producer/1", "account_id": secret},
        "integrity_and_quality_verified": True,
        "source_kind": "replay-bundle/1",
    }
    original = deepcopy(document)
    output = render(document)
    data = Page(output).data
    assert document == original
    assert secret not in output
    assert "account_id" not in output and "player_name" not in output
    assert "pos" not in data["heroes"][0]["checkpoints"][0]
    assert data["heroes"][0]["checkpoints"][0]["items"] == {"0": "item_boots"}
    assert data["diagnostics"]["quality_summary"]["error_count"] == 1
    assert data["provenance"]["integrity_and_quality_verified"] is True


def test_hostile_strings_cannot_escape_json_script_or_add_html(document):
    attack = '</script><img src=x onerror="alert(1)">&\u2028\u2029'
    document["heroes"][0]["hero"] = attack
    document["heroes"][0]["checkpoints"][0]["items"] = {"0": attack}
    document["provenance"] = {"manifest": {"path": attack}}
    page = Page(render(document))
    assert len(page.scripts) == 2
    assert len(page.styles) == 1
    assert "img" not in page.tags
    assert attack not in page.scripts[0]["text"]
    assert page.data["heroes"][0]["hero"] == attack
    assert page.data["heroes"][0]["checkpoints"][0]["items"]["0"] == attack
    assert page.data["provenance"]["manifest"]["path"] == attack
    assert "\\u2028" in page.scripts[0]["text"]


def test_null_negative_values_and_absent_provenance_stay_distinct(document):
    page = Page(render(document))
    point = page.data["heroes"][0]["checkpoints"][0]
    assert point["mana"] is None
    assert point["cash_balance"] == -1
    assert point["items"] is None
    assert page.data["provenance"] is None
    assert page.data["diagnostics"]["quality_summary"]["error_count"] is None
    document["heroes"] = []
    assert Page(render(document)).data["heroes"] == []


def test_explicit_assets_are_embedded_and_exactly_authorized_by_offline_csp(document):
    page = Page(render(document))
    javascript = (ASSETS / "app.js").read_text()
    stylesheet = (ASSETS / "style.css").read_text()
    assert page.scripts[1]["text"] == javascript
    assert page.styles[0]["text"] == stylesheet
    for asset in (javascript, stylesheet):
        digest = base64.b64encode(hashlib.sha256(asset.encode()).digest()).decode()
        assert "'sha256-" + digest + "'" in page.policy
    assert "default-src 'none'" in page.policy
    assert "connect-src 'none'" in page.policy
    assert all("src" not in script["attrs"] for script in page.scripts)
    assert "现金余额 ≠ 收入" in render(document)
    assert "装备槽位变化 ≠ 购买事件" in render(document)


@pytest.mark.parametrize(
    "field,value",
    [
        ("schema", "other/1"),
        ("purpose", "training"),
        ("omniscient", False),
        ("observer_safe", True),
        ("training_allowed", True),
        ("action_advice_allowed", True),
        ("scoring_allowed", True),
    ],
)
def test_renderer_refuses_promoted_capabilities(document, field, value):
    document[field] = value
    with pytest.raises(ValueError, match="closed capabilities"):
        render(document)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), True, "unknown"])
def test_non_numeric_display_values_are_not_silently_coerced(document, value):
    document["heroes"][0]["checkpoints"][0]["hp"] = value
    with pytest.raises(ValueError, match="display number"):
        render(document)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"javascript": "</ScRiPt>"},
        {"stylesheet": "</STYLE >"},
    ],
)
def test_asset_closing_tags_are_rejected(document, kwargs):
    assets = {"javascript": "", "stylesheet": "", **kwargs}
    with pytest.raises(ValueError, match="HTML closing tag"):
        render_report(document, **assets)


def test_reference_fields_are_explicit_and_bad_pointers_refused(document):
    point = document["heroes"][0]["checkpoints"][0]
    point["source_ref"] = {
        "role": "state",
        "t": 0,
        "data_row_index": 0,
        "pointer": "/heroes/7",
        "player_name": "private-name",
    }
    assert "private-name" not in render(document)
    point["source_ref"]["pointer"] = "/account_id"
    with pytest.raises(ValueError, match="source reference"):
        render(document)
