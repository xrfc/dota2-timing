"""Conservative 7.42 to 7.42a evidence continuity, separate from patch admission.

The caller must reconstruct the baseline admission and read the delta through its
strict reader before calling this builder. Source bytes opened here are added to
the supplied publication pins. No frozen producer or source asset is changed.
"""

import hashlib
import json
import re
from collections import Counter, defaultdict
from copy import deepcopy

from dota_items.data.mechanics_source_blocks import ability_definition_blocks
from dota_items.data.patch_asset_evidence import validate_ref
from dota_items.data.source_io import read_source_bytes

POLICY = "mechanics-patch-continuity/7.42-to-7.42a-v1"


def canonical_sha256(value):
    """Hash complete finite JSON evidence without discarding any fields."""
    raw = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _index(rows):
    if not isinstance(rows, list):
        raise ValueError("Expected an explicit row inventory")
    result = {}
    for row in rows:
        rid = row.get("review_id") if isinstance(row, dict) else None
        if not isinstance(rid, str) or not rid or rid in result:
            raise ValueError("Missing or duplicate review identity")
        result[rid] = row
    return result


def _validate_inputs(baseline, delta):
    if (
        baseline.get("schema") != "mechanics-evidence-admission/1"
        or baseline.get("patch") != "7.42"
        or baseline.get("policy") != "mechanics-evidence-admission/7.42-v1"
        or any(
            baseline.get(key) is not False
            for key in (
                "patch_verified",
                "formal_use_allowed",
                "action_review_allowed",
                "training_allowed",
            )
        )
    ):
        raise ValueError("Expected the reconstructed 7.42 engineering admission")
    if (
        delta.get("schema") != "patch-source-delta/1"
        or delta.get("target_patch") != "7.42a"
        or delta.get("spec", {}).get("baseline_patch") != "7.42"
    ):
        raise ValueError("Expected the strictly read 7.42 to 7.42a delta")
    rows, queue = _index(baseline.get("rows")), _index(delta.get("review_queue"))
    if set(rows) != set(queue):
        raise ValueError("Baseline and delta review inventories differ")
    for rid, row in rows.items():
        if (
            not all(
                isinstance(row.get(k), str) and row[k]
                for k in ("subject", "mechanism", "basis", "patch_evidence_status")
            )
            or row.get("decision") not in {"accept", "reject"}
            or type(row.get("candidate_usable")) is not bool
            or type(row.get("user_approved_for_patch")) is not bool
            or not isinstance(row.get("condition"), dict)
            or queue[rid].get("subject") != row["subject"]
            or queue[rid].get("baseline_decision") != row["decision"]
            or (row["decision"] == "reject" and row["candidate_usable"])
        ):
            raise ValueError("Invalid or mismatched baseline row")
    return rows


def _scope(delta, impact_scope):
    if (
        impact_scope.get("schema") != "mechanics-patch-impact-scope/1"
        or impact_scope.get("baseline_patch") != "7.42"
        or impact_scope.get("target_patch") != "7.42a"
    ):
        raise ValueError("Unregistered impact scope patch or schema")
    notes = {}
    for note in delta["official_notes"]:
        pointer = note["pointer"]
        if pointer in notes:
            raise ValueError("Duplicate official note pointer")
        notes[pointer] = note
    scopes = {}
    for row in impact_scope.get("notes", []):
        pointer = row.get("pointer")
        if pointer not in notes or pointer in scopes:
            raise ValueError("Impact scope note inventory differs")
        if row.get("note_sha256") != hashlib.sha256(notes[pointer]["note"].encode()).hexdigest():
            raise ValueError("Impact scope note text digest mismatch")
        for key in ("subjects", "mechanisms", "capability_blocks"):
            values = row.get(key)
            if (
                not isinstance(values, list)
                or any(not isinstance(x, str) or not x for x in values)
                or len(values) != len(set(values))
            ):
                raise ValueError("Invalid impact scope string inventory")
        ids = row.get("hero_ids")
        if (
            not isinstance(ids, list)
            or any(type(x) is not int or x <= 0 for x in ids)
            or len(ids) != len(set(ids))
        ):
            raise ValueError("Invalid impact scope hero inventory")
        if row.get("scope_status") not in {"resolved", "unresolved"}:
            raise ValueError("Invalid impact scope resolution")
        # Exact subject and hero-container links in the delta cannot be erased.
        direct = notes[pointer]["direct_subjects"]
        for subject in direct:
            if subject.startswith("npc_dota_hero_"):
                if notes[pointer]["context"].get("hero_id") not in ids:
                    raise ValueError("Impact scope omitted a direct hero container")
            elif subject not in row["subjects"]:
                raise ValueError("Impact scope omitted a direct subject")
        scopes[pointer] = row
    if set(notes) != set(scopes):
        raise ValueError("Impact scope does not cover every official note")
    return scopes


class _Sources:
    def __init__(self, delta, pins):
        self.pins = pins
        self.cache = {}
        self.heroes = defaultdict(list)
        self.items = defaultdict(list)
        self.blocks = defaultdict(list)
        self.owners = defaultdict(set)
        self.pairs = {}
        comparisons = delta["source_comparisons"]
        for group in ("heroes", "items", "game_scripts", "item_scripts"):
            seen = set()
            for entry in comparisons[group]["files"]:
                relative = entry["file"]
                if relative in seen:
                    raise ValueError("Duplicate source comparison path")
                seen.add(relative)
                old, new = entry.get("old"), entry.get("new")
                if old is not None:
                    if old["path"] in self.pairs:
                        raise ValueError("Ambiguous source transition")
                    self.pairs[old["path"]] = (old, new)
                for phase, ref in (("old", old), ("new", new)):
                    if ref is None:
                        continue
                    match = re.fullmatch(r"sources/hero-(\d+)-(english|schinese)\.json", relative)
                    if group == "heroes" and match:
                        self._hero(phase, ref, int(match[1]), match[2])
                    elif group == "items" and relative == "items.json":
                        for name, record in self.json(ref).items():
                            self.items[(phase, name)].append(
                                {
                                    "record": record,
                                    "ref": {
                                        **ref,
                                        "pointer": "/" + name,
                                        "record_sha256": canonical_sha256(record),
                                    },
                                }
                            )
                    elif (
                        group in {"game_scripts", "item_scripts"}
                        and relative.startswith("sources/scripts/npc/")
                        and relative.endswith(".txt")
                    ):
                        for block in ability_definition_blocks(self.raw(ref).decode("utf-8")):
                            name = block["name"]
                            kind = "item" if name.startswith("item_") else "hero"
                            self.blocks[(phase, kind, name.removeprefix("item_"))].append(
                                {
                                    "file": relative,
                                    "block": block,
                                    "ref": {**ref, "block_sha256": canonical_sha256(block)},
                                }
                            )

    def json(self, ref):
        key = (ref["path"], ref["sha256"], "json")
        if key not in self.cache:
            self.cache[key] = self.pins.read(ref)
        return self.cache[key]

    def raw(self, ref):
        raw = read_source_bytes(validate_ref(ref))
        if hashlib.sha256(raw).hexdigest() != ref["sha256"]:
            raise ValueError("Source digest mismatch")
        self.pins.add(ref)
        return raw

    def _hero(self, phase, ref, identifier, language):
        heroes = self.json(ref)["result"]["data"]["heroes"]
        if (
            len(heroes) != 1
            or type(heroes[0].get("id")) is not int
            or heroes[0]["id"] != identifier
        ):
            raise ValueError("Hero source identity differs from its filename")
        for index, record in enumerate(heroes[0].get("abilities", [])):
            name = record.get("name")
            if not isinstance(name, str) or not name:
                raise ValueError("Missing ability source identity")
            self.heroes[(phase, language, name)].append(
                {
                    "record": record,
                    "hero_id": identifier,
                    "ref": {
                        **ref,
                        "language": language,
                        "pointer": f"/result/data/heroes/0/abilities/{index}",
                        "record_sha256": canonical_sha256(record),
                    },
                }
            )
            self.owners[name].add(identifier)

    def subject(self, name):
        reasons, raw_refs, script_refs = [], [], []
        hero = any(
            self.heroes[(phase, lang, name)]
            for phase in ("old", "new")
            for lang in ("english", "schinese")
        )
        item = any(self.items[(phase, name)] for phase in ("old", "new"))
        kind = "hero" if hero else "item"
        if hero and item:
            reasons.append("subject_namespace_ambiguous")
        if hero and len(self.owners[name]) != 1:
            reasons.append("hero_owner_missing_or_ambiguous")
        pairs = (
            [
                (self.heroes[("old", language, name)], self.heroes[("new", language, name)])
                for language in ("english", "schinese")
            ]
            if hero
            else [(self.items[("old", name)], self.items[("new", name)])]
        )
        for old, new in pairs:
            raw_refs.extend(
                {**record["ref"], "phase": phase}
                for phase, records in (("old", old), ("new", new))
                for record in records
            )
            if len(old) != 1 or len(new) != 1:
                reasons.append("raw_record_missing_or_ambiguous")
            elif canonical_sha256(old[0]["record"]) != canonical_sha256(new[0]["record"]):
                reasons.append("raw_record_changed")
        old, new = self.blocks[("old", kind, name)], self.blocks[("new", kind, name)]
        script_refs.extend(
            {**block["ref"], "phase": phase}
            for phase, blocks in (("old", old), ("new", new))
            for block in blocks
        )
        if len(old) != 1 or len(new) != 1:
            reasons.append("script_block_missing_or_ambiguous")
        elif (old[0]["file"], old[0]["block"]) != (new[0]["file"], new[0]["block"]):
            reasons.append("script_block_changed")
        return {
            "kind": kind,
            "hero_ids": sorted(self.owners[name]),
            "source_equivalent": not reasons,
            "reasons": sorted(set(reasons)),
            "raw_source_refs": raw_refs,
            "script_source_refs": script_refs,
        }


def _pointer(value, pointer):
    if not isinstance(pointer, str) or not pointer.startswith("/"):
        raise ValueError("Evidence needs an explicit JSON pointer")
    try:
        for token in pointer[1:].split("/"):
            token = token.replace("~1", "/").replace("~0", "~")
            value = value[int(token)] if isinstance(value, list) else value[token]
        return value
    except (IndexError, KeyError, ValueError, TypeError) as error:
        raise ValueError("Invalid engineering evidence pointer") from error


def _engineering(row, sources, scopes, mechanisms):
    admission = row.get("engineering_admission")
    if admission is None:
        return {
            "required": False,
            "continuous": True,
            "dependencies": [],
            "reasons": [],
            "impact_note_pointers": [],
        }
    ref = admission["proof_ref"]
    proof = _pointer(sources.json(ref["source_ref"]), ref["pointer"])
    if (
        proof.get("review_id") != row["review_id"]
        or ref.get("review_id") != row["review_id"]
        or canonical_sha256(proof) != ref["row_sha256"]
    ):
        raise ValueError("Engineering proof does not match preserved admission")
    dependencies, reasons, seen = [], [], set()
    subjects, hero_ids = set(), set()
    for evidence in proof["evidence"]:
        old_ref = evidence["source_ref"]
        document = sources.json(old_ref)
        if canonical_sha256(_pointer(document, evidence["pointer"])) != canonical_sha256(
            evidence["value"]
        ):
            raise ValueError("Engineering evidence value differs from pinned source")
        if evidence["source"].startswith("hero_"):
            hero = document["result"]["data"]["heroes"][0]
            hero_ids.add(hero["id"])
            match = re.match(r"^/result/data/heroes/0/abilities/(\d+)(?:/|$)", evidence["pointer"])
            if match:
                subjects.add(hero["abilities"][int(match[1])]["name"])
            else:
                # An unspecific hero reference conservatively depends on all its abilities.
                subjects.update(ability["name"] for ability in hero["abilities"])
        elif evidence["source"] == "items":
            subjects.add(evidence["pointer"].split("/")[1].replace("~1", "/").replace("~0", "~"))
        if old_ref["path"] in seen:
            continue
        seen.add(old_ref["path"])
        pair = sources.pairs.get(old_ref["path"])
        if pair is None:
            historical = evidence["source"] in {
                "vocabulary",
                "claim_key",
                "blind_answers",
                "recheck",
            }
            dependencies.append(
                {
                    "old": deepcopy(old_ref),
                    "new": None,
                    "status": "historical_policy_retained" if historical else "missing_transition",
                }
            )
            if not historical:
                reasons.append("engineering_dependency_missing_transition")
        else:
            old, new = pair
            if old != old_ref:
                raise ValueError("Engineering source differs from delta baseline")
            equal = new is not None and canonical_sha256(document) == canonical_sha256(
                sources.json(new)
            )
            dependencies.append(
                {
                    "old": deepcopy(old),
                    "new": deepcopy(new),
                    "status": "whole_document_identical"
                    if equal
                    else "whole_document_changed_or_missing",
                }
            )
            if not equal:
                reasons.append("engineering_dependency_changed_or_missing")
    if not dependencies:
        reasons.append("engineering_dependency_inventory_empty")
    dependency_mechanisms = set().union(*(mechanisms[subject] for subject in subjects))
    impacts = sorted(
        pointer
        for pointer, scope in scopes.items()
        if subjects & set(scope["subjects"])
        or hero_ids & set(scope["hero_ids"])
        or dependency_mechanisms & set(scope["mechanisms"])
    )
    if impacts:
        reasons.append("engineering_dependency_note_scope_requires_review")
    return {
        "required": True,
        "continuous": not reasons,
        "dependencies": dependencies,
        "dependency_subjects": sorted(subjects),
        "dependency_hero_ids": sorted(hero_ids),
        "dependency_mechanisms": sorted(dependency_mechanisms),
        "impact_note_pointers": impacts,
        "reasons": sorted(set(reasons)),
        "comparison": (
            "Complete referenced source documents; historical review policy remains historical."
        ),
    }


def build_continuity(baseline, delta, *, pins, impact_scope):
    """Build evidence reuse candidates; never grant mechanics or gameplay admission."""
    originals = _validate_inputs(baseline, delta)
    scopes = _scope(delta, impact_scope)
    sources = _Sources(delta, pins)
    proofs = {
        name: sources.subject(name) for name in {row["subject"] for row in originals.values()}
    }
    mechanisms = defaultdict(set)
    for original in originals.values():
        mechanisms[original["subject"]].add(original["mechanism"])
    rows = []
    for rid, original in originals.items():
        proof = proofs[original["subject"]]
        engineering = _engineering(original, sources, scopes, mechanisms)
        impacts = sorted(
            pointer
            for pointer, scope in scopes.items()
            if original["subject"] in scope["subjects"]
            or original["mechanism"] in scope["mechanisms"]
            or set(proof["hero_ids"]) & set(scope["hero_ids"])
        )
        blockers = list(proof["reasons"]) + engineering["reasons"]
        if impacts:
            blockers.append("official_note_scope_requires_review")
        if not original["candidate_usable"]:
            blockers.append("baseline_not_usable")
        eligible = not blockers
        if original["patch_evidence_status"] == "pending_ruling":
            lane = "existing_user_ruling_pending"
        elif original["decision"] == "reject":
            lane = "baseline_excluded"
        elif not original["candidate_usable"]:
            lane = "baseline_evidence_pending"
        else:
            lane = "source_continuity_candidate" if eligible else "engineering_review_required"
        rows.append(
            {
                "review_id": rid,
                "subject": original["subject"],
                "mechanism": original["mechanism"],
                "baseline_row": deepcopy(original),
                "baseline_row_sha256": canonical_sha256(original),
                "baseline_candidate_usable": original["candidate_usable"],
                "baseline_user_approved_for_patch": original["user_approved_for_patch"],
                "target_user_approved_for_patch": False,
                "source_equivalent": proof["source_equivalent"],
                "source_evidence": deepcopy(proof),
                "engineering_continuity": engineering,
                "impact_note_pointers": impacts,
                "reuse_eligible": eligible,
                "review_lane": lane,
                "blockers": sorted(set(blockers)),
                "mechanics_admitted": False,
            }
        )
    result = {
        "schema": "mechanics-patch-continuity/1",
        "policy": POLICY,
        "baseline_patch": "7.42",
        "target_patch": "7.42a",
        "baseline_document_sha256": canonical_sha256(baseline),
        "delta_document_sha256": canonical_sha256(delta),
        "impact_scope_sha256": canonical_sha256(impact_scope),
        "impact_scope": deepcopy(impact_scope),
        "baseline_pending_topics": deepcopy(baseline.get("pending_topics", [])),
        "baseline_metadata": deepcopy(
            {key: value for key, value in baseline.items() if key != "rows"}
        ),
        "rows": rows,
        "summary": {
            "rows": len(rows),
            "source_equivalent_rows": sum(row["source_equivalent"] for row in rows),
            "reuse_eligible_rows": sum(row["reuse_eligible"] for row in rows),
            "baseline_candidate_usable_rows": sum(row["baseline_candidate_usable"] for row in rows),
            "baseline_user_approved_rows": sum(
                row["baseline_user_approved_for_patch"] for row in rows
            ),
            "target_user_approved_rows": 0,
            "review_lanes": dict(Counter(row["review_lane"] for row in rows)),
            "engineering_rows": sum(row["engineering_continuity"]["required"] for row in rows),
            "new_user_rulings": 0,
        },
        "unresolved_note_pointers": sorted(
            pointer for pointer, scope in scopes.items() if scope["scope_status"] == "unresolved"
        ),
        "capability_blocks": sorted(
            {item for scope in scopes.values() for item in scope["capability_blocks"]}
        ),
        "patch_verified": False,
        "formal_use_allowed": False,
        "mechanics_admission": False,
        "action_review_allowed": False,
        "training_allowed": False,
        "limits": [
            "Source equality does not certify an exact installed build or gameplay behavior.",
            "Reuse eligibility grants no patch admission or user approval.",
            "Global capability blocks and unresolved notes remain downstream gates.",
            "Baseline conditions, exclusions, engineering constraints and user history remain.",
            "Engineering dependencies require complete referenced documents to stay identical.",
            "Caller must strictly reconstruct inputs, pin producers and scope, then recheck pins.",
        ],
    }
    pins.verify()
    return result
