"""Check the coaching options using only the frozen public observations."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from dota_items.data.decision_options import guide
from dota_items.workflow.decision_match import MatchBook


def test_match_guidance_uses_observed_positions_and_available_time():
    node = shutil.which("node")
    if node is None:
        pytest.skip("JS guidance checks require Node.js")
    observations = [dict(item=row["item"], state=row["state"]) for _, row in MatchBook().freeze()]
    assert len(observations) == 160
    subprocess.run(
        [node, Path(__file__).with_name("decision_match_guide.cjs")],
        input=json.dumps(dict(rows=observations, options=guide())).encode(),
        check=True,
        timeout=15,
    )
