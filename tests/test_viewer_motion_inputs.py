import hashlib
from pathlib import Path

import pytest

from dota_items.experiments.awareness import viewer_motion


@pytest.mark.parametrize("mid", [True, 0, -1, 9103393259.0, "9103393259"])
def test_only_explicit_match_id(tmp_path, mid):
    with pytest.raises(ValueError, match="Positive integer"):
        viewer_motion.run(mid, tmp_path / "output")


def test_refuses_existing_output(tmp_path):
    with pytest.raises(ValueError, match="already exists"):
        viewer_motion.run(9103393259, tmp_path)


def test_verify_revision_and_all_historical_producer_hashes(monkeypatch):
    def cat_file(args, *, cwd):
        assert args[:4] == ["git", "--no-replace-objects", "cat-file", "blob"]
        assert cwd == viewer_motion.ROOT
        commit, name = args[-1].split(":")
        assert commit == viewer_motion.LIFECYCLE_COMMIT
        return Path(name).name.encode()

    monkeypatch.setattr(viewer_motion.subprocess, "check_output", cat_file)
    digests = {
        n: hashlib.sha256(Path(n).name.encode()).hexdigest()
        for n in viewer_motion.HISTORICAL_PRODUCERS
    }
    inventory = {str(viewer_motion.ROOT / n): v for n, v in digests.items()}
    assert viewer_motion._historical_sources(inventory) == digests
    inventory.popitem()
    with pytest.raises(ValueError, match="producer mismatch"):
        viewer_motion._historical_sources(inventory)
