"""Synthetic trusted method-reader tests; no retained replay or evaluation reads."""

import gzip
import hashlib
import json
from copy import deepcopy
from pathlib import Path

import pytest
from test_review_study_report import projection

from dota_items.contracts.review_method import REQUIRED_CERTIFICATIONS
from dota_items.data import review_study_methods as rules
from dota_items.data.review_study_artifacts import reference
from dota_items.data.source_io import AuditInputError
from dota_items.workflow import review_study_methods as workflow

HERO = "npc_dota_hero_antimage"
METHOD = "antimage_blink"


def _write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    contents = value if isinstance(value, bytes) else json.dumps(value).encode()
    path.write_bytes(contents)
    return reference(path)


def _hero(**ability):
    return {
        "hero": HERO,
        "player_slot": 0,
        "team": 2,
        "entity_index": 123,
        "entity_serial": 5,
        "abilities": [
            {"name": METHOD, "level": 1, "cd": 2.3, "charges": 0, "in_phase": False, **ability}
        ],
    }


def _frame(t=900, tick=27001, **ability):
    return {"t": t, "tick": tick, "net_tick": tick + 100, "heroes": [_hero(**ability)]}


def _gz(path, frames):
    lines = [json.dumps(f, separators=(",", ":")).encode() + b"\n" for f in frames]
    return _write(path, gzip.compress(b"".join(lines))), lines


@pytest.fixture
def package(tmp_path, monkeypatch):
    repo, root = tmp_path / "repository", tmp_path / "study"
    monkeypatch.setattr(workflow, "REPOSITORY", repo)
    sources = {
        "base_config": _write(
            repo / "game/sources/base.txt",
            b'"DOTAAbilities" { "ability_base" { "AbilityCharges" "0" '
            b'"AbilityChargeRestoreTime" "0" } }',
        ),
        "method_config": _write(
            repo / "game/sources/antimage.txt",
            b'"DOTAHeroes" { "npc_dota_hero_antimage" { "AbilityDefinitions" { '
            b'"antimage_blink" { "AbilityCooldown" "10.5" } '
            b'"antimage_mana_overload" { "AbilityCharges" "2" } } } }',
        ),
        "steam": _write(
            repo / "game/sources/steam.inf", b"ClientVersion=6999\nServerVersion=6999\n"
        ),
        "abilities_producer": _write(repo / workflow.ABILITIES_PRODUCER, b"synthetic producer\n"),
    }
    mirror = {
        "mirror": "SyntheticMirror",
        "commit": "synthetic-commit",
        "mirror_is_third_party": True,
        "records": [
            {
                "file": Path(ref["path"]).relative_to(repo / "game").as_posix(),
                "sha256": ref["sha256"],
            }
            for name, ref in sources.items()
            if name != "abilities_producer"
        ],
    }
    sources["mirror_manifest"] = _write(repo / "game/manifest.json", mirror)
    monkeypatch.setattr(workflow, "BASE_CONFIG_SHA256", sources["base_config"]["sha256"])
    monkeypatch.setattr(rules, "BASE_CONFIG_SHA256", sources["base_config"]["sha256"])
    configs = {
        **rules.METHOD_CONFIGS,
        METHOD: ("game/sources/antimage.txt", sources["method_config"]["sha256"]),
    }
    monkeypatch.setattr(workflow, "METHOD_CONFIGS", configs)
    monkeypatch.setattr(rules, "METHOD_CONFIGS", configs)
    profile = _write(repo / "profile.json", {"hero": HERO})
    hero_identity = _write(repo / "hero-registry.json", {"heroes": [{"npc_name": HERO}]})
    compat_files = {
        "__init__.py": b"# synthetic package\n",
        "parser.py": b"# synthetic parser\n",
        "state/game_clock.py": b"# synthetic clock\n",
    }
    patched = {
        name: _write(repo / "compat/gem" / name, contents)["sha256"]
        for name, contents in compat_files.items()
    }
    compatibility = _write(
        repo / "compat/manifest.json", {"schema": "gem-isolated-backport/1", "patched": patched}
    )
    script = _write(
        root / "diagnostics/proof/diagnostic-script.py", b"# retained synthetic audit\n"
    )
    diagnostic_frame = _frame(0, 100)
    frames, lines = _gz(root / "diagnostics/proof/frames.jsonl.gz", [diagnostic_frame])
    event = {"log_type": "ABILITY", "inflictor_name": METHOD, "tick": 130}
    capture = _write(
        root / "diagnostics/proof/capture.json",
        {
            "schema": "review-study-capture/2",
            "sampling": workflow.SAMPLING,
            "match_id": 101,
            "game_build": 6999,
            "compat_manifest_sha256": compatibility["sha256"],
            "events": [event],
        },
    )
    producer = {workflow.ABILITIES_PRODUCER: sources["abilities_producer"]["sha256"]}
    snapshots = {
        workflow.ABILITIES_PRODUCER: _write(
            root / "diagnostics/proof/producer.py", b"synthetic producer\n"
        )
    }
    match = {
        "match_id": 101,
        "partition": "development",
        "patch": "7.42a",
        "build": 6999,
        "method": METHOD,
        "hero": HERO,
        "sampling": workflow.SAMPLING,
        "protocol_sha256": "a" * 64,
        "frames": frames,
        "capture": capture,
        "capture_producer": producer,
        "source_snapshots": snapshots,
        "demo": _write(
            root / "diagnostics/proof/demo.bz2", b"synthetic compressed replay identity"
        ),
        "metadata": _write(root / "diagnostics/proof/metadata.json", {"match_id": 101}),
        "projection": _write(root / "diagnostics/proof/projection.json", {"cases": []}),
        "patch_snapshot": _write(root / "diagnostics/proof/patch.json", {"patch": "7.42a"}),
        "corroborating_use": {"capture_pointer": "/events/0", "event": event},
        "observations": [
            {
                "key": {"match": 101, "hero": HERO, "t": 0},
                "tick": 100,
                "net_tick": 200,
                "hero_pointer": "/heroes/0",
                "ability_pointer": "/heroes/0/abilities/0",
                "hero_entity": {"index": 123, "serial": 5},
                "ability": diagnostic_frame["heroes"][0]["abilities"][0],
                "gzip_jsonl_line": 1,
                "raw_line_sha256": hashlib.sha256(lines[0]).hexdigest(),
            }
        ],
    }
    manifest = {
        **match,
        "prepared": match["projection"],
        "producer": producer,
        "compat_manifest": compatibility,
        "compat_manifest_sha256": compatibility["sha256"],
        "hero_identity_source": hero_identity,
    }
    match["manifest"] = _write(root / "diagnostics/proof/manifest.json", manifest)
    receipt = {
        "schema": "review-study-method-state-diagnostic/1",
        "training_allowed": False,
        "script": script,
        "registry_unchanged": {"path": str(root / "registry.json"), "sha256": "0" * 64},
        "source_identity": {
            "game_file_manifest": sources["mirror_manifest"],
            "commit": mirror["commit"],
            "game_file_refs": {name: sources[name] for name in ("steam", "method_config")},
            "hero_profile": profile,
        },
        "matches": [match],
    }
    receipt_ref = _write(root / "diagnostics/proof/receipt.json", receipt)
    asset = {
        "schema": "review-study-method-qualification/1",
        "patch": "7.42a",
        "build": 6999,
        "method": METHOD,
        "hero": HERO,
        "scope": workflow.SCOPE,
        "training_allowed": False,
        "formal_advice": False,
        "action_advice": False,
        "no_charge_config_verified": True,
        "certified_fields": list(REQUIRED_CERTIFICATIONS),
        "repository_sources": sources,
        "mirror": {"name": mirror["mirror"], "commit": mirror["commit"]},
        "diagnostic_script": script,
        "diagnostic_receipt": receipt_ref,
        "diagnostic_matches": [{"match_id": 101, "manifest_sha256": match["manifest"]["sha256"]}],
    }

    def publish_asset():
        ref = _write(repo / workflow.QUALIFICATION_PATH, asset)
        monkeypatch.setattr(workflow, "QUALIFICATION_SHA256", ref["sha256"])

    publish_asset()
    return {
        "root": root,
        "repo": repo,
        "asset": asset,
        "sources": sources,
        "receipt": receipt,
        "match": match,
        "publish_asset": publish_asset,
        "compatibility": compatibility,
        "hero_identity": hero_identity,
    }


@pytest.fixture
def prepared(package, monkeypatch):
    root = package["root"]
    value = projection()
    value["cases"][0]["key"]["hero"] = HERO
    value["protocol_sha256"] = "a" * 64
    frames = [_frame(), _frame(901, 27031, cd=0)]
    manifest = {
        "match_id": 123,
        "build": 6999,
        "protocol_sha256": "a" * 64,
        "identity_check": {"players": [{"npc_name": HERO, "player_slot": 0}]},
        "capture_producer": {
            workflow.ABILITIES_PRODUCER: package["sources"]["abilities_producer"]["sha256"]
        },
        "compat_manifest": package["compatibility"],
        "compat_manifest_sha256": package["compatibility"]["sha256"],
        "hero_identity_source": package["hero_identity"],
    }
    capture = {
        "schema": "review-study-capture/3",
        "sampling": workflow.SAMPLING,
        "match_id": 123,
        "game_build": 6999,
        "compat_manifest_sha256": package["compatibility"]["sha256"],
        "events": [{"secret_future": True}],
    }
    item, calls = {}, []

    def publish():
        manifest["capture"] = _write(root / "prepared/capture.json", capture)
        value["source_sha256"] = manifest["capture"]["sha256"]
        item["prepared"] = _write(root / "prepared/projection.json", value)
        manifest["frames"], _ = _gz(root / "prepared/frames.jsonl.gz", frames)
        item["parsed"] = _write(root / "prepared/manifest.json", manifest)

    publish()

    def validate(registered_root, registry, mid, registered_item):
        assert registered_root == root and registered_item == item and int(mid) == 123
        calls.append(mid)
        if (
            registry.get("evaluation_state") == "sealed"
            and registered_item.get("partition") == "evaluation"
        ):
            raise ValueError("Evaluation observations are unavailable before finalization")
        return {"projection": value, "binding": {"match_id": 123}}

    monkeypatch.setattr(workflow.trusted_models, "validate_prepared_match", validate)

    def read(**kwargs):
        return workflow.read_prepared_methods(
            root, {"protocol_sha256": "a" * 64, "evaluation_state": "sealed"}, "123", item, **kwargs
        )

    return {
        **package,
        "projection": value,
        "frames": frames,
        "manifest": manifest,
        "item": item,
        "capture": capture,
        "publish": publish,
        "read": read,
        "calls": calls,
    }


def test_package_authenticates_inputs_without_comparing_historical_registry(package):
    _write(package["root"] / "registry.json", {"later_registered_state": True})
    token = workflow.load_method_qualification(package["root"])
    assert token.admitted
    assert token.audit()["action_advice"] is False
    assert token.audit()["formal_advice"] is False
    assert all(
        ref["path"] != str(package["root"] / "registry.json")
        for ref in token.audit()["verified_sources"]
    )


@pytest.mark.parametrize("name", ["diagnostic_script", "diagnostic_receipt"])
def test_missing_diagnostic_means_explicit_unqualified_facts(prepared, name):
    Path(prepared["asset"][name]["path"]).unlink()
    token = workflow.load_method_qualification(prepared["root"])
    assert not token.admitted and token.reason_codes[0].startswith("missing_dependency:")
    result = prepared["read"](qualification=token)
    observation, qualification = result["pairs"][0]
    assert observation.cooldown == 2.3 and qualification is None
    assert rules.assess_method(observation=observation)["status"] == "unknown"


@pytest.mark.parametrize(
    "name", ["demo", "metadata", "capture", "frames", "projection", "manifest", "patch_snapshot"]
)
def test_every_actual_diagnostic_input_is_hash_verified(package, name):
    Path(package["match"][name]["path"]).write_bytes(b"tampered")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        workflow.load_method_qualification(package["root"])


def test_missing_input_does_not_hide_other_present_corruption(package):
    Path(package["asset"]["diagnostic_script"]["path"]).unlink()
    Path(package["match"]["metadata"]["path"]).write_bytes(b"tampered")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        workflow.load_method_qualification(package["root"])


def test_package_self_assertion_cannot_rebind_scope(package):
    path = package["repo"] / workflow.QUALIFICATION_PATH
    changed = deepcopy(package["asset"])
    changed["action_advice"] = True
    _write(path, changed)
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        workflow.load_method_qualification(package["root"])


def test_canonical_original_frame_and_capture_are_bound_once(prepared):
    result = prepared["read"]()
    assert prepared["calls"] == ["123"]
    observation, qualification = result["pairs"][0]
    assert observation.source_sha256 == prepared["projection"]["source_sha256"]
    assert (
        observation.frame_sha256
        == hashlib.sha256(workflow._canonical(prepared["frames"][0])).hexdigest()
    )
    assert (
        qualification is not None
        and rules.assess_method(observation=observation, qualification=qualification)["status"]
        == "cooldown_limited"
    )
    audit = result["audit"]["observations"][0]
    assert audit["gzip_jsonl_line"] == 1 and audit["ability_pointer"] == "/heroes/0/abilities/0"
    assert result["prepared"]["projection"] is prepared["projection"]
    serialized = json.dumps(result["audit"])
    assert (
        "secret_future" not in serialized
        and '"labels"' not in serialized
        and '"action"' not in serialized
    )


def test_future_payloads_and_later_frames_cannot_construct_current_observation(prepared):
    before = prepared["read"]()["pairs"]
    prepared["projection"]["cases"][0].update(
        action={"unread": object()}, labels={"unread": object()}, observed={"unread": object()}
    )
    prepared["frames"][1]["heroes"][0]["abilities"][0].update(cd=900, level=4, charges=2)
    manifest = prepared["manifest"]
    manifest["frames"], _ = _gz(prepared["root"] / "prepared/frames.jsonl.gz", prepared["frames"])
    prepared["item"]["parsed"] = _write(prepared["root"] / "prepared/manifest.json", manifest)
    after = prepared["read"]()["pairs"]
    assert before == after


@pytest.mark.parametrize(
    "mutation,reason",
    [
        ("duplicate_hero", "own_hero_missing_or_ambiguous"),
        ("wrong_slot", "own_hero_identity_unverified"),
        ("duplicate_method", "exact_method_missing_or_ambiguous"),
        ("similar_name", "exact_method_missing_or_ambiguous"),
        ("missing_ability", "exact_method_missing_or_ambiguous"),
        ("missing_frame", "decision_frame_missing"),
    ],
)
def test_missing_and_ambiguous_identity_never_selects_a_convenient_row(prepared, mutation, reason):
    frame = prepared["frames"][0]
    hero = frame["heroes"][0]
    if mutation == "duplicate_hero":
        frame["heroes"].append(deepcopy(hero))
    elif mutation == "wrong_slot":
        hero["player_slot"] = 1
    elif mutation == "duplicate_method":
        hero["abilities"].append(deepcopy(hero["abilities"][0]))
    elif mutation == "similar_name":
        hero["abilities"][0]["name"] = "antimage_mana_overload"
    elif mutation == "missing_ability":
        hero["abilities"] = None
    else:
        prepared["frames"].pop(0)
    prepared["publish"]()
    result = prepared["read"]()
    assert result["pairs"] == ()
    assert reason in result["unknown"][0]["reason_codes"]


@pytest.mark.parametrize(
    "field,value",
    [("cd", 0), ("cd", None), ("level", 0), ("charges", 1), ("in_phase", True), ("charges", "0")],
)
def test_unsupported_scalar_states_remain_unknown(prepared, field, value):
    prepared["frames"][0]["heroes"][0]["abilities"][0][field] = value
    prepared["publish"]()
    observation, qualification = prepared["read"]()["pairs"][0]
    assert (
        rules.assess_method(observation=observation, qualification=qualification)["status"]
        == "unknown"
    )


def test_wrong_evidence_tick_rejected(prepared):
    prepared["projection"]["cases"][0]["evidence"]["tick"] += 1
    prepared["publish"]()
    with pytest.raises(ValueError, match="exact evidence tick"):
        prepared["read"]()


def test_corrupt_gzip_rejected_before_decoding(prepared):
    Path(prepared["manifest"]["frames"]["path"]).write_bytes(b"broken gzip")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        prepared["read"]()


def test_qualification_is_not_reused_for_different_producer(prepared):
    prepared["manifest"]["capture_producer"][workflow.ABILITIES_PRODUCER] = "f" * 64
    prepared["publish"]()
    result = prepared["read"]()
    assert result["pairs"][0][1] is None
    assert (
        "capture_producer_outside_qualified_source"
        in result["audit"]["observations"][0]["reason_codes"]
    )


def test_juggernaut_never_inherits_blink_qualification(prepared):
    hero = "npc_dota_hero_juggernaut"
    prepared["projection"]["cases"][0]["key"]["hero"] = hero
    prepared["manifest"]["identity_check"]["players"][0]["npc_name"] = hero
    prepared["frames"][0]["heroes"][0]["hero"] = hero
    prepared["frames"][0]["heroes"][0]["abilities"][0]["name"] = "juggernaut_blade_fury"
    prepared["publish"]()
    observation, qualification = prepared["read"]()["pairs"][0]
    assert qualification is None
    assert rules.assess_method(observation=observation)["status"] == "unknown"


def test_public_boundary_preserves_sealed_evaluation_gate(prepared):
    prepared["item"]["partition"] = "evaluation"
    with pytest.raises(ValueError, match="before finalization"):
        prepared["read"]()


def test_external_qualification_dict_is_not_an_authority(prepared):
    with pytest.raises(ValueError, match="trusted loader"):
        prepared["read"](qualification={"admitted": True})


def test_capture_clock_drift_cannot_reuse_unchanged_abilities_reader(prepared):
    prepared["manifest"]["capture_producer"]["src/dota_items/sources/review_study_clock.py"] = (
        "f" * 64
    )
    prepared["publish"]()
    result = prepared["read"]()
    assert result["pairs"][0][1] is None
    assert (
        "capture_producer_outside_qualified_source"
        in result["audit"]["observations"][0]["reason_codes"]
    )


def test_cached_authority_expires_when_verified_dependency_changes(prepared):
    token = workflow.load_method_qualification(prepared["root"])
    script = Path(prepared["asset"]["diagnostic_script"]["path"])
    script.write_bytes(b"tampered after qualification")
    with pytest.raises(ValueError, match="Cached method dependency changed"):
        prepared["read"](qualification=token)


def test_package_symlink_dependency_is_rejected(package, tmp_path):
    path = Path(package["asset"]["diagnostic_script"]["path"])
    outside = tmp_path / "same-script.py"
    outside.write_bytes(path.read_bytes())
    path.unlink()
    path.symlink_to(outside)
    with pytest.raises(ValueError, match="escapes|symlinks"):
        workflow.load_method_qualification(package["root"])


def test_missing_hero_channel_is_retained_unknown(prepared):
    prepared["frames"][0]["heroes"] = None
    prepared["publish"]()
    result = prepared["read"]()
    assert result["pairs"] == ()
    assert result["unknown"][0]["reason_codes"] == ["own_hero_missing_or_ambiguous"]


def test_malformed_scalar_is_explicit_in_source_audit(prepared):
    prepared["frames"][0]["heroes"][0]["abilities"][0]["charges"] = "0"
    prepared["publish"]()
    result = prepared["read"]()
    assert result["pairs"][0][0].charges is None
    assert "missing_or_invalid_charges" in result["audit"]["observations"][0]["reason_codes"]


@pytest.mark.parametrize("name", ["parser.py", "state/game_clock.py"])
def test_historical_compatibility_content_is_reverified_not_only_manifest(package, name):
    (package["repo"] / "compat/gem" / name).write_bytes(b"changed while manifest stays fixed")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        workflow.load_method_qualification(package["root"])


def test_missing_historical_compatibility_module_keeps_qualification_unknown(package):
    missing = package["repo"] / "compat/gem/state/game_clock.py"
    missing.unlink()
    token = workflow.load_method_qualification(package["root"])
    assert not token.admitted
    assert f"missing_dependency:{missing}" in token.reason_codes


def test_unregistered_python_file_in_frozen_compatibility_tree_is_rejected(package):
    _write(package["repo"] / "compat/gem/extra.py", b"# not in patched manifest\n")
    with pytest.raises(ValueError, match="source set has extra files"):
        workflow.load_method_qualification(package["root"])


def test_compatibility_tree_added_file_invalidates_cached_qualification(package):
    token = workflow.load_method_qualification(package["root"])
    _write(package["repo"] / "compat/gem/extra.py", b"# added after qualification\n")
    with pytest.raises(ValueError, match="Cached compatibility source set changed"):
        workflow.revalidate_method_qualification(token)


def test_historical_hero_identity_content_is_reverified(package):
    Path(package["hero_identity"]["path"]).write_bytes(b"tampered identity")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        workflow.load_method_qualification(package["root"])


def _alternate_compatibility(prepared):
    package = prepared["repo"] / "compat/gem"
    destination = prepared["root"] / "alternate-compat"
    sources = {}
    for path in sorted(package.rglob("*.py")):
        name = path.relative_to(package).as_posix()
        ref = _write(destination / "gem" / name, path.read_bytes())
        sources[name] = ref["sha256"]
    ref = _write(
        destination / "manifest.json",
        {"schema": "gem-isolated-backport/1", "patched": sources, "changed_identity": True},
    )
    prepared["manifest"]["compat_manifest"] = ref
    prepared["manifest"]["compat_manifest_sha256"] = ref["sha256"]
    prepared["capture"]["compat_manifest_sha256"] = ref["sha256"]
    return destination


def test_current_alternate_compatibility_never_inherits_old_qualification(prepared):
    _alternate_compatibility(prepared)
    prepared["publish"]()
    result = prepared["read"]()
    assert result["pairs"][0][1] is None
    assert (
        "compatibility_outside_qualified_source"
        in result["audit"]["observations"][0]["reason_codes"]
    )


def test_current_compatibility_file_tree_checked_even_after_public_reader(prepared):
    destination = _alternate_compatibility(prepared)
    prepared["publish"]()
    (destination / "gem/parser.py").write_bytes(b"corrupted current parser, manifest unchanged")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        prepared["read"]()
    assert prepared["calls"] == ["123"]


def test_current_compatibility_capture_manifest_disagreement_is_rejected(prepared):
    prepared["capture"]["compat_manifest_sha256"] = "f" * 64
    prepared["publish"]()
    with pytest.raises(ValueError, match="compatibility binding mismatch"):
        prepared["read"]()


def test_current_alternate_hero_identity_never_inherits_old_qualification(prepared):
    prepared["manifest"]["hero_identity_source"] = _write(
        prepared["root"] / "new-hero-registry.json",
        {"heroes": [{"npc_name": HERO}], "new_identity": True},
    )
    prepared["publish"]()
    result = prepared["read"]()
    assert result["pairs"][0][1] is None
    assert (
        "hero_identity_outside_qualified_source"
        in result["audit"]["observations"][0]["reason_codes"]
    )


def test_current_hero_identity_bytes_checked_even_after_public_reader(prepared):
    ref = _write(prepared["root"] / "new-hero-registry.json", {"heroes": []})
    prepared["manifest"]["hero_identity_source"] = ref
    prepared["publish"]()
    Path(ref["path"]).write_bytes(b"changed bytes")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        prepared["read"]()


def test_complete_compatibility_sources_appear_in_qualification_audit(package):
    token = workflow.load_method_qualification(package["root"])
    paths = {ref["path"] for ref in token.audit()["verified_sources"]}
    assert all(str(path) in paths for path in (package["repo"] / "compat/gem").rglob("*.py"))
    assert token.audit()["compatibility"] == package["compatibility"]
    assert token.audit()["hero_identity_source"] == package["hero_identity"]


@pytest.fixture
def scaled_read_limits(monkeypatch):
    """Keep actual bounded file reads, scaling only 64/256 MiB constants to KiB."""
    assert workflow.MAX_BYTES == 64 * 1024**2
    assert workflow._MAX_CAPTURE_BYTES == 256 * 1024**2
    ordinary, capture = 16 * 1024, 64 * 1024
    monkeypatch.setattr(workflow, "MAX_BYTES", ordinary)
    monkeypatch.setattr(workflow, "_MAX_CAPTURE_BYTES", capture)
    return ordinary, capture


def _replace_diagnostic_capture(package, padding_bytes):
    """Re-sign only synthetic fixtures, preserving their complete reference chain."""
    match = package["match"]
    capture_path = Path(match["capture"]["path"])
    capture = json.loads(capture_path.read_bytes())
    capture["engineering_padding"] = "x" * padding_bytes
    match["capture"] = _write(capture_path, capture)
    manifest_path = Path(match["manifest"]["path"])
    manifest = json.loads(manifest_path.read_bytes())
    manifest["capture"] = match["capture"]
    match["manifest"] = _write(manifest_path, manifest)
    package["asset"]["diagnostic_matches"][0]["manifest_sha256"] = match["manifest"]["sha256"]
    receipt_path = Path(package["asset"]["diagnostic_receipt"]["path"])
    package["asset"]["diagnostic_receipt"] = _write(receipt_path, package["receipt"])
    package["publish_asset"]()
    return capture_path


def test_current_capture_above_ordinary_bound_uses_capture_limit(prepared, scaled_read_limits):
    ordinary, capture_limit = scaled_read_limits
    prepared["capture"]["engineering_padding"] = "x" * ordinary
    prepared["publish"]()
    ref = prepared["manifest"]["capture"]
    assert ordinary < Path(ref["path"]).stat().st_size <= capture_limit
    # The same real bytes fail the unchanged general input boundary.
    with pytest.raises(AuditInputError):
        workflow._json(ref, prepared["root"])
    result = prepared["read"]()
    assert len(result["pairs"]) == 1 and result["pairs"][0][1] is not None


def test_current_capture_above_capture_bound_is_rejected(prepared, scaled_read_limits):
    _, capture_limit = scaled_read_limits
    prepared["capture"]["engineering_padding"] = "x" * capture_limit
    prepared["publish"]()
    assert Path(prepared["manifest"]["capture"]["path"]).stat().st_size > capture_limit
    with pytest.raises(AuditInputError):
        prepared["read"]()


def test_diagnostic_capture_above_ordinary_bound_uses_capture_limit(package, scaled_read_limits):
    ordinary, capture_limit = scaled_read_limits
    path = _replace_diagnostic_capture(package, ordinary)
    assert ordinary < path.stat().st_size <= capture_limit
    assert workflow.load_method_qualification(package["root"]).admitted


def test_diagnostic_capture_above_capture_bound_is_rejected(package, scaled_read_limits):
    _, capture_limit = scaled_read_limits
    path = _replace_diagnostic_capture(package, capture_limit)
    assert path.stat().st_size > capture_limit
    with pytest.raises(AuditInputError):
        workflow.load_method_qualification(package["root"])


def test_ordinary_manifest_retains_smaller_bound(prepared, scaled_read_limits):
    ordinary, capture_limit = scaled_read_limits
    prepared["manifest"]["engineering_padding"] = "x" * ordinary
    prepared["publish"]()
    assert ordinary < Path(prepared["item"]["parsed"]["path"]).stat().st_size <= capture_limit
    with pytest.raises(AuditInputError):
        prepared["read"]()
