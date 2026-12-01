"""Publication keeps real pins/receipts with tiny replay read-session substitutes.

The real bundle decoder and quality verifier have separate tests. Here both
producer discovery and bundle sessions are small, while spec validation, U133,
EvidencePins, projection, HTML rendering and atomic publication remain real.
"""

import copy
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from dota_items.data.awareness_split import is_holdout
from dota_items.workflow import replay_fact_report as report


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True) + "\n")
    return ref(path)


def ref(path):
    return {"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def load(path):
    return json.loads(path.read_text())


def small_rows():
    heroes = [
        {
            "player_id": player,
            "hero": f"npc_dota_hero_fixture_{player}",
            "team": 2 if player < 5 else 3,
            "level": 1,
            "hp": 500,
            "max_hp": 600,
            "mana": 100,
            "max_mana": 200,
            "life_state": 0,
            "pos": [100 + player, 200],
            "reliable_gold": 20,
            "unreliable_gold": 35,
            "items": {"0": {"name": "item_boots"}},
        }
        for player in range(10)
    ]
    return {
        "state": [{"t": second, "heroes": copy.deepcopy(heroes)} for second in (0, 1)],
        "extras": [
            {"t": second, "creeps": [], "watchers": [], "outposts": [], "scan": {}}
            for second in (0, 1)
        ],
    }


@pytest.fixture
def fixture(tmp_path, monkeypatch):
    root = tmp_path / "repository"
    for name in report.PRODUCER_FILES:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("/* pinned producer fixture */\n")
    (root / report.ASSETS[0]).write_text("'use strict';\n")
    (root / report.ASSETS[1]).write_text("body { color: #123; }\n")
    compat = tmp_path / "compat"
    parser_source = compat / "gem/parser.py"
    parser_source.parent.mkdir(parents=True)
    parser_source.write_text("# compatibility fixture\n")
    parser_manifest = write(
        compat / "manifest.json", {"patched": {"parser.py": ref(parser_source)["sha256"]}}
    )
    producer_source = root / "current-parser-producer.py"
    producer_source.write_text("# current producer fixture\n")
    producer = {
        "schema": "replay-processing-producer/1",
        "sources": {"current": ref(producer_source)},
        "parser": {
            "schema": "replay-parser-identity/1",
            "compat_path": str(compat),
            "manifest_sha256": parser_manifest["sha256"],
        },
    }
    available = [mid for mid in range(100, 140) if not is_holdout(mid)]
    h = SimpleNamespace(
        root=root,
        compat=compat,
        producer=producer,
        producer_source=producer_source,
        parser_source=parser_source,
        references=[],
        events=[],
        producer_calls=0,
        producer_drift=False,
        fail_verify=False,
        output=tmp_path / "output",
        spec_path=tmp_path / "spec.json",
    )
    for mid in available[:2]:
        bundle = tmp_path / str(mid)
        metadata_ref = write(bundle / "metadata.json", {"match_id": mid})
        artifacts = {}
        source_documents = {
            **small_rows(),
            "raw": {"not_projected": True},
            "normalized": {"players": []},
        }
        for role, rows in source_documents.items():
            anchor = write(bundle / f"{role}.json", rows)
            artifacts[role] = {"path": f"{role}.json", "compressed_sha256": anchor["sha256"]}
        manifest = {
            "schema": "replay-bundle/1",
            "producer": copy.deepcopy(producer),
            "identity": {"match_id": mid, "source_references": [metadata_ref]},
            "artifacts": artifacts,
            "quality": {
                "status": "passed",
                "adapter_issues": [],
                "errors": [],
                "parser": {"game_build": 6999},
                "base": {"metadata_duration": 1},
                "state": {
                    "excluded_rows": 0,
                    "field_missing": {"hero.hp": 0, "ability.name": 0},
                },
                "extras": {"excluded_rows": 0, "field_missing": {}},
            },
        }
        manifest_ref = write(bundle / "manifest.json", manifest)
        h.references.append(
            {
                "schema": "replay-bundle-reference/1",
                "match_id": mid,
                "patch": "7.42a",
                "bundle": str(bundle),
                "manifest_sha256": manifest_ref["sha256"],
                "training_allowed": False,
            }
        )
    h.spec = {
        "schema": "replay-fact-report-spec/1",
        "patch": "7.42a",
        "game_build": 6999,
        "compat": str(compat),
        "references": copy.deepcopy(h.references),
        "checkpoint_seconds": 60,
    }

    def current(compat_path):
        assert compat_path == compat
        h.producer_calls += 1
        value = copy.deepcopy(h.producer)
        if h.producer_drift and h.producer_calls > 1:
            value["runtime_version"] = "changed"
        return value

    class Session:
        def __init__(self, reference, manifest, expected):
            self.reference = reference
            self.manifest = manifest
            self.expected = expected
            self.completed = set()
            self.mid = reference["match_id"]

        def receipt(self):
            return {
                "schema": "replay-consumer-input/1",
                "reference": self.reference,
                "producer": self.expected,
                "game_build": self.manifest["quality"]["parser"]["game_build"],
                "duration": self.manifest["quality"]["base"]["metadata_duration"],
                "training_allowed": False,
            }

        def rows(self, role):
            h.events.append(("rows", self.mid, role))

            def consume():
                yield from load(Path(self.reference["bundle"]) / f"{role}.json")
                self.completed.add(role)
                h.events.append(("exhausted", self.mid, role))

            return consume()

        def verify(self):
            assert self.completed == {"state", "extras"}
            h.events.append(("verified", self.mid))
            if h.fail_verify:
                raise ValueError("Session verification failed")
            return self.receipt()

    def open_input(reference, **options):
        h.events.append(("open", reference["match_id"]))
        assert options["match_id"] == reference["match_id"]
        assert options["allowed_patches"] == ("7.42a",)
        assert options["match_allowed"](reference["match_id"]) is True
        assert options["expected_producer"] == h.producer
        manifest = load(Path(reference["bundle"]) / "manifest.json")
        if manifest["producer"] != options["expected_producer"]:
            raise ValueError("Manifest producer differs from independently expected producer")
        return Session(reference, manifest, options["expected_producer"])

    monkeypatch.setattr(report, "current_producer", current)
    monkeypatch.setattr(report, "open_bundle_input", open_input)
    h.save_spec = lambda: write(h.spec_path, h.spec)
    h.publish = lambda: report.publish_report(h.save_spec(), h.output, repository_root=root)
    h.read = lambda **kwargs: report.read_report(
        ref(h.output / "receipt.json"), repository_root=root, **kwargs
    )
    return h


def change_manifest(h, index, change):
    reference = h.spec["references"][index]
    path = Path(reference["bundle"]) / "manifest.json"
    value = load(path)
    change(value)
    reference["manifest_sha256"] = write(path, value)["sha256"]


def test_publish_and_strict_read_exhaust_both_channels_and_pin_closure(fixture):
    h = fixture
    h.spec["references"].reverse()
    result = h.publish()
    mids = sorted(reference["match_id"] for reference in h.references)
    assert result["matches"] == mids
    assert {p.name for p in h.output.iterdir()} == {
        "receipt.json",
        "index.html",
        *(f"{mid}.{suffix}" for mid in mids for suffix in ("json", "html")),
    }
    for mid in mids:
        assert h.events.index(("verified", mid)) > h.events.index(("exhausted", mid, "extras"))
        assert h.events.index(("verified", mid)) > h.events.index(("exhausted", mid, "state"))
    receipt = load(h.output / "receipt.json")
    expected_pins = {
        h.spec_path,
        h.producer_source,
        h.parser_source,
        h.compat / "manifest.json",
        *(h.root / name for name in report.PRODUCER_FILES),
        *(
            Path(r["bundle"]) / name
            for r in h.references
            for name in (
                "metadata.json",
                "manifest.json",
                "state.json",
                "extras.json",
                "raw.json",
                "normalized.json",
            )
        ),
    }
    assert set(receipt["used_files"]) == {str(path) for path in expected_pins}
    assert all(
        receipt[key] is False
        for key in ("training_allowed", "action_advice_allowed", "scoring_allowed", "observer_safe")
    )
    documents = h.read()
    assert [d["match_id"] for d in documents] == mids
    assert documents[0]["heroes"][0]["checkpoints"][0]["cash_balance"] == 55
    assert documents[0]["diagnostics"]["quality_summary"]["core_missing"]
    assert documents[0]["provenance"]["integrity_and_quality_verified"] is True


@pytest.mark.parametrize("damage", ["holdout", "patch", "duplicate", "build", "training"])
def test_entire_spec_is_preflighted_before_producer_or_any_bundle(fixture, damage):
    h = fixture
    second = h.spec["references"][1]
    if damage == "holdout":
        second["match_id"] = next(mid for mid in range(100, 140) if is_holdout(mid))
    elif damage == "patch":
        second["patch"] = "7.42"
    elif damage == "duplicate":
        second["match_id"] = h.spec["references"][0]["match_id"]
    elif damage == "build":
        h.spec["game_build"] = 6993
    else:
        second["training_allowed"] = True
    with pytest.raises(ValueError):
        h.publish()
    assert h.events == [] and h.producer_calls == 0
    assert not h.output.exists()


def test_all_manifest_builds_are_preflighted_before_any_bundle_payload(fixture):
    h = fixture
    change_manifest(h, 1, lambda m: m["quality"]["parser"].update(game_build=6993))
    with pytest.raises(ValueError, match="build|Build"):
        h.publish()
    assert h.events == []
    assert h.producer_calls == 0
    assert not h.output.exists()


def test_manifest_producer_cannot_supply_its_own_expected_identity(fixture):
    h = fixture
    change_manifest(h, 0, lambda m: m["producer"].update(schema="forged-producer/1"))
    with pytest.raises(ValueError, match="producer"):
        h.publish()
    assert not h.output.exists()


def test_channels_must_verify_after_exhaustion_before_publication(fixture):
    h = fixture
    h.fail_verify = True
    with pytest.raises(ValueError, match="Session verification failed"):
        h.publish()
    assert any(event[0] == "verified" for event in h.events)
    assert not h.output.exists()


def test_current_producer_identity_is_rechecked(fixture):
    h = fixture
    h.producer_drift = True
    with pytest.raises(ValueError, match="producer changed"):
        h.publish()
    assert not h.output.exists()


@pytest.mark.parametrize(
    "kind", ["artifact", "unprojected_artifact", "metadata", "parser", "asset", "workflow"]
)
def test_pinned_input_drift_during_rendering_prevents_publication(fixture, monkeypatch, kind):
    h = fixture
    target = {
        "artifact": Path(h.references[0]["bundle"]) / "extras.json",
        "unprojected_artifact": Path(h.references[0]["bundle"]) / "raw.json",
        "metadata": Path(h.references[0]["bundle"]) / "metadata.json",
        "parser": h.parser_source,
        "asset": h.root / report.ASSETS[0],
        "workflow": h.root / "src/dota_items/workflow/replay_fact_report.py",
    }[kind]
    real_render = report.render_report

    def rendering(*args, **kwargs):
        value = real_render(*args, **kwargs)
        target.write_bytes(target.read_bytes() + b" ")
        return value

    monkeypatch.setattr(report, "render_report", rendering)
    with pytest.raises(ValueError, match="changed before publication"):
        h.publish()
    assert not h.output.exists()
    assert not list(h.output.parent.glob(".replay-facts-*"))


@pytest.mark.parametrize("damage", ["json", "html", "capability", "closure", "exclusion"])
def test_rehashing_outputs_or_receipt_cannot_change_facts_or_grant_permission(fixture, damage):
    h = fixture
    h.publish()
    receipt_path = h.output / "receipt.json"
    receipt = load(receipt_path)
    mid = h.references[0]["match_id"]
    if damage in ("json", "html"):
        name = f"{mid}.{damage}"
        path = h.output / name
        if damage == "json":
            value = load(path)
            value["heroes"][0]["checkpoints"][0]["cash_balance"] = 999999
            write(path, value)
        else:
            path.write_text(path.read_text() + "<p>invented advice</p>")
        receipt["output_sha256"][name] = ref(path)["sha256"]
    elif damage == "capability":
        receipt["training_allowed"] = True
    elif damage == "closure":
        receipt["used_files"].pop(str(h.root / report.ASSETS[0]))
    else:
        receipt["exclusion_policy"]["holdout_percent"] = 0
    write(receipt_path, receipt)
    with pytest.raises(ValueError, match="closure mismatch"):
        h.read()


def test_reader_rejects_any_unlisted_page(fixture):
    h = fixture
    h.publish()
    (h.output / "extra.html").write_text("unexpected page")
    with pytest.raises(ValueError, match="inventory differs"):
        h.read()


def test_reader_rejects_output_symlink_even_with_matching_bytes(fixture, tmp_path):
    h = fixture
    h.publish()
    path = h.output / "index.html"
    copy_path = tmp_path / "index-copy.html"
    copy_path.write_bytes(path.read_bytes())
    path.unlink()
    path.symlink_to(copy_path)
    with pytest.raises(ValueError, match="canonical|symbolic"):
        h.read()


def test_reader_rechecks_source_bytes_after_publication(fixture):
    h = fixture
    h.publish()
    artifact = Path(h.references[0]["bundle"]) / "state.json"
    artifact.write_bytes(artifact.read_bytes() + b" ")
    with pytest.raises(ValueError, match="digest mismatch"):
        h.read()


def test_unsupported_consumer_purpose_is_rejected_before_any_read(tmp_path):
    with pytest.raises(ValueError, match="cannot grant"):
        report.read_report(
            {"path": str(tmp_path / "absent.json"), "sha256": "a" * 64},
            repository_root=tmp_path,
            purpose="training",
        )


def test_existing_output_is_not_overwritten_or_read(fixture):
    h = fixture
    h.output.mkdir()
    sentinel = h.output / "keep.txt"
    sentinel.write_text("existing result")
    with pytest.raises(ValueError, match="already exists"):
        h.publish()
    assert sentinel.read_text() == "existing result"
    assert h.events == [] and h.producer_calls == 0


def test_publication_race_keeps_the_winning_directory(fixture, monkeypatch):
    h = fixture
    real_publish = report.publish_directory

    def race(staging, destination):
        destination.mkdir()
        (destination / "winner.txt").write_text("other writer")
        real_publish(staging, destination)

    monkeypatch.setattr(report, "publish_directory", race)
    with pytest.raises(FileExistsError):
        h.publish()
    assert {p.name for p in h.output.iterdir()} == {"winner.txt"}
    assert (h.output / "winner.txt").read_text() == "other writer"
    assert not list(h.output.parent.glob(".replay-facts-*"))
