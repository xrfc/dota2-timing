import json

import pytest

from dota_items.workflow import review_player_map_pack as pack


def payloads():
    image = b"sample terrain bytes"
    files = {name: b"asset" for name in pack.FILES}
    files.update(
        {
            "terrain.png": image,
            "terrain.json": pack.encoded({"png_sha256": pack.sha(image)}),
            "frames.json": pack.encoded({"a": {}, "b": {}}),
            "provenance.json": b'{"private":"only for the facilitator"}',
        }
    )
    return files


def test_freeze_retry_reordering_and_private_files(tmp_path):
    target = tmp_path / "edition"
    files = payloads()
    edition = pack.publish_edition(target, "parent", ["a", "b"], files)
    resumed = pack.publish_edition(target, "parent", ["a", "b"], files)
    assert edition == resumed
    assert set(edition.frames) == {"a", "b"}
    assert all("private" not in str(content) for content in edition.assets.values())
    assert "/frames.json" not in edition.assets
    assert "/provenance.json" not in edition.assets
    assert edition.assets["/terrain.png"] == ("image/png", files["terrain.png"])
    with pytest.raises(ValueError):
        pack.open_edition(target, "parent", ["b", "a"])
    with pytest.raises(ValueError):
        pack.open_edition(target, "other", ["a", "b"])
    # A different rendering cannot overwrite a frozen edition.
    with pytest.raises(OSError):
        pack.publish_edition(target, "parent", ["a", "b"], dict(files, **{"map.js": b"changed"}))
    (target / "terrain.png").write_bytes(b"changed")
    with pytest.raises(ValueError, match="terrain.png"):
        pack.open_edition(target, "parent", ["a", "b"])


def test_invalid_freeze_does_not_publish_a_partial_pack(tmp_path):
    target = tmp_path / "edition"
    files = payloads()
    files["terrain.json"] = json.dumps({"png_sha256": "miss"}).encode()
    with pytest.raises(ValueError):
        pack.publish_edition(target, "parent", ["a", "b"], files)
    assert not target.exists()
    assert pack.publish_edition(target, "parent", ["a", "b"], payloads()).identity


def test_map_page_uses_map_before_question_driver_and_preserves_legacy_page():
    original = (pack.UI / "index.html").read_bytes()
    mapped = pack.map_page()
    assert b"map.js" not in original and b"map.css" not in original
    assert mapped.index(b"map.js") < mapped.index(b"player.js")
    assert mapped.count(b"map.css") == 1
