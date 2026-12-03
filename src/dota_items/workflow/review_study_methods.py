"""Trusted, read-only method evidence for already admitted review decisions.

The caller holds study_lock. This module never changes admission, population,
labels or model eligibility. Historical development events authenticate extraction
semantics only; current observations use the case's own original pre-update frame.
"""

import gzip
import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path

from dota_items.contracts.review_method import (
    METHOD_HEROES,
    REQUIRED_CERTIFICATIONS,
    MethodObservation,
    MethodSourceQualification,
    observation_digest,
)
from dota_items.data.mechanics_source_blocks import ability_definition_blocks
from dota_items.data.review_study_artifacts import REPOSITORY, verified_reference
from dota_items.data.review_study_methods import BASE_CONFIG_SHA256, METHOD_CONFIGS, SCOPE
from dota_items.data.source_io import MAX_BYTES, parse_source_json, read_source_bytes
from dota_items.workflow import review_study_modeling as trusted_models
from dota_items.workflow.review_study_report import decision_for_case

QUALIFICATION_PATH = "knowledge/mechanics/versions/7.42a/review-method-blink-6999-v3.json"
QUALIFICATION_SHA256 = "9e095750f2c20e4c9880ffad37ee6f097b289bd6a7ed131caea84add36cf0611"
ABILITIES_PRODUCER = "src/dota_items/sources/gem_capture_v3.py"
SAMPLING = "first_tick_start_before_entity_updates"
_SEAL = object()
_MAX_LINE = 64 * 1024**2
_MAX_CAPTURE_BYTES = 256 * 1024**2


def _canonical(value):
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def _sha(value):
    return hashlib.sha256(value).hexdigest()


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _path(ref, root):
    path = Path(ref["path"])
    path = path if path.is_absolute() else root / path
    _require(path.resolve().is_relative_to(root), "Method source escapes its bound root")
    cursor = path
    while cursor != root and cursor != cursor.parent:
        _require(not cursor.is_symlink(), "Method source must not use symlinks")
        cursor = cursor.parent
    return path


def _bytes(ref, root, *, max_bytes=None):
    path = verified_reference(ref, root)
    value = read_source_bytes(path, max_bytes=MAX_BYTES if max_bytes is None else max_bytes)
    _require(_sha(value) == ref["sha256"], "Method source changed while reading")
    return value


def _json(ref, root, *, max_bytes=None):
    return parse_source_json(_bytes(ref, root, max_bytes=max_bytes))


@dataclass(frozen=True, slots=True)
class VerifiedMethodQualification:
    """Process-local result of authenticated file reads, not a public request DTO."""

    root: Path
    admitted: bool
    reason_codes: tuple
    asset_sha256: str
    receipt_sha256: str | None
    abilities_sha256: str | None
    capture_producer: tuple
    compatibility: tuple
    hero_identity: tuple
    compatibility_tree: tuple
    references: tuple
    fingerprints: tuple
    _seal: object

    def audit(self):
        return {
            "asset_sha256": self.asset_sha256,
            "receipt_sha256": self.receipt_sha256,
            "method": "antimage_blink",
            "scope": SCOPE,
            "admitted": self.admitted,
            "reason_codes": list(self.reason_codes),
            "training_allowed": False,
            "formal_advice": False,
            "action_advice": False,
            "capture_producer": dict(self.capture_producer),
            "compatibility": dict(self.compatibility),
            "hero_identity_source": dict(self.hero_identity),
            "verified_sources": [{"path": path, "sha256": sha} for path, sha in self.references],
        }


def _configuration(asset, values):
    sources = asset["repository_sources"]
    _require(
        sources["base_config"]["sha256"] == BASE_CONFIG_SHA256
        and sources["method_config"]["sha256"] == METHOD_CONFIGS["antimage_blink"][1],
        "Method configuration differs from the registered exact sources",
    )
    if "mirror_manifest" in values:
        mirror = parse_source_json(values["mirror_manifest"])
        _require(
            mirror.get("mirror") == asset["mirror"]["name"]
            and mirror.get("commit") == asset["mirror"]["commit"]
            and mirror.get("mirror_is_third_party") is True,
            "Method mirror identity mismatch",
        )
        base = Path(sources["mirror_manifest"]["path"]).parent
        for name in ("steam", "base_config", "method_config"):
            relative = Path(sources[name]["path"]).relative_to(base).as_posix()
            records = [r for r in mirror["records"] if r["file"] == relative]
            _require(
                len(records) == 1 and records[0]["sha256"] == sources[name]["sha256"],
                "Method source differs from mirror manifest",
            )
    if "steam" in values:
        fields = dict(
            line.split("=", 1) for line in values["steam"].decode().splitlines() if "=" in line
        )
        _require(
            fields.get("ClientVersion") == "6999" and fields.get("ServerVersion") == "6999",
            "Method steam build mismatch",
        )
    if "base_config" in values:
        bases = [
            b
            for b in ability_definition_blocks(values["base_config"].decode())
            if b["name"] == "ability_base"
        ]
        _require(len(bases) == 1 and bases[0]["owner"] is None, "Ambiguous ability base")
        tokens = bases[0]["tokens"]
        for key in ('"AbilityCharges"', '"AbilityChargeRestoreTime"'):
            indexes = [i for i, token in enumerate(tokens) if token == key]
            _require(
                len(indexes) == 1 and tokens[indexes[0] + 1] == '"0"',
                "Ability base charges changed",
            )
    if "method_config" in values:
        blocks = [
            b
            for b in ability_definition_blocks(values["method_config"].decode())
            if b["name"] == "antimage_blink"
        ]
        _require(
            len(blocks) == 1 and blocks[0]["owner"] == "npc_dota_hero_antimage",
            "Ambiguous exact Blink definition",
        )
        _require(
            not {'"AbilityCharges"', '"AbilityChargeRestoreTime"'} & set(blocks[0]["tokens"]),
            "Blink charge configuration is outside the qualified source",
        )


def _frames(reference, root, seconds):
    """Stream bounded lines; retain only requested seconds and their original bytes."""
    path = verified_reference(reference, root)
    found, previous = {}, (-1, -1)
    maximum = max(seconds, default=-1)
    with gzip.open(path, "rb") as stream:
        line_number = 0
        while maximum >= 0:
            raw = stream.readline(_MAX_LINE + 1)
            if not raw:
                break
            line_number += 1
            _require(len(raw) <= _MAX_LINE, "Method frame exceeds the line bound")
            frame = parse_source_json(raw)
            t, tick = frame.get("t"), frame.get("tick")
            _require(
                type(t) is int and type(tick) is int and t > previous[0] and tick > previous[1],
                "Method frame seconds/ticks are not strictly increasing",
            )
            previous = (t, tick)
            if t > maximum:
                break
            if t in seconds:
                found[t] = (frame, line_number, _sha(raw))
    verified_reference(reference, root)
    return found


def _source_root(ref, root):
    path = Path(ref["path"])
    if not path.is_absolute() or path.is_relative_to(root):
        return root
    _require(path.is_relative_to(REPOSITORY), "Method source is outside study/repository")
    return REPOSITORY


def _reference_binding(ref, root):
    bound = _source_root(ref, root)
    return tuple(sorted({"path": str(_path(ref, bound)), "sha256": ref["sha256"]}.items()))


def _compat_inventory(directory):
    if not directory.exists():
        return set()
    _require(directory.is_dir() and not directory.is_symlink(), "Invalid compatibility directory")
    paths = list(directory.rglob("*"))
    _require(not any(path.is_symlink() for path in paths), "Compatibility tree contains symlink")
    return {path.relative_to(directory).as_posix() for path in paths if path.suffix == ".py"}


def _compat_sources(ref, root, verify):
    """Authenticate the entire frozen patched Python tree, without importing it.

    The public preparation reader authenticates the manifest bytes only. The
    producer's runtime check covered this tree when capturing; this independent
    read boundary repeats it so a later changed/missing module cannot inherit
    the historical extraction certification.
    """
    bound = _source_root(ref, root)
    path = _path(ref, bound)
    if not verify(ref, bound):
        return ()
    manifest = _json(ref, bound)
    expected = manifest.get("patched")
    _require(
        manifest.get("schema") == "gem-isolated-backport/1"
        and type(expected) is dict
        and bool(expected),
        "Invalid compatibility source manifest",
    )
    directory = path.parent / "gem"
    _path({"path": str(directory)}, bound)
    for name, sha in expected.items():
        relative = Path(name)
        _require(
            type(name) is str
            and not relative.is_absolute()
            and ".." not in relative.parts
            and relative.as_posix() == name
            and relative.suffix == ".py"
            and type(sha) is str
            and len(sha) == 64
            and all(c in "0123456789abcdef" for c in sha),
            "Invalid compatibility source entry",
        )
        verify({"path": str(directory / relative), "sha256": sha}, bound)
    actual = _compat_inventory(directory)
    _require(not actual - set(expected), "Compatibility Python source set has extra files")
    # Absent expected files are reported by verify; the qualification loader keeps
    # them unknown, whereas the current-prepared strict verifier rejects them.
    return (str(directory), tuple(sorted(expected)))


def _diagnostic(asset, receipt, root, verify):
    _require(
        receipt.get("schema") == "review-study-method-state-diagnostic/1"
        and receipt.get("training_allowed") is False,
        "Method diagnostic scope mismatch",
    )
    _require(
        receipt["script"]["sha256"] == asset["diagnostic_script"]["sha256"]
        and _path(receipt["script"], root) == _path(asset["diagnostic_script"], root),
        "Method diagnostic script binding mismatch",
    )
    identity = receipt["source_identity"]
    _require(
        identity["game_file_manifest"]["sha256"]
        == asset["repository_sources"]["mirror_manifest"]["sha256"]
        and identity["commit"] == asset["mirror"]["commit"],
        "Diagnostic mirror binding mismatch",
    )
    for ref in (
        identity["hero_profile"],
        identity["game_file_manifest"],
        *identity["game_file_refs"].values(),
    ):
        verify(ref, REPOSITORY)
    matches = receipt["matches"]
    _require(
        [(m["match_id"], m["manifest"]["sha256"]) for m in matches]
        == [(m["match_id"], m["manifest_sha256"]) for m in asset["diagnostic_matches"]],
        "Method diagnostic development inputs differ",
    )
    _require(bool(matches), "Method diagnostic has no development evidence")
    producer = matches[0]["capture_producer"]
    compatibility, hero_identity, compatibility_tree = (), (), ()
    for match in matches:
        _require(match["capture_producer"] == producer, "Diagnostic capture producers differ")
        _require(
            match["partition"] == "development"
            and match["patch"] == "7.42a"
            and match["build"] == 6999
            and match["method"] == "antimage_blink"
            and match["hero"] == "npc_dota_hero_antimage"
            and match["sampling"] == SAMPLING,
            "Diagnostic match/method scope mismatch",
        )
        available = {}
        for name in (
            "manifest",
            "demo",
            "metadata",
            "capture",
            "frames",
            "projection",
            "patch_snapshot",
        ):
            available[name] = verify(match[name], root)
        for ref in match["source_snapshots"].values():
            verify(ref, root)
        _require(
            match["capture_producer"].get(ABILITIES_PRODUCER)
            == asset["repository_sources"]["abilities_producer"]["sha256"],
            "Diagnostic ability producer differs from the qualified reader",
        )
        if available["manifest"]:
            manifest = _json(match["manifest"], root)
            _require(
                manifest["compat_manifest"]["sha256"] == manifest["compat_manifest_sha256"],
                "Diagnostic compatibility manifest digest mismatch",
            )
            binding = _reference_binding(manifest["compat_manifest"], root)
            hero_binding = _reference_binding(manifest["hero_identity_source"], root)
            _require(
                not compatibility or compatibility == binding,
                "Diagnostic compatibility sources differ",
            )
            _require(
                not hero_identity or hero_identity == hero_binding,
                "Diagnostic hero identity sources differ",
            )
            compatibility, hero_identity = binding, hero_binding
            compatibility_tree = _compat_sources(manifest["compat_manifest"], root, verify)
            verify(
                manifest["hero_identity_source"],
                _source_root(manifest["hero_identity_source"], root),
            )
            for name in (
                "match_id",
                "patch",
                "build",
                "partition",
                "protocol_sha256",
                "source_snapshots",
                "capture_producer",
            ):
                _require(
                    manifest.get(name) == match[name], "Diagnostic preparation identity mismatch"
                )
            for name in ("demo", "metadata", "capture", "frames", "patch_snapshot"):
                _require(manifest[name] == match[name], "Diagnostic preparation source mismatch")
            _require(
                manifest["prepared"] == match["projection"], "Diagnostic projection source mismatch"
            )
            _require(
                set(manifest["source_snapshots"]) == set(manifest["producer"]),
                "Diagnostic source closure incomplete",
            )
            for name, ref in manifest["source_snapshots"].items():
                _require(
                    ref["sha256"] == manifest["producer"][name],
                    "Diagnostic producer digest mismatch",
                )
        if available["frames"]:
            seconds = {row["key"]["t"] for row in match["observations"]}
            frames = _frames(match["frames"], root, seconds)
            _require(
                len(seconds) == len(match["observations"]) and set(frames) == seconds,
                "Diagnostic frame missing/duplicate",
            )
            for row in match["observations"]:
                frame, line, raw_sha = frames[row["key"]["t"]]
                hi = int(row["hero_pointer"].split("/")[-1])
                ai = int(row["ability_pointer"].split("/")[-1])
                hero = frame["heroes"][hi]
                _require(
                    row["raw_line_sha256"] == raw_sha
                    and row["gzip_jsonl_line"] == line
                    and row["tick"] == frame["tick"]
                    and row["net_tick"] == frame["net_tick"]
                    and row["key"]
                    == {"match": match["match_id"], "hero": hero["hero"], "t": frame["t"]}
                    and row["hero_entity"]
                    == {"index": hero["entity_index"], "serial": hero["entity_serial"]}
                    and row["ability_pointer"] == f"/heroes/{hi}/abilities/{ai}"
                    and hero["abilities"][ai] == row["ability"],
                    "Diagnostic observation differs from its actual original frame",
                )
        if available["capture"]:
            capture = _json(match["capture"], root, max_bytes=_MAX_CAPTURE_BYTES)
            use = match["corroborating_use"]
            index = int(use["capture_pointer"].split("/")[-1])
            _require(
                capture["schema"] in ("review-study-capture/2", "review-study-capture/3")
                and capture["sampling"] == SAMPLING
                and capture["match_id"] == match["match_id"]
                and capture["game_build"] == 6999
                and (
                    not available["manifest"]
                    or capture.get("compat_manifest_sha256") == manifest["compat_manifest_sha256"]
                )
                and use["capture_pointer"] == f"/events/{index}"
                and capture["events"][index] == use["event"],
                "Diagnostic corroboration differs from original capture",
            )
    # registry_unchanged is intentionally historical; it is not an input dependency.
    return tuple(sorted(producer.items())), compatibility, hero_identity, compatibility_tree


def _stamp(path):
    stat = path.stat()
    return (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)


def revalidate_method_qualification(qualification):
    """Reject stale cached authority without hashing historical demos per match.

    Bytes were authenticated at load; immutable files must retain the same device,
    inode, size and both modification/change timestamps during this locked read.
    A changed dependency requires a fresh full qualification load, never a retry
    that silently keeps the old authority. This is a local audit boundary, not a
    signature against an administrator controlling the filesystem.
    """
    _require(
        type(qualification) is VerifiedMethodQualification
        and qualification._seal is _SEAL
        and qualification.asset_sha256 == QUALIFICATION_SHA256,
        "Method qualification must come from the trusted loader",
    )
    for path, expected in qualification.fingerprints:
        source = Path(path)
        bound_root = qualification.root if source.is_relative_to(qualification.root) else REPOSITORY
        _path({"path": path}, bound_root)
        _require(
            source.is_file() and _stamp(source) == expected,
            "Cached method dependency changed; reload qualification",
        )
    if qualification.compatibility_tree:
        directory, expected = qualification.compatibility_tree
        _require(
            not _compat_inventory(Path(directory)) - set(expected),
            "Cached compatibility source set changed; reload qualification",
        )


def load_method_qualification(root):
    """Authenticate the fixed narrow package; missing dependencies keep it unknown.

    Present-but-inconsistent bytes fail closed even when other dependencies are
    missing. No registry is read or written and no study lock is acquired here.
    """
    root = Path(root).resolve()
    missing, references, fingerprints = [], {}, {}

    def verify(ref, bound_root):
        path = _path(ref, bound_root)
        if not path.exists():
            missing.append(f"missing_dependency:{path}")
            return False
        before = _stamp(path)
        verified_reference(ref, bound_root)
        _require(_stamp(path) == before, "Method dependency changed during authentication")
        references[str(path)] = ref["sha256"]
        fingerprints[str(path)] = before
        return True

    asset_ref = {"path": QUALIFICATION_PATH, "sha256": QUALIFICATION_SHA256}
    if not verify(asset_ref, REPOSITORY):
        return VerifiedMethodQualification(
            root,
            False,
            tuple(missing),
            QUALIFICATION_SHA256,
            None,
            None,
            (),
            (),
            (),
            (),
            (),
            (),
            _SEAL,
        )
    asset = _json(asset_ref, REPOSITORY)
    _require(
        asset["schema"] == "review-study-method-qualification/1"
        and asset["patch"] == "7.42a"
        and asset["build"] == 6999
        and asset["method"] == "antimage_blink"
        and asset["hero"] == "npc_dota_hero_antimage"
        and asset["scope"] == SCOPE
        and asset["training_allowed"] is False
        and asset["formal_advice"] is False
        and asset["action_advice"] is False
        and asset["no_charge_config_verified"] is True
        and tuple(asset["certified_fields"]) == REQUIRED_CERTIFICATIONS,
        "Unregistered method qualification scope",
    )
    values = {}
    for name, ref in asset["repository_sources"].items():
        if verify(ref, REPOSITORY):
            values[name] = _bytes(ref, REPOSITORY)
    _configuration(asset, values)
    verify(asset["diagnostic_script"], root)
    producer, compatibility, hero_identity, compatibility_tree = (), (), (), ()
    if verify(asset["diagnostic_receipt"], root):
        producer, compatibility, hero_identity, compatibility_tree = _diagnostic(
            asset, _json(asset["diagnostic_receipt"], root), root, verify
        )
    result = VerifiedMethodQualification(
        root,
        not missing,
        tuple(missing),
        QUALIFICATION_SHA256,
        asset["diagnostic_receipt"]["sha256"],
        asset["repository_sources"]["abilities_producer"]["sha256"],
        producer,
        compatibility,
        hero_identity,
        compatibility_tree,
        tuple(sorted(references.items())),
        tuple(sorted(fingerprints.items())),
        _SEAL,
    )
    revalidate_method_qualification(result)
    return result


def _scalar(value, kind):
    if kind == "number":
        return value if type(value) in (int, float) and math.isfinite(value) else None
    if kind == "integer":
        return value if type(value) is int and value >= 0 else None
    return value if type(value) is bool else None


def read_prepared_methods(root, registry, mid, item, *, qualification=None):
    """Return trusted DTO pairs and JSON audit; caller must hold study_lock.

    Unsupported heroes have no method card. Missing/ambiguous own rows remain
    explicit unknown audit entries; they are never fabricated into DTO identities.
    The public preparation boundary enforces sealed evaluation access itself.
    """
    root = Path(root).resolve()
    if qualification is None:
        qualification = load_method_qualification(root)
    _require(
        type(qualification) is VerifiedMethodQualification
        and qualification._seal is _SEAL
        and qualification.root == root,
        "Method qualification must come from this study's trusted loader",
    )
    revalidate_method_qualification(qualification)
    checked = trusted_models.validate_prepared_match(root, registry, mid, item)
    projection = checked["projection"]
    manifest = _json(item["parsed"], root)
    capture = _json(manifest["capture"], root, max_bytes=_MAX_CAPTURE_BYTES)
    _require(
        manifest["compat_manifest"]["sha256"]
        == manifest["compat_manifest_sha256"]
        == capture.get("compat_manifest_sha256"),
        "Prepared method compatibility binding mismatch",
    )

    def verify_current(ref, bound):
        verified_reference(ref, bound)
        return True

    _compat_sources(manifest["compat_manifest"], root, verify_current)
    hero_source = manifest["hero_identity_source"]
    verified_reference(hero_source, _source_root(hero_source, root))
    compatibility_matches = (
        _reference_binding(manifest["compat_manifest"], root) == qualification.compatibility
    )
    hero_identity_matches = _reference_binding(hero_source, root) == qualification.hero_identity
    _require(
        manifest["match_id"] == int(mid) == projection["match_id"] == capture["match_id"]
        and manifest["build"] == projection["build"] == capture["game_build"]
        and manifest["capture"]["sha256"] == projection["source_sha256"]
        and manifest["protocol_sha256"] == registry["protocol_sha256"]
        and capture["schema"] == "review-study-capture/3"
        and capture["sampling"] == SAMPLING,
        "Prepared method capture binding mismatch",
    )
    candidates = [
        case for case in projection["cases"] if case["key"]["hero"] in METHOD_HEROES.values()
    ]
    frames = _frames(manifest["frames"], root, {case["key"]["t"] for case in candidates})
    pairs, unknown, rows = [], [], []
    seen = set()
    for case in candidates:
        decision = decision_for_case(projection, case, protocol_sha256=registry["protocol_sha256"])
        _require(decision.key not in seen, "Duplicate method decision")
        seen.add(decision.key)
        method = next(name for name, hero in METHOD_HEROES.items() if hero == decision.key.hero)
        entry = {"key": dict(case["key"]), "method": method, "tick": case["evidence"]["tick"]}
        entry["reason_codes"] = []
        selected = frames.get(decision.key.t)
        if selected is None:
            entry["reason_codes"].append("decision_frame_missing")
        else:
            frame, line, raw_sha = selected
            _require(
                frame["tick"] == case["evidence"]["tick"],
                "Method frame differs from exact evidence tick",
            )
            entry.update(
                frame_sha256=_sha(_canonical(frame)), gzip_jsonl_line=line, raw_line_sha256=raw_sha
            )
            hero_rows = frame.get("heroes")
            heroes = [
                (i, row)
                for i, row in enumerate(hero_rows if type(hero_rows) is list else [])
                if type(row) is dict and row.get("hero") == decision.key.hero
            ]
            if len(heroes) != 1:
                entry["reason_codes"].append("own_hero_missing_or_ambiguous")
            else:
                hi, hero = heroes[0]
                owners = [
                    p
                    for p in manifest["identity_check"]["players"]
                    if p["npc_name"] == decision.key.hero
                ]
                if (
                    len(owners) != 1
                    or hero.get("player_slot") != owners[0]["player_slot"]
                    or hero.get("team") != case["evidence"]["observer_team"]
                    or any(
                        _scalar(hero.get(k), "integer") is None
                        for k in ("entity_index", "entity_serial")
                    )
                ):
                    entry["reason_codes"].append("own_hero_identity_unverified")
                abilities = hero.get("abilities")
                matches = (
                    []
                    if type(abilities) is not list
                    else [
                        (i, a)
                        for i, a in enumerate(abilities)
                        if type(a) is dict and a.get("name") == method
                    ]
                )
                if len(matches) != 1:
                    entry["reason_codes"].append("exact_method_missing_or_ambiguous")
                elif hi >= 10 or matches[0][0] >= 32:
                    entry["reason_codes"].append("method_source_index_outside_capture_contract")
                if not entry["reason_codes"]:
                    ai, ability = matches[0]
                    observation = MethodObservation(
                        decision,
                        method,
                        decision.key.t,
                        frame["tick"],
                        projection["source_sha256"],
                        entry["frame_sha256"],
                        hero["entity_index"],
                        hero["entity_serial"],
                        hi,
                        ai,
                        _scalar(ability.get("level"), "integer"),
                        _scalar(ability.get("cd"), "number"),
                        _scalar(ability.get("charges"), "integer"),
                        _scalar(ability.get("in_phase"), "bool"),
                    )
                    for name in ("level", "cooldown", "charges", "in_phase"):
                        if getattr(observation, name) is None:
                            entry["reason_codes"].append(f"missing_or_invalid_{name}")
                    source_qualification = None
                    producer_matches = manifest.get("capture_producer") == dict(
                        qualification.capture_producer
                    )
                    if (
                        qualification.admitted
                        and method == "antimage_blink"
                        and producer_matches
                        and compatibility_matches
                        and hero_identity_matches
                        and decision.build == 6999
                    ):
                        source_qualification = MethodSourceQualification(
                            decision,
                            method,
                            observation_digest(observation),
                            6999,
                            BASE_CONFIG_SHA256,
                            METHOD_CONFIGS[method][1],
                            qualification.receipt_sha256,
                            REQUIRED_CERTIFICATIONS,
                            True,
                        )
                    else:
                        entry["reason_codes"].append("method_source_qualification_unavailable")
                        if not producer_matches:
                            entry["reason_codes"].append(
                                "capture_producer_outside_qualified_source"
                            )
                        if not compatibility_matches:
                            entry["reason_codes"].append("compatibility_outside_qualified_source")
                        if not hero_identity_matches:
                            entry["reason_codes"].append("hero_identity_outside_qualified_source")
                    entry.update(
                        hero_pointer=f"/heroes/{hi}",
                        ability_pointer=f"/heroes/{hi}/abilities/{ai}",
                        observation_sha256=observation_digest(observation),
                        qualified=source_qualification is not None,
                    )
                    pairs.append((observation, source_qualification))
        if "observation_sha256" not in entry:
            unknown.append(entry)
        rows.append(entry)
    for ref in (item["parsed"], manifest["capture"], manifest["frames"], item["prepared"]):
        verified_reference(ref, root)
    revalidate_method_qualification(qualification)
    return {
        "prepared": checked,
        "pairs": tuple(pairs),
        "unknown": tuple(unknown),
        "audit": {
            "schema": "review-study-method-read/1",
            "match_id": int(mid),
            "manifest": item["parsed"],
            "capture": manifest["capture"],
            "frames": manifest["frames"],
            "projection": item["prepared"],
            "compatibility": manifest["compat_manifest"],
            "hero_identity_source": hero_source,
            "qualification": qualification.audit(),
            "observations": rows,
            "unknown": unknown,
            "training_allowed": False,
            "action_advice": False,
        },
    }
