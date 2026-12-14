import importlib.util
import json
from pathlib import Path

import httpx
import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/download_projectile_replays.py"
SPEC = importlib.util.spec_from_file_location("download_projectile_replays", SCRIPT)
download = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(download)


def test_fetch_verifies_prior_download_and_metadata(tmp_path):
    mid = 9133506103
    url = f"http://replay272.valve.net/570/{mid}_1.dem.bz2"
    meta = {"match_id": mid, "replay_url": url}
    requests = []

    def handle(request):
        requests.append(request.url.host)
        if request.url.host == "api.opendota.com":
            return httpx.Response(200, json=meta)
        return httpx.Response(200, content=b"sample archived bytes")

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        download.fetch(client, tmp_path, mid)
        download.fetch(client, tmp_path, mid)
        assert requests == ["api.opendota.com", "replay272.valve.net"]
        (tmp_path / "demos" / f"{mid}.dem.bz2").unlink()
        download.fetch(client, tmp_path, mid)
        assert requests == ["api.opendota.com", "replay272.valve.net", "replay272.valve.net"]
        path = tmp_path / "metadata" / f"{mid}.json"
        path.write_text(json.dumps({**meta, "duration": 1}))
        with pytest.raises(ValueError, match="changed"):
            download.fetch(client, tmp_path, mid)


def test_invalid_plan_is_rejected_before_network():
    plan = {
        "schema": "projectile-flight-plan/1",
        "matches": [
            {"match_id": 9133506103, "split": "development"},
            {"match_id": 9133506103, "split": "validation"},
        ],
    }
    with pytest.raises(ValueError, match="one entry"):
        download.match_ids(plan)
