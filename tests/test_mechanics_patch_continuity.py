"""A patch continuity candidate preserves evidence and cannot approve gameplay."""

import hashlib
import json
from copy import deepcopy
from pathlib import Path

import pytest

from dota_items.data.mechanics_patch_continuity import build_continuity, canonical_sha256
from dota_items.data.patch_asset_evidence import EvidencePins


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = value if isinstance(value, bytes) else json.dumps(value).encode()
    path.write_bytes(raw)
    return {"path": str(path), "sha256": hashlib.sha256(raw).hexdigest()}


def fact(name, mechanism="aoe_damage"):
    return {
        "review_id": name + ":claim",
        "subject": name,
        "mechanism": mechanism,
        "condition": {"context": "base", "requires_scepter": False, "requires_shard": False},
        "decision": "accept",
        "basis": "two_ai",
        "candidate_usable": True,
        "user_approved_for_patch": False,
        "patch_evidence_status": "source_equivalent",
        "quotes": ["An original claim."],
        "unrecognized_metadata": {"must_survive": True},
    }


@pytest.fixture
def scenario(tmp_path):
    def make(*, notes=(), engineering=False):
        rows = [fact("alpha"), fact("gamma", "spell_reflect"), fact("orb")]
        baseline = {
            "schema": "mechanics-evidence-admission/1",
            "patch": "7.42",
            "policy": "mechanics-evidence-admission/7.42-v1",
            "patch_verified": False,
            "formal_use_allowed": False,
            "action_review_allowed": False,
            "training_allowed": False,
            "rows": rows,
        }
        comparisons = {
            group: {"files": []} for group in ("heroes", "items", "game_scripts", "item_scripts")
        }
        for identifier, names in ((1, ("alpha", "linked_beta")), (2, ("gamma",))):
            for language in ("english", "schinese"):
                relative = f"sources/hero-{identifier}-{language}.json"
                entry = {"file": relative}
                for phase in ("old", "new"):
                    payload = {
                        "result": {
                            "data": {
                                "heroes": [
                                    {
                                        "id": identifier,
                                        "name": f"npc_dota_hero_{identifier}",
                                        "abilities": [
                                            {
                                                "name": name,
                                                "desc_loc": "Same full description.",
                                                "unlisted_flag": True,
                                            }
                                            for name in names
                                        ],
                                    }
                                ]
                            }
                        }
                    }
                    entry[phase] = write(tmp_path / phase / "heroes" / relative, payload)
                comparisons["heroes"]["files"].append(entry)
        for group, relative, value in (
            ("items", "items.json", {"orb": {"name": "item_orb", "desc_loc": "An orb."}}),
            (
                "game_scripts",
                "sources/scripts/npc/abilities.txt",
                b'"DOTAAbilities" { "alpha" { "x" "1" } '
                b'"linked_beta" { "x" "1" } "gamma" { "x" "1" } }',
            ),
            (
                "item_scripts",
                "sources/scripts/npc/items.txt",
                b'"DOTAAbilities" { "item_orb" { "x" "1" } }',
            ),
        ):
            comparisons[group]["files"].append(
                {
                    "file": relative,
                    **{
                        phase: write(tmp_path / phase / group / relative, value)
                        for phase in ("old", "new")
                    },
                }
            )
        official, scopes = [], []
        for index, note in enumerate(notes):
            pointer = f"/notes/{index}/note"
            text = note.get("text", f"Note {index}")
            official.append(
                {
                    "pointer": pointer,
                    "note": text,
                    "direct_subjects": note.get("direct_subjects", []),
                    "context": note.get("context", {}),
                }
            )
            scopes.append(
                {
                    "pointer": pointer,
                    "note_sha256": hashlib.sha256(text.encode()).hexdigest(),
                    "subjects": note.get("subjects", []),
                    "hero_ids": note.get("hero_ids", []),
                    "mechanisms": note.get("mechanisms", []),
                    "capability_blocks": note.get("capability_blocks", []),
                    "scope_status": note.get("scope_status", "resolved"),
                    "reference_subjects": note.get("reference_subjects", []),
                }
            )
        delta = {
            "schema": "patch-source-delta/1",
            "target_patch": "7.42a",
            "spec": {"baseline_patch": "7.42"},
            "official_notes": official,
            "review_queue": [
                {
                    "review_id": r["review_id"],
                    "subject": r["subject"],
                    "baseline_decision": r["decision"],
                }
                for r in rows
            ],
            "source_comparisons": comparisons,
        }
        scope = {
            "schema": "mechanics-patch-impact-scope/1",
            "baseline_patch": "7.42",
            "target_patch": "7.42a",
            "notes": scopes,
        }
        if engineering:
            source = comparisons["heroes"]["files"][0]["old"]
            proof = {
                "review_id": rows[0]["review_id"],
                "evidence": [
                    {
                        "source": "hero_1_english",
                        "source_ref": source,
                        "pointer": "/result/data/heroes/0/abilities/1/name",
                        "value": "linked_beta",
                    }
                ],
            }
            proof_ref = write(tmp_path / "engineering.json", {"rows": [proof]})
            rows[0]["engineering_admission"] = {
                "proof_ref": {
                    "source_ref": proof_ref,
                    "pointer": "/rows/0",
                    "review_id": rows[0]["review_id"],
                    "row_sha256": canonical_sha256(proof),
                },
                "conditions": {"target_scope": "enemy_creep"},
                "effect_identity": "shared",
                "deduplication_group": "shared",
                "unproven_capabilities": ["spell_reflect_interaction"],
                "conditions_must_be_checked_at_use": True,
            }
        return baseline, delta, scope

    return make


def run(case):
    baseline, delta, scope = case
    pins = EvidencePins()
    result = build_continuity(baseline, delta, pins=pins, impact_scope=scope)
    pins.verify()
    return result


def update_json(entry, change):
    value = json.loads(Path(entry["path"]).read_text())
    change(value)
    entry.update(write(Path(entry["path"]), value))


def test_complete_original_evidence_is_retained_without_patch_approval(scenario):
    case = scenario(engineering=True)
    original = deepcopy(case)
    result = run(case)
    assert case == original
    assert result["summary"]["reuse_eligible_rows"] == 3
    assert result["summary"]["engineering_rows"] == 1
    for before, row in zip(case[0]["rows"], result["rows"], strict=True):
        assert row["baseline_row"] == before
        assert row["baseline_row_sha256"] == canonical_sha256(before)
        assert row["source_equivalent"] is row["reuse_eligible"] is True
        assert row["mechanics_admitted"] is row["target_user_approved_for_patch"] is False
    assert all(
        result[key] is False
        for key in (
            "patch_verified",
            "formal_use_allowed",
            "action_review_allowed",
            "training_allowed",
            "mechanics_admission",
        )
    )


def test_hero_container_and_global_mechanisms_block_otherwise_identical_sources(scenario):
    case = scenario(
        notes=[
            {"hero_ids": [1], "direct_subjects": ["npc_dota_hero_1"], "context": {"hero_id": 1}},
            {"mechanisms": ["spell_reflect"], "capability_blocks": ["vector_reflection_direction"]},
        ]
    )
    rows = run(case)["rows"]
    assert [row["reuse_eligible"] for row in rows] == [False, False, True]
    assert all(row["source_equivalent"] for row in rows)
    assert rows[0]["impact_note_pointers"] == ["/notes/0/note"]


def test_existing_behavior_reference_and_unresolved_capability_are_not_global_row_blocks(scenario):
    result = run(
        scenario(
            notes=[
                {
                    "reference_subjects": ["alpha"],
                    "capability_blocks": ["unresolved_neutral_behavior"],
                    "scope_status": "unresolved",
                }
            ]
        )
    )
    assert result["summary"]["reuse_eligible_rows"] == 3
    assert result["unresolved_note_pointers"] == ["/notes/0/note"]
    assert result["capability_blocks"] == ["unresolved_neutral_behavior"]


@pytest.mark.parametrize("field", ["note_sha256", "pointer", "hero_ids"])
def test_scope_cannot_erase_or_rebind_direct_note_evidence(scenario, field):
    case = scenario(
        notes=[{"hero_ids": [1], "direct_subjects": ["npc_dota_hero_1"], "context": {"hero_id": 1}}]
    )
    case[2]["notes"][0][field] = [] if field == "hero_ids" else "invalid"
    with pytest.raises(ValueError, match="scope"):
        run(case)


def test_all_official_notes_require_exact_scope_inventory(scenario):
    case = scenario(notes=[{}])
    case[2]["notes"] = []
    with pytest.raises(ValueError, match="every official"):
        run(case)


def test_direct_subject_scope_may_not_be_emptied(scenario):
    case = scenario(notes=[{"direct_subjects": ["alpha"]}])
    with pytest.raises(ValueError, match="direct subject"):
        run(case)


@pytest.mark.parametrize("change", ["raw", "script", "missing", "duplicate"])
def test_missing_changed_or_ambiguous_sources_never_inherit(scenario, change):
    case = scenario()
    entry = case[1]["source_comparisons"]["heroes"]["files"][1]
    if change == "missing":
        entry["new"] = None
    elif change == "raw":
        update_json(
            entry["new"],
            lambda d: d["result"]["data"]["heroes"][0]["abilities"][0].update(unlisted_flag=False),
        )
    elif change == "duplicate":
        update_json(
            entry["new"],
            lambda d: d["result"]["data"]["heroes"][0]["abilities"].append(
                deepcopy(d["result"]["data"]["heroes"][0]["abilities"][0])
            ),
        )
    else:
        entry = case[1]["source_comparisons"]["game_scripts"]["files"][0]
        entry["new"] = write(
            Path(entry["new"]["path"]),
            b'"DOTAAbilities" { "alpha" { "x" "1" "x" "2" } "gamma" { "x" "1" } }',
        )
    row = run(case)["rows"][0]
    assert row["source_equivalent"] is row["reuse_eligible"] is False


def test_duplicate_json_keys_are_rejected(scenario):
    case = scenario()
    entry = case[1]["source_comparisons"]["items"]["files"][0]
    entry["new"] = write(
        Path(entry["new"]["path"]), b'{"orb":{"name":"item_orb","name":"item_fake"}}'
    )
    with pytest.raises(ValueError, match="Duplicate"):
        run(case)


def test_engineering_linked_dependency_drift_blocks_unchanged_main_subject(scenario):
    case = scenario(engineering=True)
    entry = case[1]["source_comparisons"]["heroes"]["files"][0]
    update_json(
        entry["new"],
        lambda d: d["result"]["data"]["heroes"][0]["abilities"][1].update(
            desc_loc="Different linked effect."
        ),
    )
    row = run(case)["rows"][0]
    assert row["source_equivalent"] is True
    assert row["engineering_continuity"]["continuous"] is row["reuse_eligible"] is False
    assert "engineering_dependency_changed_or_missing" in row["blockers"]
    assert row["baseline_row"]["engineering_admission"]["deduplication_group"] == "shared"


def test_engineering_linked_dependency_note_blocks_identical_main_and_linked_sources(scenario):
    case = scenario(engineering=True, notes=[{"subjects": ["linked_beta"]}])
    row = run(case)["rows"][0]
    assert row["source_equivalent"] is True
    assert row["impact_note_pointers"] == []
    assert row["engineering_continuity"]["impact_note_pointers"] == ["/notes/0/note"]
    assert row["reuse_eligible"] is False
    assert "engineering_dependency_note_scope_requires_review" in row["blockers"]


def test_pending_topics_and_scope_evidence_remain_available_without_matching_fact(scenario):
    case = scenario(notes=[{"subjects": ["new_item"], "scope_status": "unresolved"}])
    case[2].update(
        identity_gaps=["Missing hero identity"], pending_topics=["New item has no baseline"]
    )
    case[0]["pending_topics"] = ["Historical question"]
    result = run(case)
    assert result["impact_scope"] == case[2]
    assert result["baseline_pending_topics"] == ["Historical question"]
    assert result["baseline_metadata"]["policy"] == case[0]["policy"]
    assert result["summary"]["reuse_eligible_rows"] == 3


def test_engineering_proof_reference_or_source_value_cannot_be_forged(scenario):
    case = scenario(engineering=True)
    case[0]["rows"][0]["engineering_admission"]["proof_ref"]["row_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="Engineering proof"):
        run(case)


def test_pending_excluded_and_historical_approval_keep_distinct_lanes(scenario):
    case = scenario()
    rows = case[0]["rows"]
    rows[0].update(candidate_usable=False, patch_evidence_status="pending_ruling")
    rows[1].update(
        candidate_usable=False,
        decision="reject",
        patch_evidence_status="excluded_fact",
        user_approved_for_patch=True,
    )
    case[1]["review_queue"][1]["baseline_decision"] = "reject"
    rows[2].update(user_approved_for_patch=True)
    result = run(case)
    assert [r["review_lane"] for r in result["rows"]] == [
        "existing_user_ruling_pending",
        "baseline_excluded",
        "source_continuity_candidate",
    ]
    assert result["summary"]["reuse_eligible_rows"] == 1
    assert result["summary"]["baseline_user_approved_rows"] == 2
    assert result["summary"]["target_user_approved_rows"] == 0


def test_sources_are_hash_checked_and_never_silently_reregistered(scenario):
    case = scenario()
    source = Path(case[1]["source_comparisons"]["heroes"]["files"][0]["new"]["path"])
    source.write_text(source.read_text().replace("Same full", "Changed"))
    with pytest.raises(ValueError, match="digest"):
        run(case)


def test_wrong_patch_or_candidate_inventory_is_rejected(scenario):
    case = scenario()
    case[1]["review_queue"].pop()
    with pytest.raises(ValueError, match="inventories"):
        run(case)
    case = scenario()
    case[0]["patch"] = "7.42a"
    with pytest.raises(ValueError, match="reconstructed"):
        run(case)
