"""Consolidated builder for historical mechanics facts (v2-v26) and derived layers (v2-v17).

Replaces 41 copied versioned scripts with one parameterized entrypoint while keeping
every frozen package reproducible. From v27 on, use build_mechanics_facts_overlay.py.

    PYTHONPATH=src python scripts/build_mechanics_history.py facts --version 26 --output <DIR>
    PYTHONPATH=src python scripts/build_mechanics_history.py derived --version 17 --output <DIR>
"""

import argparse
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

from dota_items.data import mechanics_facts_history as _facts_history
from dota_items.data import mechanics_facts_v12 as _v12
from dota_items.data import mechanics_profiles_history as _profiles_history

_facts = {}
_derived = {}


def _init_facts_v2():
    import csv
    from collections import Counter

    from dota_items.data.mechanics_facts import coverage

    INPUTS = _facts_history.v2.INPUTS
    VOCAB = _facts_history.v2.VOCAB
    build_facts = _facts_history.v2.build_facts
    group_key = _facts_history.v2.group_key
    load_facts = _facts_history.v2.load_facts
    from dota_items.data.source_io import parse_source_json, read_source_bytes

    ROOT = Path(__file__).resolve().parents[1]
    V1_CASES = "knowledge/mechanics/cross-review/v1/cases.jsonl"
    ROUND1 = "knowledge/mechanics/reviews/claude-round-001/claude-review.jsonl"
    IMPLEMENTATION = (
        "src/dota_items/data/mechanics.py",
        "src/dota_items/data/mechanics_facts.py",
        "src/dota_items/data/mechanics_rules.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
    )
    FIELDS = (
        "review_id",
        "status_vs_v1",
        "round1_decision",
        "subject",
        "hero_zh",
        "name_zh",
        "mechanism",
        "mechanism_zh",
        "condition",
        "fact_ids",
        "quotes",
        "sources",
        "decision",
        "reason",
    )

    def read_jsonl(path):
        return [json.loads(line) for line in read_source_bytes(path).decode().splitlines()]

    def load_sources(repo):
        raw = {name: read_source_bytes(repo / name) for name in INPUTS}
        sources = {
            name: parse_source_json(value)
            if name.endswith(".json")
            else {"text": value.decode("utf-8")}
            for name, value in raw.items()
        }
        return raw, sources

    def review_rows(doc, terms, v1_ids, round1):
        groups = {}
        for fact in doc["facts"]:
            if fact["review"] == "needs_review":
                groups.setdefault(group_key(fact), []).append(fact)
        names = {s["subject"]: s for s in doc["subjects"]}
        rows = []
        for key in sorted(groups):
            facts = groups[key]
            first = facts[0]
            subject = names[first["subject"]]
            rows.append(
                {
                    "review_id": key,
                    "status_vs_v1": "same_group" if key in v1_ids else "new_in_v2",
                    "round1_decision": round1.get(key, ""),
                    "subject": first["subject"],
                    "hero_zh": subject.get("hero_name_zh", ""),
                    "name_zh": subject["name_zh"],
                    "mechanism": first["mechanism"],
                    "mechanism_zh": terms[first["mechanism"]]["zh"],
                    "condition": json.dumps(first["condition"], ensure_ascii=False, sort_keys=True),
                    "fact_ids": " | ".join(f["fact_id"] for f in facts),
                    "quotes": " | ".join(dict.fromkeys(f["quote"] for f in facts)),
                    "sources": " | ".join(
                        f["pointer"]["file"] + "#" + f["pointer"]["path"] for f in facts
                    ),
                    "decision": "",
                    "reason": "",
                }
            )
        return rows

    def delta(rows, v1_cases, round1):
        v2_ids = {r["review_id"] for r in rows}
        dropped = [c for c in v1_cases if c["review_id"] not in v2_ids]
        return {
            "schema": "mechanics-extraction-delta/1",
            "patch_verified": False,
            "v1_groups": len(v1_cases),
            "v2_groups": len(rows),
            "same_groups": sum(r["status_vs_v1"] == "same_group" for r in rows),
            "new_in_v2": [
                {k: r[k] for k in ("review_id", "subject", "name_zh", "mechanism", "quotes")}
                for r in rows
                if r["status_vs_v1"] == "new_in_v2"
            ],
            "dropped_from_v1_by_round1_decision": dict(
                Counter(round1.get(c["review_id"], "unreviewed") for c in dropped)
            ),
            "dropped_from_v1": [
                {
                    "review_id": c["review_id"],
                    "subject": c["subject"],
                    "name_zh": c["name_zh"],
                    "mechanism": c["mechanism"],
                    "round1_decision": round1.get(c["review_id"], ""),
                }
                for c in dropped
            ],
            "kept_by_round1_decision": dict(
                Counter(
                    r["round1_decision"] or "new" for r in rows if r["status_vs_v1"] == "same_group"
                )
            ),
            "note": (
                "Round-1 decisions are Claude's, partly revised by user answers U33/U35; "
                "they are not user approval of every group. Dropping a group v1 produced is only "
                "safe where round 1 rejected it; see dropped_from_v1_by_round1_decision."
            ),
        }

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        raw, sources = load_sources(repo)
        doc = build_facts(sources)
        load_facts(doc, sources)
        terms = {m["id"]: m for m in sources[VOCAB]["mechanisms"]}
        report = coverage(doc, terms)
        v1_cases = read_jsonl(repo / V1_CASES)
        round1 = {row["review_id"]: row["decision"] for row in read_jsonl(repo / ROUND1)}
        rows = review_rows(doc, terms, {c["review_id"] for c in v1_cases}, round1)
        report["review_groups"] = len(rows)
        changes = delta(rows, v1_cases, round1)
        output.mkdir(parents=True, exist_ok=False)
        for name, value in (
            ("facts-v2.json", doc),
            ("coverage.json", report),
            ("delta-vs-v1.json", changes),
        ):
            (output / name).write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n")
        with (output / "review.csv").open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=FIELDS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        inputs = {name: hashlib.sha256(data).hexdigest() for name, data in raw.items()}
        for name in (V1_CASES, ROUND1):
            inputs[name] = hashlib.sha256(read_source_bytes(repo / name)).hexdigest()
        manifest = {
            "schema": "mechanics-extraction-receipt/1",
            "extractor_version": doc["extractor_version"],
            "patch_verified": False,
            "input_sha256": inputs,
            "implementation_sha256": {
                name: hashlib.sha256(read_source_bytes(repo / name)).hexdigest()
                for name in IMPLEMENTATION
            },
            "output_sha256": {
                p.name: hashlib.sha256(read_source_bytes(p)).hexdigest()
                for p in sorted(output.iterdir())
            },
        }
        (output / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
        return report, changes

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument(
            "--output", required=True, type=Path, help="New directory, never overwritten"
        )
        args = parser.parse_args()
        report, changes = run(args.output)
        summary = {k: report[k] for k in ("subjects", "facts", "review", "review_groups")}
        summary.update(
            {
                "new_in_v2": len(changes["new_in_v2"]),
                "dropped_from_v1": changes["dropped_from_v1_by_round1_decision"],
            }
        )
        print(json.dumps(summary, ensure_ascii=False))

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    return SimpleNamespace(
        ROOT=ROOT,
        V1_CASES=V1_CASES,
        ROUND1=ROUND1,
        IMPLEMENTATION=IMPLEMENTATION,
        FIELDS=FIELDS,
        read_jsonl=read_jsonl,
        load_sources=load_sources,
        review_rows=review_rows,
        delta=delta,
        run=run,
    )


_facts[2] = _init_facts_v2()


def _init_facts_v3():
    import csv
    from collections import Counter

    v2script = _facts[2]
    from dota_items.data.mechanics_facts import coverage  # noqa: E402

    INPUTS = _facts_history.v3.INPUTS
    VOCAB = _facts_history.v3.VOCAB
    build_facts = _facts_history.v3.build_facts
    group_key = _facts_history.v3.group_key
    load_facts = _facts_history.v3.load_facts
    from dota_items.data.source_io import parse_source_json, read_source_bytes  # noqa: E402

    ROOT = v2script.ROOT
    IMPLEMENTATION = v2script.IMPLEMENTATION + (
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
    )

    def load_sources(repo):
        raw = {name: read_source_bytes(repo / name) for name in INPUTS}
        sources = {
            name: parse_source_json(value) if name.endswith(".json") else {"text": value.decode()}
            for name, value in raw.items()
        }
        return raw, sources

    def excluded_groups(doc, round1):
        groups = {}
        for fact in doc["excluded_facts"]:
            if fact["review"] == "needs_review":
                groups.setdefault(group_key(fact), []).append(fact)
        names = {s["subject"]: s for s in doc["subjects"]}
        return [
            {
                "review_id": key,
                "subject": facts[0]["subject"],
                "hero_zh": names[facts[0]["subject"]].get("hero_name_zh", ""),
                "name_zh": names[facts[0]["subject"]]["name_zh"],
                "mechanism": facts[0]["mechanism"],
                "context": facts[0]["condition"]["context"],
                "round1_decision": round1.get(key, ""),
                "reason": "upgrade_flag_false",
                "quotes": list(dict.fromkeys(f["quote"] for f in facts)),
            }
            for key, facts in sorted(groups.items())
        ]

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        raw, sources = load_sources(repo)
        doc = build_facts(sources)
        load_facts(doc, sources)
        terms = {m["id"]: m for m in sources[VOCAB]["mechanisms"]}
        report = coverage(doc, terms)
        v1_cases = v2script.read_jsonl(repo / v2script.V1_CASES)
        round1 = {
            r["review_id"]: r["decision"] for r in v2script.read_jsonl(repo / v2script.ROUND1)
        }
        rows = v2script.review_rows(doc, terms, {c["review_id"] for c in v1_cases}, round1)
        report["review_groups"] = len(rows)
        removed = excluded_groups(doc, round1)
        changes = {
            "schema": "mechanics-extraction-delta/2",
            "patch_verified": False,
            "base": "mechanics-extractor/2",
            "excluded_facts": len(doc["excluded_facts"]),
            "removed_review_groups": len(removed),
            "removed_by_round1_decision": dict(
                Counter(r["round1_decision"] or "new" for r in removed)
            ),
            "removed": removed,
            "note": (
                "Removed groups rest only on scepter/shard text whose Valve has-upgrade flag is "
                "false in the 2026-10-09 snapshot. Round-1 decisions judged the wording, not "
                "whether the upgrade is current."
            ),
        }
        output.mkdir(parents=True, exist_ok=False)
        for name, value in (
            ("facts-v3.json", doc),
            ("coverage.json", report),
            ("delta-vs-v2.json", changes),
        ):
            (output / name).write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n")
        with (output / "review.csv").open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=v2script.FIELDS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        inputs = {name: hashlib.sha256(data).hexdigest() for name, data in raw.items()}
        for name in (v2script.V1_CASES, v2script.ROUND1):
            inputs[name] = hashlib.sha256(read_source_bytes(repo / name)).hexdigest()
        manifest = {
            "schema": "mechanics-extraction-receipt/1",
            "extractor_version": doc["extractor_version"],
            "patch_verified": False,
            "input_sha256": inputs,
            "implementation_sha256": {
                name: hashlib.sha256(read_source_bytes(repo / name)).hexdigest()
                for name in IMPLEMENTATION
            },
            "output_sha256": {
                p.name: hashlib.sha256(read_source_bytes(p)).hexdigest()
                for p in sorted(output.iterdir())
            },
        }
        (output / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
        return report, changes

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        report, changes = run(args.output)
        summary = {k: report[k] for k in ("subjects", "facts", "review", "review_groups")}
        summary["removed"] = changes["removed_by_round1_decision"]
        print(json.dumps(summary, ensure_ascii=False))

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    return SimpleNamespace(
        ROOT=ROOT,
        IMPLEMENTATION=IMPLEMENTATION,
        load_sources=load_sources,
        excluded_groups=excluded_groups,
        run=run,
    )


_facts[3] = _init_facts_v3()


def _init_facts_v4():
    import csv
    import importlib.util

    build_reviewed = _facts_history.v4.build_reviewed
    ROOT = Path(__file__).resolve().parents[1]
    MECH = "knowledge/mechanics"
    REVIEWS = f"{MECH}/reviews"
    INPUTS = (
        f"{MECH}/extractions/v3/review.csv",
        f"{MECH}/extractions/v3/facts-v3.json",
        f"{MECH}/vocabulary-v4.json",
        f"{MECH}/retired-items-v1.json",
        f"{REVIEWS}/claude-round-001/claude-review.jsonl",
        f"{REVIEWS}/claude-round-002/new-in-v2.jsonl",
        f"{REVIEWS}/codex-round-002/codex-review.jsonl",
        f"{REVIEWS}/codex-round-003/codex-review.jsonl",
        f"{REVIEWS}/codex-round-004/codex-review.jsonl",
        f"{REVIEWS}/user-rulings-001.jsonl",
        f"{REVIEWS}/u5-verdicts-2026-11-03.jsonl",
        f"{REVIEWS}/break-check-001/break-conditions.jsonl",
        f"{REVIEWS}/break-check-001/confirmed-missing-groups.jsonl",
        "knowledge/game-files/snapshots/2026-11-02/manifest.json",
    )
    IMPLEMENTATION = (
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
        "scripts/check_break_against_game_files.py",
    )
    BASE = {"context": "base", "requires_scepter": False, "requires_shard": False}
    ITEM = {"context": "item", "requires_scepter": False, "requires_shard": False}

    def read_jsonl(repo, name):
        text = (repo / name).read_text(encoding="utf-8")
        return [json.loads(line) for line in text.splitlines() if line]

    def load_break_tags(repo):
        path = repo / "scripts/check_break_against_game_files.py"
        spec = importlib.util.spec_from_file_location("check_break", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.load_tags(repo / "knowledge/game-files/snapshots/2026-11-02")

    def ability_condition(ability):
        return {
            "context": "base",
            "requires_scepter": bool(ability.get("granted_by_scepter")),
            "requires_shard": bool(ability.get("granted_by_shard")),
        }

    def load_sources(repo):
        registry = json.loads(
            (repo / "knowledge/hero-capabilities/hero-registry.json").read_text(encoding="utf-8")
        )
        abilities = {a["name"]: a for h in registry["heroes"] for a in h["abilities"]}

        def condition_of(subject):
            return ability_condition(abilities[subject]) if subject in abilities else ITEM

        with (repo / INPUTS[0]).open(encoding="utf-8-sig") as stream:
            review_rows = [
                {
                    **row,
                    "condition": json.loads(row["condition"]),
                    "quotes": row["quotes"].split(" | "),
                }
                for row in csv.DictReader(stream)
            ]
        claude = {}
        for name in INPUTS[4:6]:
            claude.update({row["review_id"]: row for row in read_jsonl(repo, name)})
        codex = {}
        for name in INPUTS[6:8]:
            codex.update({row["review_id"]: row["decision"] for row in read_jsonl(repo, name)})
        rulings = {row["review_id"]: row for row in read_jsonl(repo, INPUTS[9])}
        conditions_rows = read_jsonl(repo, INPUTS[11])
        conditions = {r["review_id"]: r["condition_en"] for r in conditions_rows if r["review_id"]}
        subject_conditions = {
            r["subject"]: r["condition_en"] for r in conditions_rows if not r["review_id"]
        }
        audit = [
            {**row, "condition": condition_of(row["subject"])}
            for row in read_jsonl(repo, INPUTS[8])
        ]
        user_added = []
        for row in read_jsonl(repo, INPUTS[12]):
            digest = hashlib.sha256(f"{row['subject']}|break_sensitive|u47".encode()).hexdigest()[
                :20
            ]
            user_added.append(
                {
                    **row,
                    "review_id": digest,
                    "condition": condition_of(row["subject"]),
                    "condition_en": subject_conditions.get(row["subject"], []),
                }
            )
        audit_ids = {row["review_id"] for row in audit}
        review_ids = {row["review_id"] for row in review_rows}
        for rid, row in rulings.items():
            if rid not in audit_ids and rid not in review_ids:
                user_added.append({**row, "condition": condition_of(row["subject"])})
        facts = json.loads((repo / INPUTS[1]).read_text(encoding="utf-8"))["facts"]
        return {
            "review_rows": review_rows,
            "claude": claude,
            "codex": codex,
            "rulings": rulings,
            "verdicts": {row["review_id"]: row["verdict"] for row in read_jsonl(repo, INPUTS[10])},
            "break_conditions": conditions,
            "break_tags": load_break_tags(repo),
            "audit": audit,
            "user_added": user_added,
            "item_status": json.loads((repo / INPUTS[3]).read_text(encoding="utf-8"))["status"],
            "field_observations": [
                {
                    "subject": fact["subject"],
                    "mechanism": fact["mechanism"],
                    "evidence_kind": fact["evidence_kind"],
                    "value": fact["value"],
                    "fact_id": fact["fact_id"],
                }
                for fact in facts
                if fact["review"] == "auto"
            ],
        }

    def delta_of(doc):
        changed = [
            {
                key: row[key]
                for key in ("review_id", "subject_zh", "mechanism", "claude", "decision", "basis")
            }
            for row in doc["rows"]
            if row["origin"] == "v3_review" and row["claude"] != row["decision"]
        ]
        added = [
            {key: row[key] for key in ("subject_zh", "mechanism", "origin", "decision", "basis")}
            for row in doc["rows"]
            if row["origin"] != "v3_review"
        ]
        return {
            "schema": "mechanics-reviewed-delta/1",
            "changed_from_claude": changed,
            "added": added,
            "retired_rows": [
                {key: row[key] for key in ("subject_zh", "mechanism", "origin", "item_status")}
                for row in doc["retired_rows"]
            ],
            "deferred_rows": [
                {
                    key: row[key]
                    for key in ("subject_zh", "mechanism", "origin", "decision", "basis")
                }
                for row in doc["deferred_rows"]
            ],
        }

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        doc = build_reviewed(load_sources(repo))
        output.mkdir(parents=True)
        for name, value in (("facts-v4.json", doc), ("delta-vs-v3.json", delta_of(doc))):
            (output / name).write_text(
                json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
            )

        def digest(path):
            return hashlib.sha256(path.read_bytes()).hexdigest()

        manifest = {
            "schema": "mechanics-extraction-receipt/1",
            "extractor_version": doc["extractor_version"],
            "patch_verified": False,
            "input_sha256": {name: digest(repo / name) for name in INPUTS},
            "implementation_sha256": {name: digest(repo / name) for name in IMPLEMENTATION},
            "output_sha256": {path.name: digest(path) for path in sorted(output.iterdir())},
        }
        (output / "manifest.json").write_text(
            json.dumps(manifest, indent=1) + "\n", encoding="utf-8"
        )
        return doc

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        print(json.dumps(run(args.output)["counts"], ensure_ascii=False))

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    return SimpleNamespace(
        importlib=importlib,
        ROOT=ROOT,
        MECH=MECH,
        REVIEWS=REVIEWS,
        INPUTS=INPUTS,
        IMPLEMENTATION=IMPLEMENTATION,
        BASE=BASE,
        ITEM=ITEM,
        read_jsonl=read_jsonl,
        load_break_tags=load_break_tags,
        ability_condition=ability_condition,
        load_sources=load_sources,
        delta_of=delta_of,
        run=run,
    )


_facts[4] = _init_facts_v4()


def _init_facts_v5():
    v4script = _facts[4]
    build_reviewed = _facts_history.v5.build_reviewed
    ROOT = v4script.ROOT
    ROUND5 = f"{v4script.REVIEWS}/codex-round-005/codex-review.jsonl"
    ROUND6 = f"{v4script.REVIEWS}/codex-round-006/codex-review.jsonl"
    VOCABULARY = f"{v4script.MECH}/vocabulary-v5.json"
    INPUTS = (
        *(name for name in v4script.INPUTS if not name.endswith("vocabulary-v4.json")),
        VOCABULARY,
        ROUND5,
        ROUND6,
    )
    IMPLEMENTATION = (
        *v4script.IMPLEMENTATION,
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
    )

    def load_sources(repo):
        sources = v4script.load_sources(repo)
        for row in v4script.read_jsonl(repo, ROUND5):
            sources["codex"][row["review_id"]] = row["decision"]
        registry = json.loads(
            (repo / "knowledge/hero-capabilities/hero-registry.json").read_text(encoding="utf-8")
        )
        abilities = {a["name"]: a for h in registry["heroes"] for a in h["abilities"]}
        for row in v4script.read_jsonl(repo, ROUND6):
            ability = abilities.get(row["subject"])
            condition = v4script.ability_condition(ability) if ability else v4script.ITEM
            sources["audit"].append({**row, "condition": condition})
        return sources

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        doc = build_reviewed(load_sources(repo))
        output.mkdir(parents=True)
        for name, value in (("facts-v5.json", doc), ("delta-vs-v3.json", v4script.delta_of(doc))):
            (output / name).write_text(
                json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
            )

        def digest(path):
            return hashlib.sha256(path.read_bytes()).hexdigest()

        manifest = {
            "schema": "mechanics-extraction-receipt/1",
            "extractor_version": doc["extractor_version"],
            "patch_verified": False,
            "input_sha256": {name: digest(repo / name) for name in INPUTS},
            "implementation_sha256": {name: digest(repo / name) for name in IMPLEMENTATION},
            "output_sha256": {path.name: digest(path) for path in sorted(output.iterdir())},
        }
        (output / "manifest.json").write_text(
            json.dumps(manifest, indent=1) + "\n", encoding="utf-8"
        )
        return doc

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        print(json.dumps(run(args.output)["counts"], ensure_ascii=False))

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    return SimpleNamespace(
        ROOT=ROOT,
        ROUND5=ROUND5,
        ROUND6=ROUND6,
        VOCABULARY=VOCABULARY,
        INPUTS=INPUTS,
        IMPLEMENTATION=IMPLEMENTATION,
        load_sources=load_sources,
        run=run,
    )


_facts[5] = _init_facts_v5()


def _init_facts_v6():
    v4script = _facts[4]
    v5script = _facts[5]
    build_reviewed = _facts_history.v6.build_reviewed
    ROOT = v4script.ROOT
    ROUND7 = f"{v4script.REVIEWS}/codex-round-007/codex-review.jsonl"
    VOCABULARY = f"{v4script.MECH}/vocabulary-v6.json"
    INPUTS = (
        *(name for name in v5script.INPUTS if not name.endswith("vocabulary-v5.json")),
        VOCABULARY,
        ROUND7,
    )
    IMPLEMENTATION = (
        *v5script.IMPLEMENTATION,
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
    )
    UPGRADE_TAGS = {"scepter_upgrade": "scepter", "shard_upgrade": "shard"}

    def cooldown_field_values(body, context):
        """Cooldown numbers an upgrade changes, read from the game-file ability block."""
        tag = UPGRADE_TAGS[context]
        found = {}
        cooldown = body.get("AbilityCooldown")
        if isinstance(cooldown, dict):
            found["AbilityCooldown"] = {k: v for k, v in cooldown.items() if tag in k.lower()}
        values = body.get("AbilityValues")
        for key, value in (values if isinstance(values, dict) else {}).items():
            if "cooldown" not in key.lower():
                continue
            if isinstance(value, dict):
                bonus = {k: v for k, v in value.items() if tag in k.lower()}
                if bonus:
                    found[key] = bonus
            elif tag in key.lower():
                found[key] = value
        return {key: value for key, value in found.items() if value} or None

    def load_ability_bodies(repo):
        path = repo / "scripts/check_break_against_game_files.py"
        module = v4script.importlib.util.module_from_spec(
            v4script.importlib.util.spec_from_file_location("check_break", path)
        )
        module.__spec__.loader.exec_module(module)
        npc = repo / "knowledge/game-files/snapshots/2026-11-02/sources/scripts/npc"
        bodies = {}
        for file in [npc / "npc_abilities.txt", *sorted((npc / "heroes").glob("*.txt"))]:
            tree = module.parse_keyvalues(file.read_text(encoding="utf-8", errors="replace"))
            bodies.update(module.iter_abilities(tree))
        return bodies

    def load_sources(repo):
        sources = v5script.load_sources(repo)
        rows = v4script.read_jsonl(repo, ROUND7)
        sources["audit"].extend(rows)
        rulings = sources["rulings"].values()
        sources["numeric_ids"] = {row["review_id"] for row in rulings if row.get("numeric_upgrade")}
        sources["extra_rows"] = [
            {
                "review_id": row["review_id"],
                "origin": "user_added",
                "subject": row["subject"],
                "subject_zh": row["subject_zh"],
                "mechanism": row["mechanism"],
                "condition": v4script.BASE,
                "decision": row["decision"],
                "basis": f"user:{row['decision_ref']}",
                "claude": None,
                "codex": None,
                "notes_zh": [row["note_zh"]],
                "break_conditions_en": [],
                "quotes": [row["source_quote"]],
                "item_status": None,
            }
            for row in rulings
            if row.get("extra_base")
        ]
        bodies = load_ability_bodies(repo)
        sources["numeric_fields"] = {
            (row["subject"], row["condition"]["context"]): cooldown_field_values(
                bodies.get(row["subject"], {}), row["condition"]["context"]
            )
            for row in rows
            if row["mechanism"] == "cooldown_reduction"
            and row["condition"]["context"] in UPGRADE_TAGS
        }
        return sources

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        doc = build_reviewed(load_sources(repo))
        output.mkdir(parents=True)
        for name, value in (("facts-v6.json", doc), ("delta-vs-v3.json", v4script.delta_of(doc))):
            (output / name).write_text(
                json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
            )

        def digest(path):
            return hashlib.sha256(path.read_bytes()).hexdigest()

        manifest = {
            "schema": "mechanics-extraction-receipt/1",
            "extractor_version": doc["extractor_version"],
            "patch_verified": False,
            "input_sha256": {name: digest(repo / name) for name in INPUTS},
            "implementation_sha256": {name: digest(repo / name) for name in IMPLEMENTATION},
            "output_sha256": {path.name: digest(path) for path in sorted(output.iterdir())},
        }
        (output / "manifest.json").write_text(
            json.dumps(manifest, indent=1) + "\n", encoding="utf-8"
        )
        return doc

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        print(json.dumps(run(args.output)["counts"], ensure_ascii=False))

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    return SimpleNamespace(
        ROOT=ROOT,
        ROUND7=ROUND7,
        VOCABULARY=VOCABULARY,
        INPUTS=INPUTS,
        IMPLEMENTATION=IMPLEMENTATION,
        UPGRADE_TAGS=UPGRADE_TAGS,
        cooldown_field_values=cooldown_field_values,
        load_ability_bodies=load_ability_bodies,
        load_sources=load_sources,
        run=run,
    )


_facts[6] = _init_facts_v6()


def _init_facts_v7():
    v4script = _facts[4]
    v6script = _facts[6]
    from dota_items.data.mechanics import load_enums, load_vocabulary  # noqa: E402

    build_reviewed = _facts_history.v7.build_reviewed
    from dota_items.data.mechanics_interactions import evaluate_rule, load_rules  # noqa: E402

    ROOT = v4script.ROOT
    VOCABULARY = f"{v4script.MECH}/vocabulary-v7.json"
    NOTES = f"{v4script.MECH}/skill-notes-v1.json"
    RULES = f"{v4script.MECH}/rules-v1.json"
    INPUTS = (
        *(name for name in v6script.INPUTS if not name.endswith("vocabulary-v6.json")),
        VOCABULARY,
        NOTES,
        RULES,
    )
    IMPLEMENTATION = (
        *v6script.IMPLEMENTATION,
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_interactions.py",
        "scripts/build_mechanics_history.py",
    )
    ITEMS_TXT = "knowledge/game-files/snapshots/2026-11-03-items/sources/scripts/npc/items.txt"

    def root_disabled_subjects(repo):
        subjects = {
            name
            for name, body in v6script.load_ability_bodies(repo).items()
            if "ROOT_DISABLES" in str(body.get("AbilityBehavior", ""))
        }
        spec_path = repo / "scripts/check_break_against_game_files.py"
        module = v4script.importlib.util.module_from_spec(
            v4script.importlib.util.spec_from_file_location("check_break", spec_path)
        )
        module.__spec__.loader.exec_module(module)
        tree = module.parse_keyvalues(
            (repo / ITEMS_TXT).read_text(encoding="utf-8", errors="replace")
        )
        for name, body in tree.get("DOTAAbilities", tree).items():
            if isinstance(body, dict) and "ROOT_DISABLES" in str(body.get("AbilityBehavior", "")):
                subjects.add(name.removeprefix("item_"))
        return subjects

    def load_json(repo, name):
        return json.loads((repo / name).read_text(encoding="utf-8"))

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        sources = v6script.load_sources(repo)
        sources["skill_notes"] = load_json(repo, NOTES)["notes"]
        doc = build_reviewed(sources)
        registry = load_json(repo, "knowledge/hero-capabilities/hero-registry.json")
        enums = load_enums(load_json(repo, f"{v4script.MECH}/enums-v1.json"), registry["heroes"])
        terms = load_vocabulary(load_json(repo, VOCABULARY), enums)
        rules = load_rules(load_json(repo, RULES), terms)
        fields = {"ROOT_DISABLES": root_disabled_subjects(repo)}
        evaluation = {
            "schema": "mechanics-rules-evaluation/1",
            "rules": [
                {"id": rule["id"], "zh": rule["zh"], **evaluate_rule(rule, doc, fields)}
                for rule in rules
            ],
        }
        output.mkdir(parents=True)
        for name, value in (
            ("facts-v7.json", doc),
            ("delta-vs-v3.json", v4script.delta_of(doc)),
            ("rules-evaluation.json", evaluation),
        ):
            (output / name).write_text(
                json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
            )

        def digest(path):
            return hashlib.sha256(path.read_bytes()).hexdigest()

        manifest = {
            "schema": "mechanics-extraction-receipt/1",
            "extractor_version": doc["extractor_version"],
            "patch_verified": False,
            "input_sha256": {name: digest(repo / name) for name in INPUTS},
            "implementation_sha256": {name: digest(repo / name) for name in IMPLEMENTATION},
            "output_sha256": {path.name: digest(path) for path in sorted(output.iterdir())},
        }
        (output / "manifest.json").write_text(
            json.dumps(manifest, indent=1) + "\n", encoding="utf-8"
        )
        return doc, evaluation

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        print(json.dumps(run(args.output)[0]["counts"], ensure_ascii=False))

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    return SimpleNamespace(
        ROOT=ROOT,
        VOCABULARY=VOCABULARY,
        NOTES=NOTES,
        RULES=RULES,
        INPUTS=INPUTS,
        IMPLEMENTATION=IMPLEMENTATION,
        ITEMS_TXT=ITEMS_TXT,
        root_disabled_subjects=root_disabled_subjects,
        load_json=load_json,
        run=run,
    )


_facts[7] = _init_facts_v7()


def _init_facts_v8():
    v4script = _facts[4]
    v6script = _facts[6]
    v7script = _facts[7]
    from dota_items.data.mechanics import load_enums, load_vocabulary  # noqa: E402

    build_reviewed = _facts_history.v8.build_reviewed
    from dota_items.data.mechanics_interactions import evaluate_rule, load_rules  # noqa: E402

    ROOT = v4script.ROOT
    VOCABULARY = f"{v4script.MECH}/vocabulary-v8.json"
    RULES = f"{v4script.MECH}/rules-v2.json"
    ROUND8 = f"{v4script.REVIEWS}/codex-round-008/codex-review.jsonl"
    INPUTS = (
        *(
            name
            for name in v7script.INPUTS
            if not name.endswith(("vocabulary-v7.json", "rules-v1.json"))
        ),
        VOCABULARY,
        RULES,
        ROUND8,
    )
    IMPLEMENTATION = (
        *v7script.IMPLEMENTATION,
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
    )

    def load_json(repo, name):
        return json.loads((repo / name).read_text(encoding="utf-8"))

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        sources = v6script.load_sources(repo)
        sources["skill_notes"] = load_json(repo, v7script.NOTES)["notes"]
        sources["audit"].extend(v4script.read_jsonl(repo, ROUND8))
        doc = build_reviewed(sources)
        registry = load_json(repo, "knowledge/hero-capabilities/hero-registry.json")
        enums = load_enums(load_json(repo, f"{v4script.MECH}/enums-v1.json"), registry["heroes"])
        terms = load_vocabulary(load_json(repo, VOCABULARY), enums)
        rules = load_rules(load_json(repo, RULES), terms)
        fields = {"ROOT_DISABLES": v7script.root_disabled_subjects(repo)}
        evaluation = {
            "schema": "mechanics-rules-evaluation/1",
            "rules": [
                {"id": rule["id"], "zh": rule["zh"], **evaluate_rule(rule, doc, fields)}
                for rule in rules
            ],
        }
        output.mkdir(parents=True)
        for name, value in (
            ("facts-v8.json", doc),
            ("delta-vs-v3.json", v4script.delta_of(doc)),
            ("rules-evaluation.json", evaluation),
        ):
            (output / name).write_text(
                json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
            )

        def digest(path):
            return hashlib.sha256(path.read_bytes()).hexdigest()

        manifest = {
            "schema": "mechanics-extraction-receipt/1",
            "extractor_version": doc["extractor_version"],
            "patch_verified": False,
            "input_sha256": {name: digest(repo / name) for name in INPUTS},
            "implementation_sha256": {name: digest(repo / name) for name in IMPLEMENTATION},
            "output_sha256": {path.name: digest(path) for path in sorted(output.iterdir())},
        }
        (output / "manifest.json").write_text(
            json.dumps(manifest, indent=1) + "\n", encoding="utf-8"
        )
        return doc, evaluation

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        print(json.dumps(run(args.output)[0]["counts"], ensure_ascii=False))

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    return SimpleNamespace(
        ROOT=ROOT,
        VOCABULARY=VOCABULARY,
        RULES=RULES,
        ROUND8=ROUND8,
        INPUTS=INPUTS,
        IMPLEMENTATION=IMPLEMENTATION,
        load_json=load_json,
        run=run,
    )


_facts[8] = _init_facts_v8()


def _init_facts_v9():
    v4script = _facts[4]
    v6script = _facts[6]
    v7script = _facts[7]
    v8script = _facts[8]
    from dota_items.data.mechanics import load_enums, load_vocabulary  # noqa: E402

    build_reviewed = _facts_history.v9.build_reviewed
    from dota_items.data.mechanics_interactions import evaluate_rule, load_rules  # noqa: E402

    ROOT = v4script.ROOT
    VOCABULARY = f"{v4script.MECH}/vocabulary-v9.json"
    RULES = f"{v4script.MECH}/rules-v3.json"
    CORRECTIONS = f"{v4script.REVIEWS}/t5-corrections-001.jsonl"
    INPUTS = (
        *(
            name
            for name in v8script.INPUTS
            if not name.endswith(("vocabulary-v8.json", "rules-v2.json"))
        ),
        VOCABULARY,
        RULES,
        CORRECTIONS,
    )
    IMPLEMENTATION = (
        *v8script.IMPLEMENTATION,
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
    )

    def load_json(repo, name):
        return json.loads((repo / name).read_text(encoding="utf-8"))

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        sources = v6script.load_sources(repo)
        sources["skill_notes"] = load_json(repo, v7script.NOTES)["notes"]
        sources["audit"].extend(v4script.read_jsonl(repo, v8script.ROUND8))
        sources["t5_corrections"] = v4script.read_jsonl(repo, CORRECTIONS)
        registry = load_json(repo, "knowledge/hero-capabilities/hero-registry.json")
        sources["zh_names"] = {
            ability["name"]: f"{hero['name_zh']}·{ability['name_zh']}"
            for hero in registry["heroes"]
            for ability in hero["abilities"]
        }
        doc = build_reviewed(sources)
        enums = load_enums(load_json(repo, f"{v4script.MECH}/enums-v1.json"), registry["heroes"])
        terms = load_vocabulary(load_json(repo, VOCABULARY), enums)
        rules = load_rules(load_json(repo, RULES), terms)
        fields = {"ROOT_DISABLES": v7script.root_disabled_subjects(repo)}
        evaluation = {
            "schema": "mechanics-rules-evaluation/1",
            "rules": [
                {"id": rule["id"], "zh": rule["zh"], **evaluate_rule(rule, doc, fields)}
                for rule in rules
            ],
        }
        output.mkdir(parents=True)
        for name, value in (
            ("facts-v9.json", doc),
            ("delta-vs-v3.json", v4script.delta_of(doc)),
            ("rules-evaluation.json", evaluation),
        ):
            (output / name).write_text(
                json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
            )

        def digest(path):
            return hashlib.sha256(path.read_bytes()).hexdigest()

        manifest = {
            "schema": "mechanics-extraction-receipt/1",
            "extractor_version": doc["extractor_version"],
            "patch_verified": False,
            "input_sha256": {name: digest(repo / name) for name in INPUTS},
            "implementation_sha256": {name: digest(repo / name) for name in IMPLEMENTATION},
            "output_sha256": {path.name: digest(path) for path in sorted(output.iterdir())},
        }
        (output / "manifest.json").write_text(
            json.dumps(manifest, indent=1) + "\n", encoding="utf-8"
        )
        return doc, evaluation

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        print(json.dumps(run(args.output)[0]["counts"], ensure_ascii=False))

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    return SimpleNamespace(
        ROOT=ROOT,
        VOCABULARY=VOCABULARY,
        RULES=RULES,
        CORRECTIONS=CORRECTIONS,
        INPUTS=INPUTS,
        IMPLEMENTATION=IMPLEMENTATION,
        load_json=load_json,
        run=run,
    )


_facts[9] = _init_facts_v9()


def _init_facts_v10():
    v4script = _facts[4]
    v6script = _facts[6]
    v7script = _facts[7]
    v8script = _facts[8]
    v9script = _facts[9]
    from dota_items.data.mechanics import load_enums, load_vocabulary  # noqa: E402

    build_reviewed = _facts_history.v10.build_reviewed
    from dota_items.data.mechanics_interactions import evaluate_rule, load_rules  # noqa: E402

    ROOT = v4script.ROOT
    VOCABULARY = v9script.VOCABULARY
    RULES = f"{v4script.MECH}/rules-v4.json"
    CORRECTIONS = v9script.CORRECTIONS
    CORRECTIONS_2 = f"{v4script.REVIEWS}/t5-corrections-002.jsonl"
    ITEM_NAMES = "knowledge/items/sources/itemlist-schinese.json"
    INPUTS = (
        *(name for name in v9script.INPUTS if name != v9script.RULES),
        RULES,
        CORRECTIONS_2,
        ITEM_NAMES,
    )
    IMPLEMENTATION = (
        *v9script.IMPLEMENTATION,
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
    )

    def load_json(repo, name):
        return json.loads((repo / name).read_text(encoding="utf-8"))

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        sources = v6script.load_sources(repo)
        sources["skill_notes"] = load_json(repo, v7script.NOTES)["notes"]
        sources["audit"].extend(v4script.read_jsonl(repo, v8script.ROUND8))
        sources["t5_corrections"] = v4script.read_jsonl(repo, CORRECTIONS)
        sources["t5_corrections_2"] = v4script.read_jsonl(repo, CORRECTIONS_2)
        registry = load_json(repo, "knowledge/hero-capabilities/hero-registry.json")
        sources["zh_names"] = {
            ability["name"]: f"{hero['name_zh']}·{ability['name_zh']}"
            for hero in registry["heroes"]
            for ability in hero["abilities"]
        }
        for row in load_json(repo, ITEM_NAMES)["result"]["data"]["itemabilities"]:
            if row["name_loc"]:
                sources["zh_names"][row["name"].removeprefix("item_")] = row["name_loc"]
        doc = build_reviewed(sources)
        enums = load_enums(load_json(repo, f"{v4script.MECH}/enums-v1.json"), registry["heroes"])
        terms = load_vocabulary(load_json(repo, VOCABULARY), enums)
        rules = load_rules(load_json(repo, RULES), terms)
        fields = {"ROOT_DISABLES": v7script.root_disabled_subjects(repo)}
        evaluation = {
            "schema": "mechanics-rules-evaluation/1",
            "rules": [
                {"id": rule["id"], "zh": rule["zh"], **evaluate_rule(rule, doc, fields)}
                for rule in rules
            ],
        }
        output.mkdir(parents=True)
        for name, value in (
            ("facts-v10.json", doc),
            ("delta-vs-v3.json", v4script.delta_of(doc)),
            ("rules-evaluation.json", evaluation),
        ):
            (output / name).write_text(
                json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
            )

        def digest(path):
            return hashlib.sha256(path.read_bytes()).hexdigest()

        manifest = {
            "schema": "mechanics-extraction-receipt/1",
            "extractor_version": doc["extractor_version"],
            "patch_verified": False,
            "input_sha256": {name: digest(repo / name) for name in INPUTS},
            "implementation_sha256": {name: digest(repo / name) for name in IMPLEMENTATION},
            "output_sha256": {path.name: digest(path) for path in sorted(output.iterdir())},
        }
        (output / "manifest.json").write_text(
            json.dumps(manifest, indent=1) + "\n", encoding="utf-8"
        )
        return doc, evaluation

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        print(json.dumps(run(args.output)[0]["counts"], ensure_ascii=False))

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    return SimpleNamespace(
        ROOT=ROOT,
        VOCABULARY=VOCABULARY,
        RULES=RULES,
        CORRECTIONS=CORRECTIONS,
        CORRECTIONS_2=CORRECTIONS_2,
        ITEM_NAMES=ITEM_NAMES,
        INPUTS=INPUTS,
        IMPLEMENTATION=IMPLEMENTATION,
        load_json=load_json,
        run=run,
    )


_facts[10] = _init_facts_v10()


def _init_facts_v11():
    v4script = _facts[4]
    v6script = _facts[6]
    v7script = _facts[7]
    v8script = _facts[8]
    v9script = _facts[9]
    v10script = _facts[10]
    from dota_items.data.mechanics import load_enums, load_vocabulary  # noqa: E402

    build_reviewed = _facts_history.v11.build_reviewed
    from dota_items.data.mechanics_interactions import evaluate_rule, load_rules  # noqa: E402

    ROOT = v4script.ROOT
    VOCABULARY = f"{v4script.MECH}/vocabulary-v10.json"
    RULES = v10script.RULES
    CORRECTIONS = v10script.CORRECTIONS
    CORRECTIONS_2 = v10script.CORRECTIONS_2
    ADOPTIONS = f"{v4script.REVIEWS}/audit-adoptions-001.jsonl"
    ITEM_NAMES = v10script.ITEM_NAMES
    INPUTS = (
        *(name for name in v10script.INPUTS if name != v9script.VOCABULARY),
        VOCABULARY,
        ADOPTIONS,
    )
    IMPLEMENTATION = (
        *v10script.IMPLEMENTATION,
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
    )

    def load_json(repo, name):
        return json.loads((repo / name).read_text(encoding="utf-8"))

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        sources = v6script.load_sources(repo)
        sources["skill_notes"] = load_json(repo, v7script.NOTES)["notes"]
        sources["audit"].extend(v4script.read_jsonl(repo, v8script.ROUND8))
        sources["t5_corrections"] = v4script.read_jsonl(repo, CORRECTIONS)
        sources["t5_corrections_2"] = v4script.read_jsonl(repo, CORRECTIONS_2)
        sources["audit_adoptions"] = v4script.read_jsonl(repo, ADOPTIONS)
        registry = load_json(repo, "knowledge/hero-capabilities/hero-registry.json")
        sources["zh_names"] = {
            ability["name"]: f"{hero['name_zh']}·{ability['name_zh']}"
            for hero in registry["heroes"]
            for ability in hero["abilities"]
        }
        for row in load_json(repo, ITEM_NAMES)["result"]["data"]["itemabilities"]:
            if row["name_loc"]:
                sources["zh_names"][row["name"].removeprefix("item_")] = row["name_loc"]
        doc = build_reviewed(sources)
        enums = load_enums(load_json(repo, f"{v4script.MECH}/enums-v1.json"), registry["heroes"])
        terms = load_vocabulary(load_json(repo, VOCABULARY), enums)
        rules = load_rules(load_json(repo, RULES), terms)
        fields = {"ROOT_DISABLES": v7script.root_disabled_subjects(repo)}
        evaluation = {
            "schema": "mechanics-rules-evaluation/1",
            "rules": [
                {"id": rule["id"], "zh": rule["zh"], **evaluate_rule(rule, doc, fields)}
                for rule in rules
            ],
        }
        output.mkdir(parents=True)
        for name, value in (
            ("facts-v11.json", doc),
            ("delta-vs-v3.json", v4script.delta_of(doc)),
            ("rules-evaluation.json", evaluation),
        ):
            (output / name).write_text(
                json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
            )

        def digest(path):
            return hashlib.sha256(path.read_bytes()).hexdigest()

        manifest = {
            "schema": "mechanics-extraction-receipt/1",
            "extractor_version": doc["extractor_version"],
            "patch_verified": False,
            "input_sha256": {name: digest(repo / name) for name in INPUTS},
            "implementation_sha256": {name: digest(repo / name) for name in IMPLEMENTATION},
            "output_sha256": {path.name: digest(path) for path in sorted(output.iterdir())},
        }
        (output / "manifest.json").write_text(
            json.dumps(manifest, indent=1) + "\n", encoding="utf-8"
        )
        return doc, evaluation

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        print(json.dumps(run(args.output)[0]["counts"], ensure_ascii=False))

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    return SimpleNamespace(
        ROOT=ROOT,
        VOCABULARY=VOCABULARY,
        RULES=RULES,
        CORRECTIONS=CORRECTIONS,
        CORRECTIONS_2=CORRECTIONS_2,
        ADOPTIONS=ADOPTIONS,
        ITEM_NAMES=ITEM_NAMES,
        INPUTS=INPUTS,
        IMPLEMENTATION=IMPLEMENTATION,
        load_json=load_json,
        run=run,
    )


_facts[11] = _init_facts_v11()


def _init_facts_v12():
    v4script = _facts[4]
    v6script = _facts[6]
    v7script = _facts[7]
    v8script = _facts[8]
    v10script = _facts[10]
    v11script = _facts[11]
    from dota_items.data.mechanics import load_enums, load_vocabulary  # noqa: E402
    from dota_items.data.mechanics_facts_v12 import build_reviewed  # noqa: E402
    from dota_items.data.mechanics_interactions import evaluate_rule, load_rules  # noqa: E402

    ROOT = v4script.ROOT
    VOCABULARY = f"{v4script.MECH}/vocabulary-v11.json"
    RULES = f"{v4script.MECH}/rules-v5.json"
    CORRECTIONS = v10script.CORRECTIONS
    CORRECTIONS_2 = v10script.CORRECTIONS_2
    ADOPTIONS = v11script.ADOPTIONS
    RULINGS = f"{v4script.REVIEWS}/recheck-rulings-001.jsonl"
    ITEM_NAMES = v10script.ITEM_NAMES
    INPUTS = (
        *(n for n in v11script.INPUTS if n not in (v11script.VOCABULARY, v11script.RULES)),
        VOCABULARY,
        RULES,
        RULINGS,
    )
    IMPLEMENTATION = (
        *v11script.IMPLEMENTATION,
        "src/dota_items/data/mechanics_facts_v12.py",
        "scripts/build_mechanics_history.py",
    )

    def load_json(repo, name):
        return json.loads((repo / name).read_text(encoding="utf-8"))

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        sources = v6script.load_sources(repo)
        sources["skill_notes"] = load_json(repo, v7script.NOTES)["notes"]
        sources["audit"].extend(v4script.read_jsonl(repo, v8script.ROUND8))
        sources["t5_corrections"] = v4script.read_jsonl(repo, CORRECTIONS)
        sources["t5_corrections_2"] = v4script.read_jsonl(repo, CORRECTIONS_2)
        sources["audit_adoptions"] = v4script.read_jsonl(repo, ADOPTIONS)
        sources["recheck_rulings"] = v4script.read_jsonl(repo, RULINGS)
        registry = load_json(repo, "knowledge/hero-capabilities/hero-registry.json")
        sources["zh_names"] = {
            ability["name"]: f"{hero['name_zh']}·{ability['name_zh']}"
            for hero in registry["heroes"]
            for ability in hero["abilities"]
        }
        for row in load_json(repo, ITEM_NAMES)["result"]["data"]["itemabilities"]:
            if row["name_loc"]:
                sources["zh_names"][row["name"].removeprefix("item_")] = row["name_loc"]
        doc = build_reviewed(sources)
        enums = load_enums(load_json(repo, f"{v4script.MECH}/enums-v1.json"), registry["heroes"])
        terms = load_vocabulary(load_json(repo, VOCABULARY), enums)
        rules = load_rules(load_json(repo, RULES), terms)
        fields = {"ROOT_DISABLES": v7script.root_disabled_subjects(repo)}
        evaluation = {
            "schema": "mechanics-rules-evaluation/1",
            "rules": [
                {"id": rule["id"], "zh": rule["zh"], **evaluate_rule(rule, doc, fields)}
                for rule in rules
            ],
        }
        output.mkdir(parents=True)
        for name, value in (
            ("facts-v12.json", doc),
            ("delta-vs-v3.json", v4script.delta_of(doc)),
            ("rules-evaluation.json", evaluation),
        ):
            (output / name).write_text(
                json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
            )

        def digest(path):
            return hashlib.sha256(path.read_bytes()).hexdigest()

        manifest = {
            "schema": "mechanics-extraction-receipt/1",
            "extractor_version": doc["extractor_version"],
            "patch_verified": False,
            "input_sha256": {name: digest(repo / name) for name in INPUTS},
            "implementation_sha256": {name: digest(repo / name) for name in IMPLEMENTATION},
            "output_sha256": {path.name: digest(path) for path in sorted(output.iterdir())},
        }
        (output / "manifest.json").write_text(
            json.dumps(manifest, indent=1) + "\n", encoding="utf-8"
        )
        return doc, evaluation

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        print(json.dumps(run(args.output)[0]["counts"], ensure_ascii=False))

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    return SimpleNamespace(
        ROOT=ROOT,
        VOCABULARY=VOCABULARY,
        RULES=RULES,
        CORRECTIONS=CORRECTIONS,
        CORRECTIONS_2=CORRECTIONS_2,
        ADOPTIONS=ADOPTIONS,
        RULINGS=RULINGS,
        ITEM_NAMES=ITEM_NAMES,
        INPUTS=INPUTS,
        IMPLEMENTATION=IMPLEMENTATION,
        load_json=load_json,
        run=run,
    )


_facts[12] = _init_facts_v12()


def _init_facts_v13():
    _ns = SimpleNamespace()
    v4script = _facts[4]
    v6script = _facts[6]
    v7script = _facts[7]
    v8script = _facts[8]
    v12script = _facts[12]
    from dota_items.data.mechanics import load_enums, load_vocabulary  # noqa: E402

    build_reviewed = _facts_history.v13.build_reviewed
    from dota_items.data.mechanics_graph_v2 import annotate_evaluation  # noqa: E402
    from dota_items.data.mechanics_interactions import evaluate_rule, load_rules  # noqa: E402

    ROOT = v4script.ROOT
    VOCABULARY = f"{v4script.MECH}/vocabulary-v13.json"
    RULES = f"{v4script.MECH}/rules-v7.json"
    CORRECTIONS = v12script.CORRECTIONS
    CORRECTIONS_2 = v12script.CORRECTIONS_2
    ADOPTIONS = v12script.ADOPTIONS
    RULINGS = v12script.RULINGS
    ITEM_NAMES = v12script.ITEM_NAMES
    REGISTRY = "knowledge/hero-capabilities/hero-registry.json"
    ENUMS = f"{v4script.MECH}/enums-v1.json"
    V13_INPUTS = f"{v4script.REVIEWS}/v13-inputs-001.json"
    SLOW_RULINGS = f"{v4script.REVIEWS}/slow-rulings-001.jsonl"
    TERRAIN_RULINGS = f"{v4script.REVIEWS}/terrain-rulings-001.jsonl"
    FEEDBACK = (
        f"{v4script.REVIEWS}/u5-verdicts-2026-11-03.jsonl",
        f"{v4script.REVIEWS}/u5-spot-check-002/verdicts-2026-11-05.jsonl",
    )
    CONDITION_ROUNDS = tuple(
        (number, f"{v4script.REVIEWS}/codex-round-00{number}/codex-review.jsonl")
        for number in range(2, 9)
    )
    GAME_FILES = (
        "knowledge/game-files/snapshots/2026-11-02/sources/scripts/npc/npc_abilities.txt",
        "knowledge/game-files/snapshots/2026-11-03-items/sources/scripts/npc/items.txt",
    )
    HERO_SCRIPTS = "knowledge/game-files/snapshots/2026-11-02/sources/scripts/npc/heroes"
    IMPLEMENTATION = (
        *v12script.IMPLEMENTATION,
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_graph_v2.py",
        "src/dota_items/data/mechanics.py",
        "src/dota_items/data/mechanics_interactions.py",
        "scripts/build_mechanics_history.py",
    )

    def digest_implementation(repo=ROOT):
        return {
            name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in IMPLEMENTATION
        }

    IMPLEMENTATION_AT_IMPORT = digest_implementation()

    def declared_inputs(repo=ROOT):
        """Every file a build reads, including the per-hero scripts a helper walks."""
        heroes = sorted(
            path.relative_to(repo).as_posix() for path in (repo / HERO_SCRIPTS).glob("*.txt")
        )
        return tuple(
            dict.fromkeys(
                (
                    *(
                        n
                        for n in v12script.INPUTS
                        if n not in (v12script.VOCABULARY, v12script.RULES)
                    ),
                    VOCABULARY,
                    RULES,
                    SLOW_RULINGS,
                    TERRAIN_RULINGS,
                    REGISTRY,
                    ENUMS,
                    V13_INPUTS,
                    *FEEDBACK,
                    *(path for _, path in CONDITION_ROUNDS),
                    *GAME_FILES,
                    *heroes,
                )
            )
        )

    def digest_inputs(repo=ROOT):
        return {
            name: hashlib.sha256((repo / name).read_bytes()).hexdigest()
            for name in declared_inputs(repo)
        }

    def _changed(before, after):
        """Names that differ, including files that appeared or were deleted."""
        return sorted(
            name for name in before.keys() | after.keys() if before.get(name) != after.get(name)
        )

    def load_json(repo, name):
        return json.loads((repo / name).read_text(encoding="utf-8"))

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        before = _ns.digest_inputs(repo)
        sources = v6script.load_sources(repo)
        sources["skill_notes"] = load_json(repo, v7script.NOTES)["notes"]
        sources["audit"].extend(v4script.read_jsonl(repo, v8script.ROUND8))
        sources["t5_corrections"] = v4script.read_jsonl(repo, CORRECTIONS)
        sources["t5_corrections_2"] = v4script.read_jsonl(repo, CORRECTIONS_2)
        sources["audit_adoptions"] = v4script.read_jsonl(repo, ADOPTIONS)
        sources["recheck_rulings"] = v4script.read_jsonl(repo, RULINGS)
        extra = load_json(repo, V13_INPUTS)
        sources["v13_rulings"] = [
            *extra["rulings"],
            *v4script.read_jsonl(repo, SLOW_RULINGS),
            *v4script.read_jsonl(repo, TERRAIN_RULINGS),
        ]
        sources["v13_notes"] = extra["notes"]
        sources["feedback_corrections"] = extra["corrections"]
        sources["user_feedback"] = [
            {**row, "file": name} for name in FEEDBACK for row in v4script.read_jsonl(repo, name)
        ]
        sources["condition_reviews"] = [
            {**row, "round": number, "reviewer": "codex"}
            for number, name in CONDITION_ROUNDS
            for row in v4script.read_jsonl(repo, name)
        ]
        registry = load_json(repo, "knowledge/hero-capabilities/hero-registry.json")
        sources["zh_names"] = {
            ability["name"]: f"{hero['name_zh']}·{ability['name_zh']}"
            for hero in registry["heroes"]
            for ability in hero["abilities"]
        }
        for row in load_json(repo, ITEM_NAMES)["result"]["data"]["itemabilities"]:
            if row["name_loc"]:
                sources["zh_names"][row["name"].removeprefix("item_")] = row["name_loc"]
        doc = build_reviewed(sources, v12=_v12)
        enums = load_enums(load_json(repo, f"{v4script.MECH}/enums-v1.json"), registry["heroes"])
        terms = load_vocabulary(load_json(repo, VOCABULARY), enums)
        rules = load_rules(load_json(repo, RULES), terms)
        fields = {"ROOT_DISABLES": v7script.root_disabled_subjects(repo)}
        evaluation = annotate_evaluation(
            {
                "schema": "mechanics-rules-evaluation/1",
                "rules": [
                    {"id": rule["id"], "zh": rule["zh"], **_ns.evaluate_rule(rule, doc, fields)}
                    for rule in rules
                ],
            },
            rules,
        )
        changed = _changed(before, _ns.digest_inputs(repo))
        changed += _changed(IMPLEMENTATION_AT_IMPORT, digest_implementation(repo))
        if changed:
            raise ValueError(f"Inputs changed during the build: {changed}")
        output.mkdir(parents=True)
        for name, value in (
            ("facts-v13.json", doc),
            ("delta-vs-v3.json", v4script.delta_of(doc)),
            ("rules-evaluation.json", evaluation),
        ):
            (output / name).write_text(
                json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
            )

        def digest(path):
            return hashlib.sha256(path.read_bytes()).hexdigest()

        manifest = {
            "schema": "mechanics-extraction-receipt/1",
            "extractor_version": doc["extractor_version"],
            "patch_verified": False,
            "input_sha256": before,
            "implementation_sha256": {name: digest(repo / name) for name in IMPLEMENTATION},
            "output_sha256": {path.name: digest(path) for path in sorted(output.iterdir())},
        }
        (output / "manifest.json").write_text(
            json.dumps(manifest, indent=1) + "\n", encoding="utf-8"
        )
        return doc, evaluation

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        print(json.dumps(run(args.output)[0]["counts"], ensure_ascii=False))

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    _ns.__dict__.update(
        evaluate_rule=evaluate_rule,
        ROOT=ROOT,
        VOCABULARY=VOCABULARY,
        RULES=RULES,
        CORRECTIONS=CORRECTIONS,
        CORRECTIONS_2=CORRECTIONS_2,
        ADOPTIONS=ADOPTIONS,
        RULINGS=RULINGS,
        ITEM_NAMES=ITEM_NAMES,
        REGISTRY=REGISTRY,
        ENUMS=ENUMS,
        V13_INPUTS=V13_INPUTS,
        SLOW_RULINGS=SLOW_RULINGS,
        TERRAIN_RULINGS=TERRAIN_RULINGS,
        FEEDBACK=FEEDBACK,
        CONDITION_ROUNDS=CONDITION_ROUNDS,
        GAME_FILES=GAME_FILES,
        HERO_SCRIPTS=HERO_SCRIPTS,
        IMPLEMENTATION=IMPLEMENTATION,
        digest_implementation=digest_implementation,
        IMPLEMENTATION_AT_IMPORT=IMPLEMENTATION_AT_IMPORT,
        declared_inputs=declared_inputs,
        digest_inputs=digest_inputs,
        _changed=_changed,
        load_json=load_json,
        run=run,
    )
    return _ns


_facts[13] = _init_facts_v13()


def _init_facts_v14():
    _ns = SimpleNamespace()
    v4script = _facts[4]
    v7script = _facts[7]
    v13script = _facts[13]
    from dota_items.data.mechanics import load_enums, load_vocabulary  # noqa: E402

    build_reviewed = _facts_history.v14.build_reviewed
    from dota_items.data.mechanics_graph_v2 import annotate_evaluation  # noqa: E402
    from dota_items.data.mechanics_interactions import evaluate_rule, load_rules  # noqa: E402

    ROOT = v4script.ROOT
    BASE = f"{v4script.MECH}/extractions/v13/facts-v13.json"
    VOCABULARY = v13script.VOCABULARY
    RULES = v13script.RULES
    REGISTRY = v13script.REGISTRY
    ENUMS = v13script.ENUMS
    INPUTS_FILE = f"{v4script.REVIEWS}/v14-inputs-001.json"
    FEEDBACK = f"{v4script.REVIEWS}/u5-spot-check-002/verdicts-2026-11-06.jsonl"
    IMPLEMENTATION = (
        *v13script.IMPLEMENTATION,
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
    )

    def declared_inputs(repo=ROOT):
        heroes = sorted(
            path.relative_to(repo).as_posix()
            for path in (repo / v13script.HERO_SCRIPTS).glob("*.txt")
        )
        return (
            BASE,
            INPUTS_FILE,
            FEEDBACK,
            VOCABULARY,
            RULES,
            REGISTRY,
            ENUMS,
            *v13script.GAME_FILES,
            *heroes,
        )

    def _digest_all(repo, names):
        return {name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in names}

    IMPLEMENTATION_AT_IMPORT = _digest_all(ROOT, IMPLEMENTATION)

    def load_json(repo, name):
        return json.loads((repo / name).read_text(encoding="utf-8"))

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        before = _digest_all(repo, declared_inputs(repo))
        feedback = [{**row, "file": FEEDBACK} for row in v4script.read_jsonl(repo, FEEDBACK)]
        doc = build_reviewed(
            load_json(repo, BASE), load_json(repo, INPUTS_FILE), feedback, v12=_v12
        )
        registry = load_json(repo, REGISTRY)
        enums = load_enums(load_json(repo, ENUMS), registry["heroes"])
        terms = load_vocabulary(load_json(repo, VOCABULARY), enums)
        rules = load_rules(load_json(repo, RULES), terms)
        fields = {"ROOT_DISABLES": v7script.root_disabled_subjects(repo)}
        evaluation = annotate_evaluation(
            {
                "schema": "mechanics-rules-evaluation/1",
                "rules": [
                    {"id": rule["id"], "zh": rule["zh"], **_ns.evaluate_rule(rule, doc, fields)}
                    for rule in rules
                ],
            },
            rules,
        )
        changed = v13script._changed(before, _digest_all(repo, declared_inputs(repo)))
        changed += v13script._changed(IMPLEMENTATION_AT_IMPORT, _digest_all(repo, IMPLEMENTATION))
        if changed:
            raise ValueError(f"Inputs changed during the build: {changed}")
        output.mkdir(parents=True)
        for name, value in (("facts-v14.json", doc), ("rules-evaluation.json", evaluation)):
            (output / name).write_text(
                json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
            )
        manifest = {
            "schema": "mechanics-extraction-receipt/1",
            "extractor_version": doc["extractor_version"],
            "patch_verified": False,
            "input_sha256": before,
            "implementation_sha256": IMPLEMENTATION_AT_IMPORT,
            "output_sha256": _digest_all(output, ("facts-v14.json", "rules-evaluation.json")),
        }
        (output / "manifest.json").write_text(
            json.dumps(manifest, indent=1) + "\n", encoding="utf-8"
        )
        return doc, evaluation

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        print(json.dumps(run(args.output)[0]["counts"], ensure_ascii=False))

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    _ns.__dict__.update(
        evaluate_rule=evaluate_rule,
        ROOT=ROOT,
        BASE=BASE,
        VOCABULARY=VOCABULARY,
        RULES=RULES,
        REGISTRY=REGISTRY,
        ENUMS=ENUMS,
        INPUTS_FILE=INPUTS_FILE,
        FEEDBACK=FEEDBACK,
        IMPLEMENTATION=IMPLEMENTATION,
        declared_inputs=declared_inputs,
        _digest_all=_digest_all,
        IMPLEMENTATION_AT_IMPORT=IMPLEMENTATION_AT_IMPORT,
        load_json=load_json,
        run=run,
    )
    return _ns


_facts[14] = _init_facts_v14()


def _init_facts_v15():
    _ns = SimpleNamespace()
    v4script = _facts[4]
    v7script = _facts[7]
    v13script = _facts[13]
    from dota_items.data.mechanics import load_enums, load_vocabulary  # noqa: E402

    build_reviewed = _facts_history.v15.build_reviewed
    from dota_items.data.mechanics_graph_v2 import annotate_evaluation  # noqa: E402
    from dota_items.data.mechanics_interactions import evaluate_rule, load_rules  # noqa: E402
    from dota_items.data.mechanics_rules_v8 import expand_rules  # noqa: E402

    ROOT = v4script.ROOT
    BASE = f"{v4script.MECH}/extractions/v14/facts-v14.json"
    VOCABULARY = v13script.VOCABULARY
    RULES = f"{v4script.MECH}/rules-v8.json"
    REGISTRY = v13script.REGISTRY
    ENUMS = v13script.ENUMS
    INPUTS_FILE = f"{v4script.REVIEWS}/v15-inputs-001.json"
    FEEDBACK = f"{v4script.REVIEWS}/u5-spot-check-002/verdicts-2026-11-06b.jsonl"
    IMPLEMENTATION = (
        *v13script.IMPLEMENTATION,
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_rules_v8.py",
        "scripts/build_mechanics_history.py",
    )

    def declared_inputs(repo=ROOT):
        heroes = sorted(
            path.relative_to(repo).as_posix()
            for path in (repo / v13script.HERO_SCRIPTS).glob("*.txt")
        )
        return (
            BASE,
            INPUTS_FILE,
            FEEDBACK,
            VOCABULARY,
            RULES,
            REGISTRY,
            ENUMS,
            *v13script.GAME_FILES,
            *heroes,
        )

    def _digest_all(repo, names):
        return {name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in names}

    IMPLEMENTATION_AT_IMPORT = _digest_all(ROOT, IMPLEMENTATION)

    def load_json(repo, name):
        return json.loads((repo / name).read_text(encoding="utf-8"))

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        before = _digest_all(repo, declared_inputs(repo))
        feedback = [{**row, "file": FEEDBACK} for row in v4script.read_jsonl(repo, FEEDBACK)]
        doc = build_reviewed(
            load_json(repo, BASE), load_json(repo, INPUTS_FILE), feedback, v12=_v12
        )
        registry = load_json(repo, REGISTRY)
        enums = load_enums(load_json(repo, ENUMS), registry["heroes"])
        terms = load_vocabulary(load_json(repo, VOCABULARY), enums)
        rules = expand_rules(load_rules(load_json(repo, RULES), terms), registry["heroes"], doc)
        fields = {"ROOT_DISABLES": v7script.root_disabled_subjects(repo)}
        evaluation = annotate_evaluation(
            {
                "schema": "mechanics-rules-evaluation/1",
                "rules": [
                    {"id": rule["id"], "zh": rule["zh"], **_ns.evaluate_rule(rule, doc, fields)}
                    for rule in rules
                ],
            },
            rules,
        )
        changed = v13script._changed(before, _digest_all(repo, declared_inputs(repo)))
        changed += v13script._changed(IMPLEMENTATION_AT_IMPORT, _digest_all(repo, IMPLEMENTATION))
        if changed:
            raise ValueError(f"Inputs changed during the build: {changed}")
        output.mkdir(parents=True)
        expanded = {"schema": "mechanics-rules/1", "source": RULES, "rules": rules}
        for name, value in (
            ("facts-v15.json", doc),
            ("rules-evaluation.json", evaluation),
            ("rules-expanded.json", expanded),
        ):
            (output / name).write_text(
                json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
            )
        manifest = {
            "schema": "mechanics-extraction-receipt/1",
            "extractor_version": doc["extractor_version"],
            "patch_verified": False,
            "input_sha256": before,
            "implementation_sha256": IMPLEMENTATION_AT_IMPORT,
            "output_sha256": _digest_all(
                output, ("facts-v15.json", "rules-evaluation.json", "rules-expanded.json")
            ),
        }
        (output / "manifest.json").write_text(
            json.dumps(manifest, indent=1) + "\n", encoding="utf-8"
        )
        return doc, evaluation

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        print(json.dumps(run(args.output)[0]["counts"], ensure_ascii=False))

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    _ns.__dict__.update(
        evaluate_rule=evaluate_rule,
        ROOT=ROOT,
        BASE=BASE,
        VOCABULARY=VOCABULARY,
        RULES=RULES,
        REGISTRY=REGISTRY,
        ENUMS=ENUMS,
        INPUTS_FILE=INPUTS_FILE,
        FEEDBACK=FEEDBACK,
        IMPLEMENTATION=IMPLEMENTATION,
        declared_inputs=declared_inputs,
        _digest_all=_digest_all,
        IMPLEMENTATION_AT_IMPORT=IMPLEMENTATION_AT_IMPORT,
        load_json=load_json,
        run=run,
    )
    return _ns


_facts[15] = _init_facts_v15()


def _init_facts_v16():
    _ns = SimpleNamespace()
    v4script = _facts[4]
    v7script = _facts[7]
    v13script = _facts[13]
    from dota_items.data.mechanics import load_enums, load_vocabulary  # noqa: E402

    build_reviewed = _facts_history.v16.build_reviewed
    from dota_items.data.mechanics_graph_v2 import annotate_evaluation  # noqa: E402
    from dota_items.data.mechanics_interactions import evaluate_rule, load_rules  # noqa: E402
    from dota_items.data.mechanics_rules_v8 import expand_rules  # noqa: E402

    ROOT = v4script.ROOT
    BASE = f"{v4script.MECH}/extractions/v15/facts-v15.json"
    VOCABULARY = v13script.VOCABULARY
    RULES = f"{v4script.MECH}/rules-v9.json"
    REGISTRY = v13script.REGISTRY
    ENUMS = v13script.ENUMS
    INPUTS_FILE = f"{v4script.REVIEWS}/v16-inputs-001.json"
    RESOLUTIONS = f"{v4script.REVIEWS}/feedback-resolutions-001.json"
    SAMPLE = f"{v4script.REVIEWS}/u5-spot-check-002/sample.json"
    V4 = f"{v4script.MECH}/extractions/v4/facts-v4.json"
    ROUND_ONE = f"{v4script.REVIEWS}/u5-verdicts-2026-11-03.jsonl"
    IMPLEMENTATION = (
        *v13script.IMPLEMENTATION,
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_rules_v8.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_feedback.py",
        "scripts/build_mechanics_history.py",
    )

    def declared_inputs(repo=ROOT):
        heroes = sorted(
            path.relative_to(repo).as_posix()
            for path in (repo / v13script.HERO_SCRIPTS).glob("*.txt")
        )
        return (
            BASE,
            INPUTS_FILE,
            RESOLUTIONS,
            SAMPLE,
            V4,
            VOCABULARY,
            RULES,
            REGISTRY,
            ENUMS,
            *v13script.GAME_FILES,
            *heroes,
        )

    def _digest_all(repo, names):
        return {name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in names}

    IMPLEMENTATION_AT_IMPORT = _digest_all(ROOT, IMPLEMENTATION)

    def claims(repo):
        """What each reviewed row claimed when the user looked, by review id and feedback file."""
        out = {}
        for row in load_json(repo, V4)["rows"]:
            out.setdefault(row["review_id"], {})[ROUND_ONE] = {
                "mechanism": row["mechanism"],
                "decision": row["claude"],
            }
        second = "knowledge/mechanics/reviews/u5-spot-check-002/verdicts-2026-11-0"
        for row in load_json(repo, SAMPLE)["rows"]:
            claim = {"mechanism": row["m"], "decision": "accept" if row["d"] == "有" else "reject"}
            for suffix in ("5.jsonl", "6.jsonl", "6b.jsonl"):
                out.setdefault(row["review_id"], {})[second + suffix] = claim
        return out

    def load_json(repo, name):
        return json.loads((repo / name).read_text(encoding="utf-8"))

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        before = _digest_all(repo, declared_inputs(repo))
        doc = build_reviewed(
            load_json(repo, BASE),
            load_json(repo, INPUTS_FILE),
            load_json(repo, RESOLUTIONS)["corrections"],
            claims(repo),
            v12=_v12,
        )
        registry = load_json(repo, REGISTRY)
        enums = load_enums(load_json(repo, ENUMS), registry["heroes"])
        terms = load_vocabulary(load_json(repo, VOCABULARY), enums)
        rules = expand_rules(load_rules(load_json(repo, RULES), terms), registry["heroes"], doc)
        fields = {"ROOT_DISABLES": v7script.root_disabled_subjects(repo)}
        evaluation = annotate_evaluation(
            {
                "schema": "mechanics-rules-evaluation/1",
                "rules": [
                    {"id": rule["id"], "zh": rule["zh"], **_ns.evaluate_rule(rule, doc, fields)}
                    for rule in rules
                ],
            },
            rules,
        )
        changed = v13script._changed(before, _digest_all(repo, declared_inputs(repo)))
        changed += v13script._changed(IMPLEMENTATION_AT_IMPORT, _digest_all(repo, IMPLEMENTATION))
        if changed:
            raise ValueError(f"Inputs changed during the build: {changed}")
        output.mkdir(parents=True)
        expanded = {"schema": "mechanics-rules/1", "source": RULES, "rules": rules}
        for name, value in (
            ("facts-v16.json", doc),
            ("rules-evaluation.json", evaluation),
            ("rules-expanded.json", expanded),
        ):
            (output / name).write_text(
                json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
            )
        manifest = {
            "schema": "mechanics-extraction-receipt/1",
            "extractor_version": doc["extractor_version"],
            "patch_verified": False,
            "input_sha256": before,
            "implementation_sha256": IMPLEMENTATION_AT_IMPORT,
            "output_sha256": _digest_all(
                output, ("facts-v16.json", "rules-evaluation.json", "rules-expanded.json")
            ),
        }
        (output / "manifest.json").write_text(
            json.dumps(manifest, indent=1) + "\n", encoding="utf-8"
        )
        return doc, evaluation

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        print(json.dumps(run(args.output)[0]["counts"], ensure_ascii=False))

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    _ns.__dict__.update(
        evaluate_rule=evaluate_rule,
        ROOT=ROOT,
        BASE=BASE,
        VOCABULARY=VOCABULARY,
        RULES=RULES,
        REGISTRY=REGISTRY,
        ENUMS=ENUMS,
        INPUTS_FILE=INPUTS_FILE,
        RESOLUTIONS=RESOLUTIONS,
        SAMPLE=SAMPLE,
        V4=V4,
        ROUND_ONE=ROUND_ONE,
        IMPLEMENTATION=IMPLEMENTATION,
        declared_inputs=declared_inputs,
        _digest_all=_digest_all,
        IMPLEMENTATION_AT_IMPORT=IMPLEMENTATION_AT_IMPORT,
        claims=claims,
        load_json=load_json,
        run=run,
    )
    return _ns


_facts[16] = _init_facts_v16()


def _init_facts_v17():
    _ns = SimpleNamespace()
    v4script = _facts[4]
    v7script = _facts[7]
    v13script = _facts[13]
    from dota_items.data.mechanics import load_enums, load_vocabulary  # noqa: E402
    from dota_items.data.mechanics_conditions import add_conditions  # noqa: E402

    build_reviewed = _facts_history.v17.build_reviewed
    from dota_items.data.mechanics_graph_v2 import annotate_evaluation  # noqa: E402
    from dota_items.data.mechanics_interactions import evaluate_rule, load_rules  # noqa: E402
    from dota_items.data.mechanics_rules_v8 import expand_rules  # noqa: E402

    ROOT = v4script.ROOT
    BASE = f"{v4script.MECH}/extractions/v16/facts-v16.json"
    VOCABULARY = v13script.VOCABULARY
    RULES = f"{v4script.MECH}/rules-v9.json"
    REGISTRY = v13script.REGISTRY
    ENUMS = v13script.ENUMS
    INPUTS_FILE = f"{v4script.REVIEWS}/v17-inputs-001.json"
    IMPLEMENTATION = (
        *v13script.IMPLEMENTATION,
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_rules_v8.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_feedback.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_conditions.py",
        "scripts/build_mechanics_history.py",
    )

    def declared_inputs(repo=ROOT):
        heroes = sorted(
            path.relative_to(repo).as_posix()
            for path in (repo / v13script.HERO_SCRIPTS).glob("*.txt")
        )
        return (
            BASE,
            INPUTS_FILE,
            VOCABULARY,
            RULES,
            REGISTRY,
            ENUMS,
            *v13script.GAME_FILES,
            *heroes,
        )

    def _digest_all(repo, names):
        return {name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in names}

    IMPLEMENTATION_AT_IMPORT = _digest_all(ROOT, IMPLEMENTATION)

    def load_json(repo, name):
        return json.loads((repo / name).read_text(encoding="utf-8"))

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        before = _digest_all(repo, declared_inputs(repo))
        doc = build_reviewed(load_json(repo, BASE), load_json(repo, INPUTS_FILE))
        registry = load_json(repo, REGISTRY)
        enums = load_enums(load_json(repo, ENUMS), registry["heroes"])
        terms = load_vocabulary(load_json(repo, VOCABULARY), enums)
        rules = expand_rules(load_rules(load_json(repo, RULES), terms), registry["heroes"], doc)
        fields = {"ROOT_DISABLES": v7script.root_disabled_subjects(repo)}
        evaluation = annotate_evaluation(
            {
                "schema": "mechanics-rules-evaluation/1",
                "rules": [
                    {"id": rule["id"], "zh": rule["zh"], **_ns.evaluate_rule(rule, doc, fields)}
                    for rule in rules
                ],
            },
            rules,
        )
        evaluation = add_conditions(evaluation, rules, doc, registry["heroes"])
        changed = v13script._changed(before, _digest_all(repo, declared_inputs(repo)))
        changed += v13script._changed(IMPLEMENTATION_AT_IMPORT, _digest_all(repo, IMPLEMENTATION))
        if changed:
            raise ValueError(f"Inputs changed during the build: {changed}")
        output.mkdir(parents=True)
        expanded = {"schema": "mechanics-rules/1", "source": RULES, "rules": rules}
        for name, value in (
            ("facts-v17.json", doc),
            ("rules-evaluation.json", evaluation),
            ("rules-expanded.json", expanded),
        ):
            (output / name).write_text(
                json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
            )
        manifest = {
            "schema": "mechanics-extraction-receipt/1",
            "extractor_version": doc["extractor_version"],
            "patch_verified": False,
            "input_sha256": before,
            "implementation_sha256": IMPLEMENTATION_AT_IMPORT,
            "output_sha256": _digest_all(
                output, ("facts-v17.json", "rules-evaluation.json", "rules-expanded.json")
            ),
        }
        (output / "manifest.json").write_text(
            json.dumps(manifest, indent=1) + "\n", encoding="utf-8"
        )
        return doc, evaluation

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        print(json.dumps(run(args.output)[0]["counts"], ensure_ascii=False))

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    _ns.__dict__.update(
        evaluate_rule=evaluate_rule,
        ROOT=ROOT,
        BASE=BASE,
        VOCABULARY=VOCABULARY,
        RULES=RULES,
        REGISTRY=REGISTRY,
        ENUMS=ENUMS,
        INPUTS_FILE=INPUTS_FILE,
        IMPLEMENTATION=IMPLEMENTATION,
        declared_inputs=declared_inputs,
        _digest_all=_digest_all,
        IMPLEMENTATION_AT_IMPORT=IMPLEMENTATION_AT_IMPORT,
        load_json=load_json,
        run=run,
    )
    return _ns


_facts[17] = _init_facts_v17()


def _init_facts_v18():
    _ns = SimpleNamespace()
    v4script = _facts[4]
    v7script = _facts[7]
    v13script = _facts[13]
    from dota_items.data.mechanics import load_enums, load_vocabulary  # noqa: E402
    from dota_items.data.mechanics_conditions import add_conditions  # noqa: E402

    build_reviewed = _facts_history.v18.build_reviewed
    from dota_items.data.mechanics_graph_v2 import annotate_evaluation  # noqa: E402
    from dota_items.data.mechanics_interactions import evaluate_rule, load_rules  # noqa: E402
    from dota_items.data.mechanics_rules_v8 import expand_rules  # noqa: E402

    ROOT = v4script.ROOT
    BASE = f"{v4script.MECH}/extractions/v17/facts-v17.json"
    VOCABULARY = v13script.VOCABULARY
    RULES = f"{v4script.MECH}/rules-v10.json"
    REGISTRY = v13script.REGISTRY
    ENUMS = v13script.ENUMS
    INPUTS_FILE = f"{v4script.REVIEWS}/v18-inputs-001.json"
    IMPLEMENTATION = (
        *v13script.IMPLEMENTATION,
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_rules_v8.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_feedback.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_conditions.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
    )

    def declared_inputs(repo=ROOT):
        heroes = sorted(
            path.relative_to(repo).as_posix()
            for path in (repo / v13script.HERO_SCRIPTS).glob("*.txt")
        )
        return (
            BASE,
            INPUTS_FILE,
            VOCABULARY,
            RULES,
            REGISTRY,
            ENUMS,
            *v13script.GAME_FILES,
            *heroes,
        )

    def _digest_all(repo, names):
        return {name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in names}

    IMPLEMENTATION_AT_IMPORT = _digest_all(ROOT, IMPLEMENTATION)

    def load_json(repo, name):
        return json.loads((repo / name).read_text(encoding="utf-8"))

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        before = _digest_all(repo, declared_inputs(repo))
        doc = build_reviewed(load_json(repo, BASE), load_json(repo, INPUTS_FILE))
        registry = load_json(repo, REGISTRY)
        enums = load_enums(load_json(repo, ENUMS), registry["heroes"])
        terms = load_vocabulary(load_json(repo, VOCABULARY), enums)
        rules = expand_rules(load_rules(load_json(repo, RULES), terms), registry["heroes"], doc)
        fields = {"ROOT_DISABLES": v7script.root_disabled_subjects(repo)}
        evaluation = annotate_evaluation(
            {
                "schema": "mechanics-rules-evaluation/1",
                "rules": [
                    {"id": rule["id"], "zh": rule["zh"], **_ns.evaluate_rule(rule, doc, fields)}
                    for rule in rules
                ],
            },
            rules,
        )
        evaluation = add_conditions(evaluation, rules, doc, registry["heroes"])
        changed = v13script._changed(before, _digest_all(repo, declared_inputs(repo)))
        changed += v13script._changed(IMPLEMENTATION_AT_IMPORT, _digest_all(repo, IMPLEMENTATION))
        if changed:
            raise ValueError(f"Inputs changed during the build: {changed}")
        output.mkdir(parents=True)
        expanded = {"schema": "mechanics-rules/1", "source": RULES, "rules": rules}
        for name, value in (
            ("facts-v18.json", doc),
            ("rules-evaluation.json", evaluation),
            ("rules-expanded.json", expanded),
        ):
            (output / name).write_text(
                json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
            )
        manifest = {
            "schema": "mechanics-extraction-receipt/1",
            "extractor_version": doc["extractor_version"],
            "patch_verified": False,
            "input_sha256": before,
            "implementation_sha256": IMPLEMENTATION_AT_IMPORT,
            "output_sha256": _digest_all(
                output, ("facts-v18.json", "rules-evaluation.json", "rules-expanded.json")
            ),
        }
        (output / "manifest.json").write_text(
            json.dumps(manifest, indent=1) + "\n", encoding="utf-8"
        )
        return doc, evaluation

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        print(json.dumps(run(args.output)[0]["counts"], ensure_ascii=False))

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    _ns.__dict__.update(
        evaluate_rule=evaluate_rule,
        ROOT=ROOT,
        BASE=BASE,
        VOCABULARY=VOCABULARY,
        RULES=RULES,
        REGISTRY=REGISTRY,
        ENUMS=ENUMS,
        INPUTS_FILE=INPUTS_FILE,
        IMPLEMENTATION=IMPLEMENTATION,
        declared_inputs=declared_inputs,
        _digest_all=_digest_all,
        IMPLEMENTATION_AT_IMPORT=IMPLEMENTATION_AT_IMPORT,
        load_json=load_json,
        run=run,
    )
    return _ns


_facts[18] = _init_facts_v18()


def _init_facts_v19():
    _ns = SimpleNamespace()
    v4script = _facts[4]
    v7script = _facts[7]
    v13script = _facts[13]
    from dota_items.data.mechanics import load_enums, load_vocabulary  # noqa: E402
    from dota_items.data.mechanics_conditions import add_conditions  # noqa: E402
    from dota_items.data.mechanics_facts_v19 import add_not_computed, build_reviewed  # noqa: E402
    from dota_items.data.mechanics_graph_v2 import annotate_evaluation  # noqa: E402
    from dota_items.data.mechanics_interactions import evaluate_rule  # noqa: E402
    from dota_items.data.mechanics_rules_v8 import expand_rules  # noqa: E402
    from dota_items.data.mechanics_rules_v11 import load_rules_v11  # noqa: E402

    ROOT = v4script.ROOT
    BASE = f"{v4script.MECH}/extractions/v18/facts-v18.json"
    VOCABULARY = v13script.VOCABULARY
    RULES = f"{v4script.MECH}/rules-v11.json"
    REGISTRY = v13script.REGISTRY
    ENUMS = v13script.ENUMS
    INPUTS_FILE = f"{v4script.REVIEWS}/v19-inputs-001.json"
    IMPLEMENTATION = (
        *v13script.IMPLEMENTATION,
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_rules_v8.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_feedback.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_conditions.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_rules_v11.py",
        "src/dota_items/data/mechanics_facts_v19.py",
        "scripts/build_mechanics_history.py",
    )

    def declared_inputs(repo=ROOT):
        heroes = sorted(
            path.relative_to(repo).as_posix()
            for path in (repo / v13script.HERO_SCRIPTS).glob("*.txt")
        )
        return (
            BASE,
            INPUTS_FILE,
            VOCABULARY,
            RULES,
            REGISTRY,
            ENUMS,
            *v13script.GAME_FILES,
            *heroes,
        )

    def _digest_all(repo, names):
        return {name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in names}

    IMPLEMENTATION_AT_IMPORT = _digest_all(ROOT, IMPLEMENTATION)

    def load_json(repo, name):
        return json.loads((repo / name).read_text(encoding="utf-8"))

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        before = _digest_all(repo, declared_inputs(repo))
        doc = build_reviewed(load_json(repo, BASE), load_json(repo, INPUTS_FILE))
        registry = load_json(repo, REGISTRY)
        enums = load_enums(load_json(repo, ENUMS), registry["heroes"])
        terms = load_vocabulary(load_json(repo, VOCABULARY), enums)
        rules = expand_rules(load_rules_v11(load_json(repo, RULES), terms), registry["heroes"], doc)
        fields = {"ROOT_DISABLES": v7script.root_disabled_subjects(repo)}
        evaluation = annotate_evaluation(
            {
                "schema": "mechanics-rules-evaluation/1",
                "rules": [
                    {"id": rule["id"], "zh": rule["zh"], **_ns.evaluate_rule(rule, doc, fields)}
                    for rule in rules
                ],
            },
            rules,
        )
        evaluation = add_conditions(evaluation, rules, doc, registry["heroes"])
        evaluation = add_not_computed(evaluation, rules)
        changed = v13script._changed(before, _digest_all(repo, declared_inputs(repo)))
        changed += v13script._changed(IMPLEMENTATION_AT_IMPORT, _digest_all(repo, IMPLEMENTATION))
        if changed:
            raise ValueError(f"Inputs changed during the build: {changed}")
        output.mkdir(parents=True)
        expanded = {"schema": "mechanics-rules/1", "source": RULES, "rules": rules}
        for name, value in (
            ("facts-v19.json", doc),
            ("rules-evaluation.json", evaluation),
            ("rules-expanded.json", expanded),
        ):
            (output / name).write_text(
                json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
            )
        manifest = {
            "schema": "mechanics-extraction-receipt/1",
            "extractor_version": doc["extractor_version"],
            "patch_verified": False,
            "input_sha256": before,
            "implementation_sha256": IMPLEMENTATION_AT_IMPORT,
            "output_sha256": _digest_all(
                output, ("facts-v19.json", "rules-evaluation.json", "rules-expanded.json")
            ),
        }
        (output / "manifest.json").write_text(
            json.dumps(manifest, indent=1) + "\n", encoding="utf-8"
        )
        return doc, evaluation

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        print(json.dumps(run(args.output)[0]["counts"], ensure_ascii=False))

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    _ns.__dict__.update(
        evaluate_rule=evaluate_rule,
        ROOT=ROOT,
        BASE=BASE,
        VOCABULARY=VOCABULARY,
        RULES=RULES,
        REGISTRY=REGISTRY,
        ENUMS=ENUMS,
        INPUTS_FILE=INPUTS_FILE,
        IMPLEMENTATION=IMPLEMENTATION,
        declared_inputs=declared_inputs,
        _digest_all=_digest_all,
        IMPLEMENTATION_AT_IMPORT=IMPLEMENTATION_AT_IMPORT,
        load_json=load_json,
        run=run,
    )
    return _ns


_facts[19] = _init_facts_v19()


def _init_facts_v20():
    _ns = SimpleNamespace()
    v4script = _facts[4]
    v7script = _facts[7]
    v13script = _facts[13]
    from dota_items.data.mechanics import load_enums, load_vocabulary  # noqa: E402
    from dota_items.data.mechanics_conditions import add_conditions  # noqa: E402
    from dota_items.data.mechanics_facts_v19 import add_not_computed  # noqa: E402

    RULINGS = _facts_history.v20.RULINGS
    build_reviewed = _facts_history.v20.build_reviewed
    from dota_items.data.mechanics_graph_v2 import annotate_evaluation  # noqa: E402
    from dota_items.data.mechanics_interactions import evaluate_rule  # noqa: E402
    from dota_items.data.mechanics_rules_v8 import expand_rules  # noqa: E402
    from dota_items.data.mechanics_rules_v11 import load_rules_v11  # noqa: E402

    ROOT = v4script.ROOT
    BASE = f"{v4script.MECH}/extractions/v19/facts-v19.json"
    VOCABULARY = v13script.VOCABULARY
    RULES = f"{v4script.MECH}/rules-v11.json"
    REGISTRY = v13script.REGISTRY
    ENUMS = v13script.ENUMS
    INPUTS_FILE = f"{v4script.REVIEWS}/v20-inputs-001.json"
    IMPLEMENTATION = (
        *v13script.IMPLEMENTATION,
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_rules_v8.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_feedback.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_conditions.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_rules_v11.py",
        "src/dota_items/data/mechanics_facts_v19.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
    )

    def declared_inputs(repo=ROOT):
        heroes = sorted(
            path.relative_to(repo).as_posix()
            for path in (repo / v13script.HERO_SCRIPTS).glob("*.txt")
        )
        return (
            BASE,
            INPUTS_FILE,
            RULINGS,
            VOCABULARY,
            RULES,
            REGISTRY,
            ENUMS,
            *v13script.GAME_FILES,
            *heroes,
        )

    def _digest_all(repo, names):
        return {name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in names}

    IMPLEMENTATION_AT_IMPORT = _digest_all(ROOT, IMPLEMENTATION)

    def load_json(repo, name):
        return json.loads((repo / name).read_text(encoding="utf-8"))

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        before = _digest_all(repo, declared_inputs(repo))
        inputs = load_json(repo, INPUTS_FILE)
        if inputs.get("condition_exceptions"):
            raise ValueError("v20 adds no condition exceptions")
        rulings = [
            json.loads(line)
            for line in (repo / RULINGS).read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        doc = build_reviewed(load_json(repo, BASE), rulings)
        registry = load_json(repo, REGISTRY)
        enums = load_enums(load_json(repo, ENUMS), registry["heroes"])
        terms = load_vocabulary(load_json(repo, VOCABULARY), enums)
        rules = expand_rules(load_rules_v11(load_json(repo, RULES), terms), registry["heroes"], doc)
        fields = {"ROOT_DISABLES": v7script.root_disabled_subjects(repo)}
        evaluation = annotate_evaluation(
            {
                "schema": "mechanics-rules-evaluation/1",
                "rules": [
                    {"id": rule["id"], "zh": rule["zh"], **_ns.evaluate_rule(rule, doc, fields)}
                    for rule in rules
                ],
            },
            rules,
        )
        evaluation = add_conditions(evaluation, rules, doc, registry["heroes"])
        evaluation = add_not_computed(evaluation, rules)
        changed = v13script._changed(before, _digest_all(repo, declared_inputs(repo)))
        changed += v13script._changed(IMPLEMENTATION_AT_IMPORT, _digest_all(repo, IMPLEMENTATION))
        if changed:
            raise ValueError(f"Inputs changed during the build: {changed}")
        output.mkdir(parents=True)
        expanded = {"schema": "mechanics-rules/1", "source": RULES, "rules": rules}
        for name, value in (
            ("facts-v20.json", doc),
            ("rules-evaluation.json", evaluation),
            ("rules-expanded.json", expanded),
        ):
            (output / name).write_text(
                json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
            )
        manifest = {
            "schema": "mechanics-extraction-receipt/1",
            "extractor_version": doc["extractor_version"],
            "patch_verified": False,
            "input_sha256": before,
            "implementation_sha256": IMPLEMENTATION_AT_IMPORT,
            "output_sha256": _digest_all(
                output, ("facts-v20.json", "rules-evaluation.json", "rules-expanded.json")
            ),
        }
        (output / "manifest.json").write_text(
            json.dumps(manifest, indent=1) + "\n", encoding="utf-8"
        )
        return doc, evaluation

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        print(json.dumps(run(args.output)[0]["counts"], ensure_ascii=False))

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    _ns.__dict__.update(
        evaluate_rule=evaluate_rule,
        ROOT=ROOT,
        BASE=BASE,
        VOCABULARY=VOCABULARY,
        RULES=RULES,
        REGISTRY=REGISTRY,
        ENUMS=ENUMS,
        INPUTS_FILE=INPUTS_FILE,
        IMPLEMENTATION=IMPLEMENTATION,
        declared_inputs=declared_inputs,
        _digest_all=_digest_all,
        IMPLEMENTATION_AT_IMPORT=IMPLEMENTATION_AT_IMPORT,
        load_json=load_json,
        run=run,
    )
    return _ns


_facts[20] = _init_facts_v20()


def _init_facts_v21():
    _ns = SimpleNamespace()
    v4script = _facts[4]
    v7script = _facts[7]
    v13script = _facts[13]
    from dota_items.data.mechanics import load_enums, load_vocabulary  # noqa: E402
    from dota_items.data.mechanics_conditions import add_conditions  # noqa: E402
    from dota_items.data.mechanics_facts_v19 import add_not_computed  # noqa: E402

    build_reviewed = _facts_history.v21.build_reviewed
    from dota_items.data.mechanics_graph_v2 import annotate_evaluation  # noqa: E402
    from dota_items.data.mechanics_interactions import evaluate_rule  # noqa: E402
    from dota_items.data.mechanics_rules_v8 import expand_rules  # noqa: E402
    from dota_items.data.mechanics_rules_v11 import load_rules_v11  # noqa: E402

    ROOT = v4script.ROOT
    BASE = f"{v4script.MECH}/extractions/v20/facts-v20.json"
    VOCABULARY = v13script.VOCABULARY
    RULES = f"{v4script.MECH}/rules-v11.json"
    REGISTRY = v13script.REGISTRY
    ENUMS = v13script.ENUMS
    INPUTS_FILE = f"{v4script.REVIEWS}/v21-inputs-001.json"
    IMPLEMENTATION = (
        *v13script.IMPLEMENTATION,
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_rules_v8.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_feedback.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_conditions.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_rules_v11.py",
        "src/dota_items/data/mechanics_facts_v19.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
    )

    def declared_inputs(repo=ROOT):
        heroes = sorted(
            path.relative_to(repo).as_posix()
            for path in (repo / v13script.HERO_SCRIPTS).glob("*.txt")
        )
        return (
            BASE,
            INPUTS_FILE,
            VOCABULARY,
            RULES,
            REGISTRY,
            ENUMS,
            *v13script.GAME_FILES,
            *heroes,
        )

    def _digest_all(repo, names):
        return {name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in names}

    IMPLEMENTATION_AT_IMPORT = _digest_all(ROOT, IMPLEMENTATION)

    def load_json(repo, name):
        return json.loads((repo / name).read_text(encoding="utf-8"))

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        before = _digest_all(repo, declared_inputs(repo))
        doc = build_reviewed(load_json(repo, BASE), load_json(repo, INPUTS_FILE))
        registry = load_json(repo, REGISTRY)
        enums = load_enums(load_json(repo, ENUMS), registry["heroes"])
        terms = load_vocabulary(load_json(repo, VOCABULARY), enums)
        rules = expand_rules(load_rules_v11(load_json(repo, RULES), terms), registry["heroes"], doc)
        fields = {"ROOT_DISABLES": v7script.root_disabled_subjects(repo)}
        evaluation = annotate_evaluation(
            {
                "schema": "mechanics-rules-evaluation/1",
                "rules": [
                    {"id": rule["id"], "zh": rule["zh"], **_ns.evaluate_rule(rule, doc, fields)}
                    for rule in rules
                ],
            },
            rules,
        )
        evaluation = add_conditions(evaluation, rules, doc, registry["heroes"])
        evaluation = add_not_computed(evaluation, rules)
        changed = v13script._changed(before, _digest_all(repo, declared_inputs(repo)))
        changed += v13script._changed(IMPLEMENTATION_AT_IMPORT, _digest_all(repo, IMPLEMENTATION))
        if changed:
            raise ValueError(f"Inputs changed during the build: {changed}")
        output.mkdir(parents=True)
        expanded = {"schema": "mechanics-rules/1", "source": RULES, "rules": rules}
        for name, value in (
            ("facts-v21.json", doc),
            ("rules-evaluation.json", evaluation),
            ("rules-expanded.json", expanded),
        ):
            (output / name).write_text(
                json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
            )
        manifest = {
            "schema": "mechanics-extraction-receipt/1",
            "extractor_version": doc["extractor_version"],
            "patch_verified": False,
            "input_sha256": before,
            "implementation_sha256": IMPLEMENTATION_AT_IMPORT,
            "output_sha256": _digest_all(
                output, ("facts-v21.json", "rules-evaluation.json", "rules-expanded.json")
            ),
        }
        (output / "manifest.json").write_text(
            json.dumps(manifest, indent=1) + "\n", encoding="utf-8"
        )
        return doc, evaluation

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        print(json.dumps(run(args.output)[0]["counts"], ensure_ascii=False))

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    _ns.__dict__.update(
        evaluate_rule=evaluate_rule,
        ROOT=ROOT,
        BASE=BASE,
        VOCABULARY=VOCABULARY,
        RULES=RULES,
        REGISTRY=REGISTRY,
        ENUMS=ENUMS,
        INPUTS_FILE=INPUTS_FILE,
        IMPLEMENTATION=IMPLEMENTATION,
        declared_inputs=declared_inputs,
        _digest_all=_digest_all,
        IMPLEMENTATION_AT_IMPORT=IMPLEMENTATION_AT_IMPORT,
        load_json=load_json,
        run=run,
    )
    return _ns


_facts[21] = _init_facts_v21()


def _init_facts_v22():
    _ns = SimpleNamespace()
    v4script = _facts[4]
    v7script = _facts[7]
    v13script = _facts[13]
    from dota_items.data.mechanics import load_enums, load_vocabulary  # noqa: E402
    from dota_items.data.mechanics_conditions import add_conditions  # noqa: E402
    from dota_items.data.mechanics_facts_v19 import add_not_computed  # noqa: E402

    build_reviewed = _facts_history.v22.build_reviewed
    from dota_items.data.mechanics_graph_v2 import annotate_evaluation  # noqa: E402
    from dota_items.data.mechanics_interactions import evaluate_rule  # noqa: E402
    from dota_items.data.mechanics_rules_v8 import expand_rules  # noqa: E402
    from dota_items.data.mechanics_rules_v11 import load_rules_v11  # noqa: E402

    ROOT = v4script.ROOT
    BASE = f"{v4script.MECH}/extractions/v21/facts-v21.json"
    VOCABULARY = v13script.VOCABULARY
    RULES = f"{v4script.MECH}/rules-v12.json"
    REGISTRY = v13script.REGISTRY
    ENUMS = v13script.ENUMS
    INPUTS_FILE = f"{v4script.REVIEWS}/v22-inputs-001.json"
    IMPLEMENTATION = (
        *v13script.IMPLEMENTATION,
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_rules_v8.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_feedback.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_conditions.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_rules_v11.py",
        "src/dota_items/data/mechanics_facts_v19.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
    )

    def declared_inputs(repo=ROOT):
        heroes = sorted(
            path.relative_to(repo).as_posix()
            for path in (repo / v13script.HERO_SCRIPTS).glob("*.txt")
        )
        return (
            BASE,
            INPUTS_FILE,
            VOCABULARY,
            RULES,
            REGISTRY,
            ENUMS,
            *v13script.GAME_FILES,
            *heroes,
        )

    def _digest_all(repo, names):
        return {name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in names}

    IMPLEMENTATION_AT_IMPORT = _digest_all(ROOT, IMPLEMENTATION)

    def load_json(repo, name):
        return json.loads((repo / name).read_text(encoding="utf-8"))

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        before = _digest_all(repo, declared_inputs(repo))
        registry = load_json(repo, REGISTRY)
        enums = load_enums(load_json(repo, ENUMS), registry["heroes"])
        terms = load_vocabulary(load_json(repo, VOCABULARY), enums)
        doc = build_reviewed(load_json(repo, BASE), load_json(repo, INPUTS_FILE), terms)
        rules = expand_rules(load_rules_v11(load_json(repo, RULES), terms), registry["heroes"], doc)
        fields = {"ROOT_DISABLES": v7script.root_disabled_subjects(repo)}
        evaluation = annotate_evaluation(
            {
                "schema": "mechanics-rules-evaluation/1",
                "rules": [
                    {"id": rule["id"], "zh": rule["zh"], **_ns.evaluate_rule(rule, doc, fields)}
                    for rule in rules
                ],
            },
            rules,
        )
        evaluation = add_conditions(evaluation, rules, doc, registry["heroes"])
        evaluation = add_not_computed(evaluation, rules)
        changed = v13script._changed(before, _digest_all(repo, declared_inputs(repo)))
        changed += v13script._changed(IMPLEMENTATION_AT_IMPORT, _digest_all(repo, IMPLEMENTATION))
        if changed:
            raise ValueError(f"Inputs changed during the build: {changed}")
        output.mkdir(parents=True)
        expanded = {"schema": "mechanics-rules/1", "source": RULES, "rules": rules}
        for name, value in (
            ("facts-v22.json", doc),
            ("rules-evaluation.json", evaluation),
            ("rules-expanded.json", expanded),
        ):
            (output / name).write_text(
                json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
            )
        manifest = {
            "schema": "mechanics-extraction-receipt/1",
            "extractor_version": doc["extractor_version"],
            "patch_verified": False,
            "input_sha256": before,
            "implementation_sha256": IMPLEMENTATION_AT_IMPORT,
            "output_sha256": _digest_all(
                output, ("facts-v22.json", "rules-evaluation.json", "rules-expanded.json")
            ),
        }
        (output / "manifest.json").write_text(
            json.dumps(manifest, indent=1) + "\n", encoding="utf-8"
        )
        return doc, evaluation

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        print(json.dumps(run(args.output)[0]["counts"], ensure_ascii=False))

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    _ns.__dict__.update(
        evaluate_rule=evaluate_rule,
        ROOT=ROOT,
        BASE=BASE,
        VOCABULARY=VOCABULARY,
        RULES=RULES,
        REGISTRY=REGISTRY,
        ENUMS=ENUMS,
        INPUTS_FILE=INPUTS_FILE,
        IMPLEMENTATION=IMPLEMENTATION,
        declared_inputs=declared_inputs,
        _digest_all=_digest_all,
        IMPLEMENTATION_AT_IMPORT=IMPLEMENTATION_AT_IMPORT,
        load_json=load_json,
        run=run,
    )
    return _ns


_facts[22] = _init_facts_v22()


def _init_facts_v23():
    _ns = SimpleNamespace()
    v4script = _facts[4]
    v7script = _facts[7]
    v13script = _facts[13]
    from dota_items.data.mechanics import load_enums, load_vocabulary  # noqa: E402
    from dota_items.data.mechanics_conditions import add_conditions  # noqa: E402
    from dota_items.data.mechanics_facts_v19 import add_not_computed  # noqa: E402

    build_reviewed = _facts_history.v23.build_reviewed
    from dota_items.data.mechanics_graph_v2 import annotate_evaluation  # noqa: E402
    from dota_items.data.mechanics_interactions import evaluate_rule  # noqa: E402
    from dota_items.data.mechanics_rules_v8 import expand_rules  # noqa: E402
    from dota_items.data.mechanics_rules_v11 import load_rules_v11  # noqa: E402

    ROOT = v4script.ROOT
    BASE = f"{v4script.MECH}/extractions/v22/facts-v22.json"
    VOCABULARY = v13script.VOCABULARY
    RULES = f"{v4script.MECH}/rules-v12.json"
    REGISTRY = v13script.REGISTRY
    ENUMS = v13script.ENUMS
    INPUTS_FILE = f"{v4script.REVIEWS}/v23-inputs-001.json"
    IMPLEMENTATION = (
        *v13script.IMPLEMENTATION,
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_rules_v8.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_feedback.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_conditions.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_rules_v11.py",
        "src/dota_items/data/mechanics_facts_v19.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
    )

    def declared_inputs(repo=ROOT):
        heroes = sorted(
            path.relative_to(repo).as_posix()
            for path in (repo / v13script.HERO_SCRIPTS).glob("*.txt")
        )
        return (
            BASE,
            INPUTS_FILE,
            VOCABULARY,
            RULES,
            REGISTRY,
            ENUMS,
            *v13script.GAME_FILES,
            *heroes,
        )

    def _digest_all(repo, names):
        return {name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in names}

    IMPLEMENTATION_AT_IMPORT = _digest_all(ROOT, IMPLEMENTATION)

    def load_json(repo, name):
        return json.loads((repo / name).read_text(encoding="utf-8"))

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        before = _digest_all(repo, declared_inputs(repo))
        registry = load_json(repo, REGISTRY)
        enums = load_enums(load_json(repo, ENUMS), registry["heroes"])
        terms = load_vocabulary(load_json(repo, VOCABULARY), enums)
        doc = build_reviewed(load_json(repo, BASE), load_json(repo, INPUTS_FILE))
        rules = expand_rules(load_rules_v11(load_json(repo, RULES), terms), registry["heroes"], doc)
        fields = {"ROOT_DISABLES": v7script.root_disabled_subjects(repo)}
        evaluation = annotate_evaluation(
            {
                "schema": "mechanics-rules-evaluation/1",
                "rules": [
                    {"id": rule["id"], "zh": rule["zh"], **_ns.evaluate_rule(rule, doc, fields)}
                    for rule in rules
                ],
            },
            rules,
        )
        evaluation = add_conditions(evaluation, rules, doc, registry["heroes"])
        evaluation = add_not_computed(evaluation, rules)
        changed = v13script._changed(before, _digest_all(repo, declared_inputs(repo)))
        changed += v13script._changed(IMPLEMENTATION_AT_IMPORT, _digest_all(repo, IMPLEMENTATION))
        if changed:
            raise ValueError(f"Inputs changed during the build: {changed}")
        output.mkdir(parents=True)
        expanded = {"schema": "mechanics-rules/1", "source": RULES, "rules": rules}
        for name, value in (
            ("facts-v23.json", doc),
            ("rules-evaluation.json", evaluation),
            ("rules-expanded.json", expanded),
        ):
            (output / name).write_text(
                json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
            )
        manifest = {
            "schema": "mechanics-extraction-receipt/1",
            "extractor_version": doc["extractor_version"],
            "patch_verified": False,
            "input_sha256": before,
            "implementation_sha256": IMPLEMENTATION_AT_IMPORT,
            "output_sha256": _digest_all(
                output, ("facts-v23.json", "rules-evaluation.json", "rules-expanded.json")
            ),
        }
        (output / "manifest.json").write_text(
            json.dumps(manifest, indent=1) + "\n", encoding="utf-8"
        )
        return doc, evaluation

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        print(json.dumps(run(args.output)[0]["counts"], ensure_ascii=False))

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    _ns.__dict__.update(
        evaluate_rule=evaluate_rule,
        ROOT=ROOT,
        BASE=BASE,
        VOCABULARY=VOCABULARY,
        RULES=RULES,
        REGISTRY=REGISTRY,
        ENUMS=ENUMS,
        INPUTS_FILE=INPUTS_FILE,
        IMPLEMENTATION=IMPLEMENTATION,
        declared_inputs=declared_inputs,
        _digest_all=_digest_all,
        IMPLEMENTATION_AT_IMPORT=IMPLEMENTATION_AT_IMPORT,
        load_json=load_json,
        run=run,
    )
    return _ns


_facts[23] = _init_facts_v23()


def _init_facts_v24():
    _ns = SimpleNamespace()
    v4script = _facts[4]
    v7script = _facts[7]
    v13script = _facts[13]
    from dota_items.data.mechanics import load_enums, load_vocabulary  # noqa: E402
    from dota_items.data.mechanics_conditions import add_conditions  # noqa: E402
    from dota_items.data.mechanics_facts_v19 import add_not_computed  # noqa: E402

    build_reviewed = _facts_history.v24.build_reviewed
    from dota_items.data.mechanics_graph_v2 import annotate_evaluation  # noqa: E402
    from dota_items.data.mechanics_interactions import evaluate_rule  # noqa: E402
    from dota_items.data.mechanics_rules_v8 import expand_rules  # noqa: E402
    from dota_items.data.mechanics_rules_v11 import load_rules_v11  # noqa: E402

    ROOT = v4script.ROOT
    BASE = f"{v4script.MECH}/extractions/v23/facts-v23.json"
    VOCABULARY = v13script.VOCABULARY
    RULES = f"{v4script.MECH}/rules-v12.json"
    REGISTRY = v13script.REGISTRY
    ENUMS = v13script.ENUMS
    INPUTS_FILE = f"{v4script.REVIEWS}/v24-inputs-001.json"
    IMPLEMENTATION = (
        *v13script.IMPLEMENTATION,
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_rules_v8.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_feedback.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_conditions.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_rules_v11.py",
        "src/dota_items/data/mechanics_facts_v19.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
    )

    def declared_inputs(repo=ROOT):
        heroes = sorted(
            path.relative_to(repo).as_posix()
            for path in (repo / v13script.HERO_SCRIPTS).glob("*.txt")
        )
        return (
            BASE,
            INPUTS_FILE,
            VOCABULARY,
            RULES,
            REGISTRY,
            ENUMS,
            *v13script.GAME_FILES,
            *heroes,
        )

    def _digest_all(repo, names):
        return {name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in names}

    IMPLEMENTATION_AT_IMPORT = _digest_all(ROOT, IMPLEMENTATION)

    def load_json(repo, name):
        return json.loads((repo / name).read_text(encoding="utf-8"))

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        before = _digest_all(repo, declared_inputs(repo))
        registry = load_json(repo, REGISTRY)
        enums = load_enums(load_json(repo, ENUMS), registry["heroes"])
        terms = load_vocabulary(load_json(repo, VOCABULARY), enums)
        doc = build_reviewed(load_json(repo, BASE), load_json(repo, INPUTS_FILE), terms)
        rules = expand_rules(load_rules_v11(load_json(repo, RULES), terms), registry["heroes"], doc)
        fields = {"ROOT_DISABLES": v7script.root_disabled_subjects(repo)}
        evaluation = annotate_evaluation(
            {
                "schema": "mechanics-rules-evaluation/1",
                "rules": [
                    {"id": rule["id"], "zh": rule["zh"], **_ns.evaluate_rule(rule, doc, fields)}
                    for rule in rules
                ],
            },
            rules,
        )
        evaluation = add_conditions(evaluation, rules, doc, registry["heroes"])
        evaluation = add_not_computed(evaluation, rules)
        changed = v13script._changed(before, _digest_all(repo, declared_inputs(repo)))
        changed += v13script._changed(IMPLEMENTATION_AT_IMPORT, _digest_all(repo, IMPLEMENTATION))
        if changed:
            raise ValueError(f"Inputs changed during the build: {changed}")
        output.mkdir(parents=True)
        expanded = {"schema": "mechanics-rules/1", "source": RULES, "rules": rules}
        for name, value in (
            ("facts-v24.json", doc),
            ("rules-evaluation.json", evaluation),
            ("rules-expanded.json", expanded),
        ):
            (output / name).write_text(
                json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
            )
        manifest = {
            "schema": "mechanics-extraction-receipt/1",
            "extractor_version": doc["extractor_version"],
            "patch_verified": False,
            "input_sha256": before,
            "implementation_sha256": IMPLEMENTATION_AT_IMPORT,
            "output_sha256": _digest_all(
                output, ("facts-v24.json", "rules-evaluation.json", "rules-expanded.json")
            ),
        }
        (output / "manifest.json").write_text(
            json.dumps(manifest, indent=1) + "\n", encoding="utf-8"
        )
        return doc, evaluation

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        print(json.dumps(run(args.output)[0]["counts"], ensure_ascii=False))

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    _ns.__dict__.update(
        evaluate_rule=evaluate_rule,
        ROOT=ROOT,
        BASE=BASE,
        VOCABULARY=VOCABULARY,
        RULES=RULES,
        REGISTRY=REGISTRY,
        ENUMS=ENUMS,
        INPUTS_FILE=INPUTS_FILE,
        IMPLEMENTATION=IMPLEMENTATION,
        declared_inputs=declared_inputs,
        _digest_all=_digest_all,
        IMPLEMENTATION_AT_IMPORT=IMPLEMENTATION_AT_IMPORT,
        load_json=load_json,
        run=run,
    )
    return _ns


_facts[24] = _init_facts_v24()


def _init_facts_v25():
    _ns = SimpleNamespace()
    v4script = _facts[4]
    v7script = _facts[7]
    v13script = _facts[13]
    from dota_items.data.mechanics import load_enums, load_vocabulary  # noqa: E402
    from dota_items.data.mechanics_conditions import add_conditions  # noqa: E402
    from dota_items.data.mechanics_facts_v19 import add_not_computed  # noqa: E402

    build_reviewed = _facts_history.v25.build_reviewed
    from dota_items.data.mechanics_graph_v2 import annotate_evaluation  # noqa: E402
    from dota_items.data.mechanics_interactions import evaluate_rule  # noqa: E402
    from dota_items.data.mechanics_rules_v8 import expand_rules  # noqa: E402
    from dota_items.data.mechanics_rules_v11 import load_rules_v11  # noqa: E402

    ROOT = v4script.ROOT
    BASE = f"{v4script.MECH}/extractions/v24/facts-v24.json"
    VOCABULARY = f"{v4script.MECH}/vocabulary-v14.json"
    ITEM_REGISTRY = "knowledge/items/item-registry.json"
    EXTRA_ABILITIES = f"{v4script.MECH}/extra-abilities-v1.json"
    RULES = f"{v4script.MECH}/rules-v12.json"
    REGISTRY = v13script.REGISTRY
    ENUMS = v13script.ENUMS
    INPUTS_FILE = f"{v4script.REVIEWS}/v25-inputs-001.json"
    IMPLEMENTATION = (
        *v13script.IMPLEMENTATION,
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_rules_v8.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_feedback.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_conditions.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_rules_v11.py",
        "src/dota_items/data/mechanics_facts_v19.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
    )

    def declared_inputs(repo=ROOT):
        heroes = sorted(
            path.relative_to(repo).as_posix()
            for path in (repo / v13script.HERO_SCRIPTS).glob("*.txt")
        )
        return (
            BASE,
            INPUTS_FILE,
            VOCABULARY,
            RULES,
            REGISTRY,
            ITEM_REGISTRY,
            EXTRA_ABILITIES,
            ENUMS,
            *v13script.GAME_FILES,
            *heroes,
        )

    def _digest_all(repo, names):
        return {name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in names}

    IMPLEMENTATION_AT_IMPORT = _digest_all(ROOT, IMPLEMENTATION)

    def load_json(repo, name):
        return json.loads((repo / name).read_text(encoding="utf-8"))

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        before = _digest_all(repo, declared_inputs(repo))
        registry = load_json(repo, REGISTRY)
        enums = load_enums(load_json(repo, ENUMS), registry["heroes"])
        terms = load_vocabulary(load_json(repo, VOCABULARY), enums)
        known = {a["name"] for h in registry["heroes"] for a in h["abilities"]}
        known |= set(load_json(repo, ITEM_REGISTRY)["items"])
        known |= {
            a["name"] for h in load_json(repo, EXTRA_ABILITIES)["heroes"] for a in h["abilities"]
        }
        doc = build_reviewed(load_json(repo, BASE), load_json(repo, INPUTS_FILE), terms, known)
        rules = expand_rules(load_rules_v11(load_json(repo, RULES), terms), registry["heroes"], doc)
        fields = {"ROOT_DISABLES": v7script.root_disabled_subjects(repo)}
        evaluation = annotate_evaluation(
            {
                "schema": "mechanics-rules-evaluation/1",
                "rules": [
                    {"id": rule["id"], "zh": rule["zh"], **_ns.evaluate_rule(rule, doc, fields)}
                    for rule in rules
                ],
            },
            rules,
        )
        evaluation = add_conditions(evaluation, rules, doc, registry["heroes"])
        evaluation = add_not_computed(evaluation, rules)
        changed = v13script._changed(before, _digest_all(repo, declared_inputs(repo)))
        changed += v13script._changed(IMPLEMENTATION_AT_IMPORT, _digest_all(repo, IMPLEMENTATION))
        if changed:
            raise ValueError(f"Inputs changed during the build: {changed}")
        output.mkdir(parents=True)
        expanded = {"schema": "mechanics-rules/1", "source": RULES, "rules": rules}
        for name, value in (
            ("facts-v25.json", doc),
            ("rules-evaluation.json", evaluation),
            ("rules-expanded.json", expanded),
        ):
            (output / name).write_text(
                json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
            )
        manifest = {
            "schema": "mechanics-extraction-receipt/1",
            "extractor_version": doc["extractor_version"],
            "patch_verified": False,
            "input_sha256": before,
            "implementation_sha256": IMPLEMENTATION_AT_IMPORT,
            "output_sha256": _digest_all(
                output, ("facts-v25.json", "rules-evaluation.json", "rules-expanded.json")
            ),
        }
        (output / "manifest.json").write_text(
            json.dumps(manifest, indent=1) + "\n", encoding="utf-8"
        )
        return doc, evaluation

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        print(json.dumps(run(args.output)[0]["counts"], ensure_ascii=False))

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    _ns.__dict__.update(
        evaluate_rule=evaluate_rule,
        ROOT=ROOT,
        BASE=BASE,
        VOCABULARY=VOCABULARY,
        ITEM_REGISTRY=ITEM_REGISTRY,
        EXTRA_ABILITIES=EXTRA_ABILITIES,
        RULES=RULES,
        REGISTRY=REGISTRY,
        ENUMS=ENUMS,
        INPUTS_FILE=INPUTS_FILE,
        IMPLEMENTATION=IMPLEMENTATION,
        declared_inputs=declared_inputs,
        _digest_all=_digest_all,
        IMPLEMENTATION_AT_IMPORT=IMPLEMENTATION_AT_IMPORT,
        load_json=load_json,
        run=run,
    )
    return _ns


_facts[25] = _init_facts_v25()


def _init_facts_v26():
    _ns = SimpleNamespace()
    v4script = _facts[4]
    v7script = _facts[7]
    v13script = _facts[13]
    from dota_items.data.mechanics import load_enums, load_vocabulary  # noqa: E402
    from dota_items.data.mechanics_conditions import add_conditions  # noqa: E402
    from dota_items.data.mechanics_facts_v19 import add_not_computed  # noqa: E402

    build_reviewed = _facts_history.v26.build_reviewed
    from dota_items.data.mechanics_graph_v2 import annotate_evaluation  # noqa: E402
    from dota_items.data.mechanics_interactions import evaluate_rule  # noqa: E402
    from dota_items.data.mechanics_rules_v8 import expand_rules  # noqa: E402
    from dota_items.data.mechanics_rules_v11 import load_rules_v11  # noqa: E402

    ROOT = v4script.ROOT
    BASE = f"{v4script.MECH}/extractions/v25/facts-v25.json"
    VOCABULARY = f"{v4script.MECH}/vocabulary-v15.json"
    RULES = f"{v4script.MECH}/rules-v13.json"
    REGISTRY = v13script.REGISTRY
    ENUMS = f"{v4script.MECH}/enums-v2.json"
    INPUTS_FILE = f"{v4script.REVIEWS}/v26-inputs-001.json"
    IMPLEMENTATION = (
        *v13script.IMPLEMENTATION,
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_rules_v8.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_feedback.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_conditions.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_rules_v11.py",
        "src/dota_items/data/mechanics_facts_v19.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "src/dota_items/data/mechanics_facts_history.py",
        "scripts/build_mechanics_history.py",
    )

    def declared_inputs(repo=ROOT):
        heroes = sorted(
            path.relative_to(repo).as_posix()
            for path in (repo / v13script.HERO_SCRIPTS).glob("*.txt")
        )
        return (
            BASE,
            INPUTS_FILE,
            VOCABULARY,
            RULES,
            REGISTRY,
            ENUMS,
            *v13script.GAME_FILES,
            *heroes,
        )

    def _digest_all(repo, names):
        return {name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in names}

    IMPLEMENTATION_AT_IMPORT = _digest_all(ROOT, IMPLEMENTATION)

    def load_json(repo, name):
        return json.loads((repo / name).read_text(encoding="utf-8"))

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        before = _digest_all(repo, declared_inputs(repo))
        registry = load_json(repo, REGISTRY)
        enums = load_enums(load_json(repo, ENUMS), registry["heroes"])
        terms = load_vocabulary(load_json(repo, VOCABULARY), enums)
        doc = build_reviewed(load_json(repo, BASE), load_json(repo, INPUTS_FILE))
        rules = expand_rules(load_rules_v11(load_json(repo, RULES), terms), registry["heroes"], doc)
        fields = {"ROOT_DISABLES": v7script.root_disabled_subjects(repo)}
        evaluation = annotate_evaluation(
            {
                "schema": "mechanics-rules-evaluation/1",
                "rules": [
                    {"id": rule["id"], "zh": rule["zh"], **_ns.evaluate_rule(rule, doc, fields)}
                    for rule in rules
                ],
            },
            rules,
        )
        evaluation = add_conditions(evaluation, rules, doc, registry["heroes"])
        evaluation = add_not_computed(evaluation, rules)
        changed = v13script._changed(before, _digest_all(repo, declared_inputs(repo)))
        changed += v13script._changed(IMPLEMENTATION_AT_IMPORT, _digest_all(repo, IMPLEMENTATION))
        if changed:
            raise ValueError(f"Inputs changed during the build: {changed}")
        output.mkdir(parents=True)
        expanded = {"schema": "mechanics-rules/1", "source": RULES, "rules": rules}
        for name, value in (
            ("facts-v26.json", doc),
            ("rules-evaluation.json", evaluation),
            ("rules-expanded.json", expanded),
        ):
            (output / name).write_text(
                json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
            )
        manifest = {
            "schema": "mechanics-extraction-receipt/1",
            "extractor_version": doc["extractor_version"],
            "patch_verified": False,
            "input_sha256": before,
            "implementation_sha256": IMPLEMENTATION_AT_IMPORT,
            "output_sha256": _digest_all(
                output, ("facts-v26.json", "rules-evaluation.json", "rules-expanded.json")
            ),
        }
        (output / "manifest.json").write_text(
            json.dumps(manifest, indent=1) + "\n", encoding="utf-8"
        )
        return doc, evaluation

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        print(json.dumps(run(args.output)[0]["counts"], ensure_ascii=False))

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    _ns.__dict__.update(
        evaluate_rule=evaluate_rule,
        ROOT=ROOT,
        BASE=BASE,
        VOCABULARY=VOCABULARY,
        RULES=RULES,
        REGISTRY=REGISTRY,
        ENUMS=ENUMS,
        INPUTS_FILE=INPUTS_FILE,
        IMPLEMENTATION=IMPLEMENTATION,
        declared_inputs=declared_inputs,
        _digest_all=_digest_all,
        IMPLEMENTATION_AT_IMPORT=IMPLEMENTATION_AT_IMPORT,
        load_json=load_json,
        run=run,
    )
    return _ns


_facts[26] = _init_facts_v26()


def _init_derived_v2():
    import importlib.util

    ROOT = Path(__file__).resolve().parents[1]
    FACTS = "knowledge/mechanics/extractions/v12/facts-v12.json"
    EVALUATION = "knowledge/mechanics/extractions/v12/rules-evaluation.json"
    VOCABULARY = "knowledge/mechanics/vocabulary-v11.json"
    RULES = "knowledge/mechanics/rules-v5.json"
    MAPPING = "knowledge/hero-traits/trait-mapping-v3.json"

    def _base():
        path = ROOT / "scripts/build_mechanics_derived.py"
        spec = importlib.util.spec_from_file_location("_derived_v2_base", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.FACTS, module.EVALUATION, module.VOCABULARY = FACTS, EVALUATION, VOCABULARY
        module.RULES, module.MAPPING = RULES, MAPPING
        module.INPUTS = (
            FACTS,
            EVALUATION,
            module.RULES,
            VOCABULARY,
            module.REGISTRY,
            module.STATUS,
            module.ITEM_NAMES,
            module.TRAITS_V1,
            module.MAPPING,
        )
        module.IMPLEMENTATION = (*module.IMPLEMENTATION, "scripts/build_mechanics_history.py")
        return module

    def run(output, repo=ROOT):
        return _base().run(output, repo)

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        result = run(args.output)
        print(len(result["heroes"]), "heroes", len(result["items"]), "items")

    return SimpleNamespace(
        ROOT=ROOT,
        FACTS=FACTS,
        EVALUATION=EVALUATION,
        VOCABULARY=VOCABULARY,
        RULES=RULES,
        MAPPING=MAPPING,
        _base=_base,
        run=run,
    )


_derived[2] = _init_derived_v2()


def _init_derived_v3(
    facts="knowledge/mechanics/extractions/v13/facts-v13.json",
    evaluation="knowledge/mechanics/extractions/v13/rules-evaluation.json",
    rules_path="knowledge/mechanics/rules-v7.json",
    status_path="knowledge/mechanics/retired-items-v1.json",
    extra_impl=(),
    conditional_edges=False,
):
    from dota_items.data.mechanics_graph import (
        build_graph,
        build_item_profile,
        build_traits,
        compare_with_v1,
        node_index,
        render_item_markdown,
    )
    from dota_items.data.mechanics_graph_v2 import annotate_graph as _annotate_graph
    from dota_items.data.mechanics_graph_v2 import display_doc, display_evaluation
    from dota_items.data.mechanics_profiles import build_hero_profile, render_markdown

    ROOT = Path(__file__).resolve().parents[1]
    FACTS = facts
    EVALUATION = evaluation
    RULES = rules_path
    VOCABULARY = "knowledge/mechanics/vocabulary-v13.json"
    REGISTRY = "knowledge/hero-capabilities/hero-registry.json"
    EXTRA_ABILITIES = "knowledge/mechanics/extra-abilities-v1.json"
    STATUS = status_path
    ITEM_NAMES = "knowledge/items/sources/itemlist-schinese.json"
    TRAITS_V1 = "knowledge/hero-traits/hero-traits-v1.json"
    MAPPING = "knowledge/hero-traits/trait-mapping-v3.json"
    if conditional_edges:
        from dota_items.data.mechanics_rules_v8 import mark_conditional_edges

        _expanded_rules = json.loads((ROOT / RULES).read_text(encoding="utf-8"))["rules"]

        def annotate_graph(graph, r, doc):
            return mark_conditional_edges(_annotate_graph(graph, r, doc), _expanded_rules)
    else:
        annotate_graph = _annotate_graph
    INPUTS = (
        FACTS,
        EVALUATION,
        RULES,
        VOCABULARY,
        REGISTRY,
        EXTRA_ABILITIES,
        STATUS,
        ITEM_NAMES,
        TRAITS_V1,
        MAPPING,
    )
    IMPLEMENTATION = (
        "src/dota_items/data/mechanics_graph.py",
        "src/dota_items/data/mechanics_graph_v2.py",
        "src/dota_items/data/mechanics_profiles.py",
        *extra_impl,
        "scripts/build_mechanics_history.py",
    )

    def _digest_all(repo, names):
        return {name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in names}

    IMPLEMENTATION_AT_IMPORT = _digest_all(ROOT, IMPLEMENTATION)

    def _dump(path, value):
        path.write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    def _digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def with_extra_abilities(heroes, extra):
        """Registry heroes plus abilities listed under them, without changing the registry."""
        added = {entry["hero_id"]: entry["abilities"] for entry in extra["heroes"]}
        return [
            {**hero, "abilities": [*hero["abilities"], *added.get(hero["hero_id"], [])]}
            for hero in heroes
        ]

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        before = {name: _digest(repo / name) for name in INPUTS}
        load = lambda name: json.loads((repo / name).read_text(encoding="utf-8"))  # noqa: E731
        doc, evaluation = load(FACTS), load(EVALUATION)
        rules = load(RULES)["rules"]
        terms = {term["id"]: term for term in load(VOCABULARY)["mechanisms"]}
        heroes = with_extra_abilities(load(REGISTRY)["heroes"], load(EXTRA_ABILITIES))
        status = load(STATUS)["status"]
        names = {
            row["name"].removeprefix("item_"): row["name_loc"]
            for row in load(ITEM_NAMES)["result"]["data"]["itemabilities"]
            if row["name_loc"]
        }
        active_names = {
            subject: name
            for subject, name in names.items()
            if status.get(subject) in ("purchasable", "other_source")
        }
        graph = annotate_graph(
            build_graph(rules, evaluation, doc, node_index(heroes, names, status)), rules, doc
        )
        shown_doc, shown_evaluation = display_doc(doc), display_evaluation(evaluation)
        shown_graph = {
            **graph,
            "rules": [
                {**rule, "zh": f"【待定】{rule['zh']}"} if rule["status"] == "pending" else rule
                for rule in graph["rules"]
            ],
        }

        hero_dir, item_dir = output / "heroes", output / "items"
        hero_dir.mkdir(parents=True)
        item_dir.mkdir()
        hero_profiles = []
        for hero in sorted(heroes, key=lambda h: h["hero_id"]):
            profile = build_hero_profile(hero, shown_doc, shown_evaluation, terms, active_names)
            hero_profiles.append(profile)
            (hero_dir / f"hero-{hero['hero_id']}.md").write_text(
                render_markdown(profile), encoding="utf-8"
            )
        item_subjects = sorted(
            {row["subject"] for row in doc["rows"] if row["decision"] == "accept"}
            & set(active_names)
        )
        item_profiles = []
        for subject in item_subjects:
            profile = build_item_profile(
                subject, active_names[subject], status[subject], shown_doc, shown_graph, terms
            )
            item_profiles.append(profile)
            (item_dir / f"{subject}.md").write_text(render_item_markdown(profile), encoding="utf-8")
        mapping = load(MAPPING)
        traits = build_traits(mapping, doc, heroes)
        traits["compared_with_v1"] = compare_with_v1(traits, load(TRAITS_V1), mapping)

        _dump(
            output / "hero-profiles.json",
            {"schema": "mechanics-hero-profiles/1", "facts": FACTS, "profiles": hero_profiles},
        )
        _dump(
            output / "item-profiles.json",
            {"schema": "mechanics-item-profiles/1", "facts": FACTS, "profiles": item_profiles},
        )
        _dump(output / "counter-graph.json", graph)
        _dump(output / "hero-traits-v2.json", traits)
        changed = sorted(name for name in INPUTS if _digest(repo / name) != before[name])
        current = _digest_all(repo, IMPLEMENTATION)
        changed += sorted(
            name for name in IMPLEMENTATION if current[name] != IMPLEMENTATION_AT_IMPORT[name]
        )
        if changed:
            raise ValueError(f"Inputs changed during the build: {changed}")
        files = sorted(path for path in output.rglob("*") if path.is_file())
        _dump(
            output / "manifest.json",
            {
                "schema": "mechanics-derived-receipt/2",
                "patch_verified": False,
                "semantics": graph["semantics"],
                "input_sha256": before,
                "implementation_sha256": {name: _digest(repo / name) for name in IMPLEMENTATION},
                "output_sha256": {str(p.relative_to(output)): _digest(p) for p in files},
            },
        )
        return {"heroes": hero_profiles, "items": item_profiles, "graph": graph, "traits": traits}

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        result = run(args.output)
        print(len(result["heroes"]), "heroes", len(result["items"]), "items")

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    return SimpleNamespace(
        ROOT=ROOT,
        FACTS=FACTS,
        EVALUATION=EVALUATION,
        RULES=RULES,
        VOCABULARY=VOCABULARY,
        REGISTRY=REGISTRY,
        EXTRA_ABILITIES=EXTRA_ABILITIES,
        STATUS=STATUS,
        ITEM_NAMES=ITEM_NAMES,
        TRAITS_V1=TRAITS_V1,
        MAPPING=MAPPING,
        INPUTS=INPUTS,
        IMPLEMENTATION=IMPLEMENTATION,
        _digest_all=_digest_all,
        IMPLEMENTATION_AT_IMPORT=IMPLEMENTATION_AT_IMPORT,
        _dump=_dump,
        _digest=_digest,
        with_extra_abilities=with_extra_abilities,
        run=run,
    )


_derived[3] = _init_derived_v3()


def _init_derived_v4():
    return _init_derived_v3(
        facts="knowledge/mechanics/extractions/v14/facts-v14.json",
        evaluation="knowledge/mechanics/extractions/v14/rules-evaluation.json",
    )


_derived[4] = _init_derived_v4()


def _init_derived_v5():
    return _init_derived_v3(
        facts="knowledge/mechanics/extractions/v15/facts-v15.json",
        evaluation="knowledge/mechanics/extractions/v15/rules-evaluation.json",
        rules_path="knowledge/mechanics/extractions/v15/rules-expanded.json",
        status_path="knowledge/mechanics/retired-items-v2.json",
        extra_impl=("src/dota_items/data/mechanics_rules_v8.py",),
        conditional_edges=True,
    )


_derived[5] = _init_derived_v5()


def _init_derived_v6():
    from dota_items.data.mechanics_graph import (
        build_graph,
        build_item_profile,
        build_traits,
        compare_with_v1,
        node_index,
        render_item_markdown,
    )
    from dota_items.data.mechanics_graph_v2 import annotate_graph, display_doc
    from dota_items.data.mechanics_profiles import build_hero_profile, render_markdown

    DRAFT = _profiles_history.v2.DRAFT
    hero_relations = _profiles_history.v2.hero_relations
    item_relations = _profiles_history.v2.item_relations
    render_hero_relations = _profiles_history.v2.render_hero_relations
    render_item_relations = _profiles_history.v2.render_item_relations
    from dota_items.data.mechanics_rules_v8 import mark_conditional_edges

    ROOT = Path(__file__).resolve().parents[1]
    FACTS = "knowledge/mechanics/extractions/v16/facts-v16.json"
    EVALUATION = "knowledge/mechanics/extractions/v16/rules-evaluation.json"
    RULES = "knowledge/mechanics/extractions/v16/rules-expanded.json"
    VOCABULARY = "knowledge/mechanics/vocabulary-v13.json"
    REGISTRY = "knowledge/hero-capabilities/hero-registry.json"
    EXTRA_ABILITIES = "knowledge/mechanics/extra-abilities-v1.json"
    STATUS = "knowledge/mechanics/retired-items-v2.json"
    ITEM_NAMES = "knowledge/items/sources/itemlist-schinese.json"
    TRAITS_V1 = "knowledge/hero-traits/hero-traits-v1.json"
    MAPPING = "knowledge/hero-traits/trait-mapping-v3.json"
    INPUTS = (
        FACTS,
        EVALUATION,
        RULES,
        VOCABULARY,
        REGISTRY,
        EXTRA_ABILITIES,
        STATUS,
        ITEM_NAMES,
        TRAITS_V1,
        MAPPING,
    )
    IMPLEMENTATION = (
        "src/dota_items/data/mechanics_graph.py",
        "src/dota_items/data/mechanics_graph_v2.py",
        "src/dota_items/data/mechanics_profiles.py",
        "src/dota_items/data/mechanics_profiles_history.py",
        "src/dota_items/data/mechanics_rules_v8.py",
        "scripts/build_mechanics_history.py",
    )

    def _digest_all(repo, names):
        return {name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in names}

    IMPLEMENTATION_AT_IMPORT = _digest_all(ROOT, IMPLEMENTATION)

    def _dump(path, value):
        path.write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    def _digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def with_extra_abilities(heroes, extra):
        """Registry heroes plus abilities listed under them, without changing the registry."""
        added = {entry["hero_id"]: entry["abilities"] for entry in extra["heroes"]}
        return [
            {**hero, "abilities": [*hero["abilities"], *added.get(hero["hero_id"], [])]}
            for hero in heroes
        ]

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        before = {name: _digest(repo / name) for name in INPUTS}
        load = lambda name: json.loads((repo / name).read_text(encoding="utf-8"))  # noqa: E731
        doc, evaluation = load(FACTS), load(EVALUATION)
        rules = load(RULES)["rules"]
        terms = {term["id"]: term for term in load(VOCABULARY)["mechanisms"]}
        heroes = with_extra_abilities(load(REGISTRY)["heroes"], load(EXTRA_ABILITIES))
        status = load(STATUS)["status"]
        names = {
            row["name"].removeprefix("item_"): row["name_loc"]
            for row in load(ITEM_NAMES)["result"]["data"]["itemabilities"]
            if row["name_loc"]
        }
        active_names = {
            subject: name
            for subject, name in names.items()
            if status.get(subject) in ("purchasable", "other_source")
        }
        graph = mark_conditional_edges(
            annotate_graph(
                build_graph(rules, evaluation, doc, node_index(heroes, names, status)), rules, doc
            ),
            rules,
        )
        shown_doc = display_doc(doc)

        hero_dir, item_dir = output / "heroes", output / "items"
        hero_dir.mkdir(parents=True)
        item_dir.mkdir()
        hero_profiles = []
        for hero in sorted(heroes, key=lambda h: h["hero_id"]):
            profile = build_hero_profile(hero, shown_doc, evaluation, terms, active_names)
            page = render_markdown(profile).splitlines()
            relations = hero_relations(hero, graph, active_names)
            profile = {
                **{k: v for k, v in profile.items() if k not in ("countered_by", "can_counter")},
                "candidate_relations": relations,
            }
            hero_profiles.append(profile)
            (hero_dir / f"hero-{hero['hero_id']}.md").write_text(
                render_hero_relations(page, relations), encoding="utf-8"
            )
        item_subjects = sorted(
            {row["subject"] for row in doc["rows"] if row["decision"] == "accept"}
            & set(active_names)
        )
        item_profiles = []
        for subject in item_subjects:
            profile = build_item_profile(
                subject, active_names[subject], status[subject], shown_doc, graph, terms
            )
            page = render_item_markdown(profile).splitlines()
            relations = item_relations(subject, graph)
            profile = {
                **{k: v for k, v in profile.items() if k not in ("countered_by", "can_counter")},
                "candidate_relations": relations,
            }
            item_profiles.append(profile)
            (item_dir / f"{subject}.md").write_text(
                render_item_relations(page, relations), encoding="utf-8"
            )
        mapping = load(MAPPING)
        traits = build_traits(mapping, doc, heroes)
        traits["compared_with_v1"] = compare_with_v1(traits, load(TRAITS_V1), mapping)

        _dump(
            output / "hero-profiles.json",
            {
                "schema": "mechanics-hero-profiles/2",
                **DRAFT,
                "sources": {"facts": FACTS, "evaluation": EVALUATION, "rules": RULES},
                "profiles": hero_profiles,
            },
        )
        _dump(
            output / "item-profiles.json",
            {
                "schema": "mechanics-item-profiles/2",
                **DRAFT,
                "sources": {"facts": FACTS, "evaluation": EVALUATION, "rules": RULES},
                "profiles": item_profiles,
            },
        )
        _dump(output / "counter-graph.json", graph)
        _dump(output / "hero-traits-v2.json", traits)
        changed = sorted(name for name in INPUTS if _digest(repo / name) != before[name])
        current = _digest_all(repo, IMPLEMENTATION)
        changed += sorted(
            name for name in IMPLEMENTATION if current[name] != IMPLEMENTATION_AT_IMPORT[name]
        )
        if changed:
            raise ValueError(f"Inputs changed during the build: {changed}")
        files = sorted(path for path in output.rglob("*") if path.is_file())
        _dump(
            output / "manifest.json",
            {
                "schema": "mechanics-derived-receipt/2",
                **DRAFT,
                "patch_verified": False,
                "semantics": graph["semantics"],
                "input_sha256": before,
                "implementation_sha256": {name: _digest(repo / name) for name in IMPLEMENTATION},
                "output_sha256": {str(p.relative_to(output)): _digest(p) for p in files},
            },
        )
        return {"heroes": hero_profiles, "items": item_profiles, "graph": graph, "traits": traits}

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        result = run(args.output)
        print(len(result["heroes"]), "heroes", len(result["items"]), "items")

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    return SimpleNamespace(
        ROOT=ROOT,
        FACTS=FACTS,
        EVALUATION=EVALUATION,
        RULES=RULES,
        VOCABULARY=VOCABULARY,
        REGISTRY=REGISTRY,
        EXTRA_ABILITIES=EXTRA_ABILITIES,
        STATUS=STATUS,
        ITEM_NAMES=ITEM_NAMES,
        TRAITS_V1=TRAITS_V1,
        MAPPING=MAPPING,
        INPUTS=INPUTS,
        IMPLEMENTATION=IMPLEMENTATION,
        _digest_all=_digest_all,
        IMPLEMENTATION_AT_IMPORT=IMPLEMENTATION_AT_IMPORT,
        _dump=_dump,
        _digest=_digest,
        with_extra_abilities=with_extra_abilities,
        run=run,
    )


_derived[6] = _init_derived_v6()


def _init_derived_v7():
    from dota_items.data.mechanics_conditions import annotate_graph_conditions
    from dota_items.data.mechanics_graph import (
        build_graph,
        build_item_profile,
        build_traits,
        compare_with_v1,
        node_index,
        render_item_markdown,
    )
    from dota_items.data.mechanics_graph_v2 import annotate_graph, display_doc
    from dota_items.data.mechanics_profiles import build_hero_profile, render_markdown

    DRAFT = _profiles_history.v3.DRAFT
    hero_relations = _profiles_history.v3.hero_relations
    item_relations = _profiles_history.v3.item_relations
    render_hero_relations = _profiles_history.v3.render_hero_relations
    render_item_relations = _profiles_history.v3.render_item_relations
    from dota_items.data.mechanics_rules_v8 import mark_conditional_edges

    ROOT = Path(__file__).resolve().parents[1]
    FACTS = "knowledge/mechanics/extractions/v17/facts-v17.json"
    EVALUATION = "knowledge/mechanics/extractions/v17/rules-evaluation.json"
    RULES = "knowledge/mechanics/extractions/v17/rules-expanded.json"
    VOCABULARY = "knowledge/mechanics/vocabulary-v13.json"
    REGISTRY = "knowledge/hero-capabilities/hero-registry.json"
    EXTRA_ABILITIES = "knowledge/mechanics/extra-abilities-v1.json"
    STATUS = "knowledge/mechanics/retired-items-v2.json"
    ITEM_NAMES = "knowledge/items/sources/itemlist-schinese.json"
    TRAITS_V1 = "knowledge/hero-traits/hero-traits-v1.json"
    MAPPING = "knowledge/hero-traits/trait-mapping-v3.json"
    INPUTS = (
        FACTS,
        EVALUATION,
        RULES,
        VOCABULARY,
        REGISTRY,
        EXTRA_ABILITIES,
        STATUS,
        ITEM_NAMES,
        TRAITS_V1,
        MAPPING,
    )
    IMPLEMENTATION = (
        "src/dota_items/data/mechanics_graph.py",
        "src/dota_items/data/mechanics_graph_v2.py",
        "src/dota_items/data/mechanics_profiles.py",
        "src/dota_items/data/mechanics_profiles_history.py",
        "src/dota_items/data/mechanics_profiles_history.py",
        "src/dota_items/data/mechanics_conditions.py",
        "src/dota_items/data/mechanics_rules_v8.py",
        "scripts/build_mechanics_history.py",
    )

    def _digest_all(repo, names):
        return {name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in names}

    IMPLEMENTATION_AT_IMPORT = _digest_all(ROOT, IMPLEMENTATION)

    def _dump(path, value):
        path.write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    def _digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def with_extra_abilities(heroes, extra):
        """Registry heroes plus abilities listed under them, without changing the registry."""
        added = {entry["hero_id"]: entry["abilities"] for entry in extra["heroes"]}
        return [
            {**hero, "abilities": [*hero["abilities"], *added.get(hero["hero_id"], [])]}
            for hero in heroes
        ]

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        before = {name: _digest(repo / name) for name in INPUTS}
        load = lambda name: json.loads((repo / name).read_text(encoding="utf-8"))  # noqa: E731
        doc, evaluation = load(FACTS), load(EVALUATION)
        rules = load(RULES)["rules"]
        terms = {term["id"]: term for term in load(VOCABULARY)["mechanisms"]}
        heroes = with_extra_abilities(load(REGISTRY)["heroes"], load(EXTRA_ABILITIES))
        status = load(STATUS)["status"]
        names = {
            row["name"].removeprefix("item_"): row["name_loc"]
            for row in load(ITEM_NAMES)["result"]["data"]["itemabilities"]
            if row["name_loc"]
        }
        active_names = {
            subject: name
            for subject, name in names.items()
            if status.get(subject) in ("purchasable", "other_source")
        }
        graph = annotate_graph_conditions(
            mark_conditional_edges(
                annotate_graph(
                    build_graph(rules, evaluation, doc, node_index(heroes, names, status)),
                    rules,
                    doc,
                ),
                rules,
            ),
            evaluation,
        )
        shown_doc = display_doc(doc)

        hero_dir, item_dir = output / "heroes", output / "items"
        hero_dir.mkdir(parents=True)
        item_dir.mkdir()
        hero_profiles = []
        for hero in sorted(heroes, key=lambda h: h["hero_id"]):
            profile = build_hero_profile(hero, shown_doc, evaluation, terms, active_names)
            page = render_markdown(profile).splitlines()
            relations = hero_relations(hero, graph, active_names)
            profile = {
                **{k: v for k, v in profile.items() if k not in ("countered_by", "can_counter")},
                "candidate_relations": relations,
            }
            hero_profiles.append(profile)
            (hero_dir / f"hero-{hero['hero_id']}.md").write_text(
                render_hero_relations(page, relations), encoding="utf-8"
            )
        item_subjects = sorted(
            {row["subject"] for row in doc["rows"] if row["decision"] == "accept"}
            & set(active_names)
        )
        item_profiles = []
        for subject in item_subjects:
            profile = build_item_profile(
                subject, active_names[subject], status[subject], shown_doc, graph, terms
            )
            page = render_item_markdown(profile).splitlines()
            relations = item_relations(subject, graph)
            profile = {
                **{k: v for k, v in profile.items() if k not in ("countered_by", "can_counter")},
                "candidate_relations": relations,
            }
            item_profiles.append(profile)
            (item_dir / f"{subject}.md").write_text(
                render_item_relations(page, relations), encoding="utf-8"
            )
        mapping = load(MAPPING)
        traits = build_traits(mapping, doc, heroes)
        traits["compared_with_v1"] = compare_with_v1(traits, load(TRAITS_V1), mapping)

        _dump(
            output / "hero-profiles.json",
            {
                "schema": "mechanics-hero-profiles/3",
                **DRAFT,
                "sources": {"facts": FACTS, "evaluation": EVALUATION, "rules": RULES},
                "profiles": hero_profiles,
            },
        )
        _dump(
            output / "item-profiles.json",
            {
                "schema": "mechanics-item-profiles/3",
                **DRAFT,
                "sources": {"facts": FACTS, "evaluation": EVALUATION, "rules": RULES},
                "profiles": item_profiles,
            },
        )
        _dump(output / "counter-graph.json", graph)
        _dump(output / "hero-traits-v2.json", traits)
        changed = sorted(name for name in INPUTS if _digest(repo / name) != before[name])
        current = _digest_all(repo, IMPLEMENTATION)
        changed += sorted(
            name for name in IMPLEMENTATION if current[name] != IMPLEMENTATION_AT_IMPORT[name]
        )
        if changed:
            raise ValueError(f"Inputs changed during the build: {changed}")
        files = sorted(path for path in output.rglob("*") if path.is_file())
        _dump(
            output / "manifest.json",
            {
                "schema": "mechanics-derived-receipt/2",
                **DRAFT,
                "patch_verified": False,
                "semantics": graph["semantics"],
                "input_sha256": before,
                "implementation_sha256": {name: _digest(repo / name) for name in IMPLEMENTATION},
                "output_sha256": {str(p.relative_to(output)): _digest(p) for p in files},
            },
        )
        return {"heroes": hero_profiles, "items": item_profiles, "graph": graph, "traits": traits}

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        result = run(args.output)
        print(len(result["heroes"]), "heroes", len(result["items"]), "items")

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    return SimpleNamespace(
        ROOT=ROOT,
        FACTS=FACTS,
        EVALUATION=EVALUATION,
        RULES=RULES,
        VOCABULARY=VOCABULARY,
        REGISTRY=REGISTRY,
        EXTRA_ABILITIES=EXTRA_ABILITIES,
        STATUS=STATUS,
        ITEM_NAMES=ITEM_NAMES,
        TRAITS_V1=TRAITS_V1,
        MAPPING=MAPPING,
        INPUTS=INPUTS,
        IMPLEMENTATION=IMPLEMENTATION,
        _digest_all=_digest_all,
        IMPLEMENTATION_AT_IMPORT=IMPLEMENTATION_AT_IMPORT,
        _dump=_dump,
        _digest=_digest,
        with_extra_abilities=with_extra_abilities,
        run=run,
    )


_derived[7] = _init_derived_v7()


def _init_derived_v8():
    from dota_items.data.mechanics_conditions import annotate_graph_conditions
    from dota_items.data.mechanics_graph import (
        build_graph,
        build_item_profile,
        node_index,
        render_item_markdown,
    )
    from dota_items.data.mechanics_graph_v2 import annotate_graph, display_doc
    from dota_items.data.mechanics_profiles import build_hero_profile, render_markdown

    DRAFT = _profiles_history.v3.DRAFT
    hero_relations = _profiles_history.v3.hero_relations
    item_relations = _profiles_history.v3.item_relations
    render_hero_relations = _profiles_history.v3.render_hero_relations
    render_item_relations = _profiles_history.v3.render_item_relations
    from dota_items.data.mechanics_rules_v8 import mark_conditional_edges
    from dota_items.data.mechanics_traits_v3 import build_traits_v3

    ROOT = Path(__file__).resolve().parents[1]
    FACTS = "knowledge/mechanics/extractions/v18/facts-v18.json"
    EVALUATION = "knowledge/mechanics/extractions/v18/rules-evaluation.json"
    RULES = "knowledge/mechanics/extractions/v18/rules-expanded.json"
    VOCABULARY = "knowledge/mechanics/vocabulary-v13.json"
    REGISTRY = "knowledge/hero-capabilities/hero-registry.json"
    EXTRA_ABILITIES = "knowledge/mechanics/extra-abilities-v1.json"
    STATUS = "knowledge/mechanics/retired-items-v2.json"
    ITEM_NAMES = "knowledge/items/sources/itemlist-schinese.json"
    TRAITS_V1 = "knowledge/hero-traits/hero-traits-v1.json"
    MAPPING = "knowledge/hero-traits/trait-mapping-v4.json"
    INPUTS = (
        FACTS,
        EVALUATION,
        RULES,
        VOCABULARY,
        REGISTRY,
        EXTRA_ABILITIES,
        STATUS,
        ITEM_NAMES,
        TRAITS_V1,
        MAPPING,
    )
    IMPLEMENTATION = (
        "src/dota_items/data/mechanics_graph.py",
        "src/dota_items/data/mechanics_graph_v2.py",
        "src/dota_items/data/mechanics_profiles.py",
        "src/dota_items/data/mechanics_profiles_history.py",
        "src/dota_items/data/mechanics_profiles_history.py",
        "src/dota_items/data/mechanics_conditions.py",
        "src/dota_items/data/mechanics_rules_v8.py",
        "src/dota_items/data/mechanics_traits_v3.py",
        "scripts/build_mechanics_history.py",
    )

    def _digest_all(repo, names):
        return {name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in names}

    IMPLEMENTATION_AT_IMPORT = _digest_all(ROOT, IMPLEMENTATION)

    def _dump(path, value):
        path.write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    def _digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def with_extra_abilities(heroes, extra):
        """Registry heroes plus abilities listed under them, without changing the registry."""
        added = {entry["hero_id"]: entry["abilities"] for entry in extra["heroes"]}
        return [
            {**hero, "abilities": [*hero["abilities"], *added.get(hero["hero_id"], [])]}
            for hero in heroes
        ]

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        before = {name: _digest(repo / name) for name in INPUTS}
        load = lambda name: json.loads((repo / name).read_text(encoding="utf-8"))  # noqa: E731
        doc, evaluation = load(FACTS), load(EVALUATION)
        rules = load(RULES)["rules"]
        terms = {term["id"]: term for term in load(VOCABULARY)["mechanisms"]}
        heroes = with_extra_abilities(load(REGISTRY)["heroes"], load(EXTRA_ABILITIES))
        status = load(STATUS)["status"]
        names = {
            row["name"].removeprefix("item_"): row["name_loc"]
            for row in load(ITEM_NAMES)["result"]["data"]["itemabilities"]
            if row["name_loc"]
        }
        active_names = {
            subject: name
            for subject, name in names.items()
            if status.get(subject) in ("purchasable", "other_source")
        }
        graph = annotate_graph_conditions(
            mark_conditional_edges(
                annotate_graph(
                    build_graph(rules, evaluation, doc, node_index(heroes, names, status)),
                    rules,
                    doc,
                ),
                rules,
            ),
            evaluation,
        )
        shown_doc = display_doc(doc)

        hero_dir, item_dir = output / "heroes", output / "items"
        hero_dir.mkdir(parents=True)
        item_dir.mkdir()
        hero_profiles = []
        for hero in sorted(heroes, key=lambda h: h["hero_id"]):
            profile = build_hero_profile(hero, shown_doc, evaluation, terms, active_names)
            page = render_markdown(profile).splitlines()
            relations = hero_relations(hero, graph, active_names)
            profile = {
                **{k: v for k, v in profile.items() if k not in ("countered_by", "can_counter")},
                "candidate_relations": relations,
            }
            hero_profiles.append(profile)
            (hero_dir / f"hero-{hero['hero_id']}.md").write_text(
                render_hero_relations(page, relations), encoding="utf-8"
            )
        item_subjects = sorted(
            {row["subject"] for row in doc["rows"] if row["decision"] == "accept"}
            & set(active_names)
        )
        item_profiles = []
        for subject in item_subjects:
            profile = build_item_profile(
                subject, active_names[subject], status[subject], shown_doc, graph, terms
            )
            page = render_item_markdown(profile).splitlines()
            relations = item_relations(subject, graph)
            profile = {
                **{k: v for k, v in profile.items() if k not in ("countered_by", "can_counter")},
                "candidate_relations": relations,
            }
            item_profiles.append(profile)
            (item_dir / f"{subject}.md").write_text(
                render_item_relations(page, relations), encoding="utf-8"
            )
        mapping = load(MAPPING)
        traits = build_traits_v3(mapping, doc, heroes, rules)

        _dump(
            output / "hero-profiles.json",
            {
                "schema": "mechanics-hero-profiles/3",
                **DRAFT,
                "sources": {"facts": FACTS, "evaluation": EVALUATION, "rules": RULES},
                "profiles": hero_profiles,
            },
        )
        _dump(
            output / "item-profiles.json",
            {
                "schema": "mechanics-item-profiles/3",
                **DRAFT,
                "sources": {"facts": FACTS, "evaluation": EVALUATION, "rules": RULES},
                "profiles": item_profiles,
            },
        )
        _dump(output / "counter-graph.json", graph)
        _dump(output / "hero-traits-v3.json", traits)
        changed = sorted(name for name in INPUTS if _digest(repo / name) != before[name])
        current = _digest_all(repo, IMPLEMENTATION)
        changed += sorted(
            name for name in IMPLEMENTATION if current[name] != IMPLEMENTATION_AT_IMPORT[name]
        )
        if changed:
            raise ValueError(f"Inputs changed during the build: {changed}")
        files = sorted(path for path in output.rglob("*") if path.is_file())
        _dump(
            output / "manifest.json",
            {
                "schema": "mechanics-derived-receipt/2",
                **DRAFT,
                "patch_verified": False,
                "semantics": graph["semantics"],
                "input_sha256": before,
                "implementation_sha256": {name: _digest(repo / name) for name in IMPLEMENTATION},
                "output_sha256": {str(p.relative_to(output)): _digest(p) for p in files},
            },
        )
        return {"heroes": hero_profiles, "items": item_profiles, "graph": graph, "traits": traits}

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        result = run(args.output)
        print(len(result["heroes"]), "heroes", len(result["items"]), "items")

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    return SimpleNamespace(
        ROOT=ROOT,
        FACTS=FACTS,
        EVALUATION=EVALUATION,
        RULES=RULES,
        VOCABULARY=VOCABULARY,
        REGISTRY=REGISTRY,
        EXTRA_ABILITIES=EXTRA_ABILITIES,
        STATUS=STATUS,
        ITEM_NAMES=ITEM_NAMES,
        TRAITS_V1=TRAITS_V1,
        MAPPING=MAPPING,
        INPUTS=INPUTS,
        IMPLEMENTATION=IMPLEMENTATION,
        _digest_all=_digest_all,
        IMPLEMENTATION_AT_IMPORT=IMPLEMENTATION_AT_IMPORT,
        _dump=_dump,
        _digest=_digest,
        with_extra_abilities=with_extra_abilities,
        run=run,
    )


_derived[8] = _init_derived_v8()


def _init_derived_v9():
    from dota_items.data.mechanics_conditions import annotate_graph_conditions
    from dota_items.data.mechanics_graph import (
        build_graph,
        build_item_profile,
        node_index,
        render_item_markdown,
    )
    from dota_items.data.mechanics_graph_v2 import annotate_graph, display_doc
    from dota_items.data.mechanics_profiles import build_hero_profile, render_markdown

    DRAFT = _profiles_history.v3.DRAFT
    hero_relations = _profiles_history.v3.hero_relations
    item_relations = _profiles_history.v3.item_relations
    render_hero_relations = _profiles_history.v3.render_hero_relations
    render_item_relations = _profiles_history.v3.render_item_relations
    from dota_items.data.mechanics_rules_v8 import mark_conditional_edges
    from dota_items.data.mechanics_traits_v3 import build_traits_v3

    ROOT = Path(__file__).resolve().parents[1]
    FACTS = "knowledge/mechanics/extractions/v19/facts-v19.json"
    EVALUATION = "knowledge/mechanics/extractions/v19/rules-evaluation.json"
    RULES = "knowledge/mechanics/extractions/v19/rules-expanded.json"
    VOCABULARY = "knowledge/mechanics/vocabulary-v13.json"
    REGISTRY = "knowledge/hero-capabilities/hero-registry.json"
    EXTRA_ABILITIES = "knowledge/mechanics/extra-abilities-v1.json"
    STATUS = "knowledge/mechanics/retired-items-v2.json"
    ITEM_NAMES = "knowledge/items/sources/itemlist-schinese.json"
    TRAITS_V1 = "knowledge/hero-traits/hero-traits-v1.json"
    MAPPING = "knowledge/hero-traits/trait-mapping-v4.json"
    INPUTS = (
        FACTS,
        EVALUATION,
        RULES,
        VOCABULARY,
        REGISTRY,
        EXTRA_ABILITIES,
        STATUS,
        ITEM_NAMES,
        TRAITS_V1,
        MAPPING,
    )
    IMPLEMENTATION = (
        "src/dota_items/data/mechanics_graph.py",
        "src/dota_items/data/mechanics_graph_v2.py",
        "src/dota_items/data/mechanics_profiles.py",
        "src/dota_items/data/mechanics_profiles_history.py",
        "src/dota_items/data/mechanics_profiles_history.py",
        "src/dota_items/data/mechanics_conditions.py",
        "src/dota_items/data/mechanics_rules_v8.py",
        "src/dota_items/data/mechanics_traits_v3.py",
        "scripts/build_mechanics_history.py",
    )

    def _digest_all(repo, names):
        return {name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in names}

    IMPLEMENTATION_AT_IMPORT = _digest_all(ROOT, IMPLEMENTATION)

    def _dump(path, value):
        path.write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    def _digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def with_extra_abilities(heroes, extra):
        """Registry heroes plus abilities listed under them, without changing the registry."""
        added = {entry["hero_id"]: entry["abilities"] for entry in extra["heroes"]}
        return [
            {**hero, "abilities": [*hero["abilities"], *added.get(hero["hero_id"], [])]}
            for hero in heroes
        ]

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        before = {name: _digest(repo / name) for name in INPUTS}
        load = lambda name: json.loads((repo / name).read_text(encoding="utf-8"))  # noqa: E731
        doc, evaluation = load(FACTS), load(EVALUATION)
        rules = load(RULES)["rules"]
        terms = {term["id"]: term for term in load(VOCABULARY)["mechanisms"]}
        heroes = with_extra_abilities(load(REGISTRY)["heroes"], load(EXTRA_ABILITIES))
        status = load(STATUS)["status"]
        names = {
            row["name"].removeprefix("item_"): row["name_loc"]
            for row in load(ITEM_NAMES)["result"]["data"]["itemabilities"]
            if row["name_loc"]
        }
        active_names = {
            subject: name
            for subject, name in names.items()
            if status.get(subject) in ("purchasable", "other_source")
        }
        graph = annotate_graph_conditions(
            mark_conditional_edges(
                annotate_graph(
                    build_graph(rules, evaluation, doc, node_index(heroes, names, status)),
                    rules,
                    doc,
                ),
                rules,
            ),
            evaluation,
        )
        shown_doc = display_doc(doc)

        hero_dir, item_dir = output / "heroes", output / "items"
        hero_dir.mkdir(parents=True)
        item_dir.mkdir()
        hero_profiles = []
        for hero in sorted(heroes, key=lambda h: h["hero_id"]):
            profile = build_hero_profile(hero, shown_doc, evaluation, terms, active_names)
            page = render_markdown(profile).splitlines()
            relations = hero_relations(hero, graph, active_names)
            profile = {
                **{k: v for k, v in profile.items() if k not in ("countered_by", "can_counter")},
                "candidate_relations": relations,
            }
            hero_profiles.append(profile)
            (hero_dir / f"hero-{hero['hero_id']}.md").write_text(
                render_hero_relations(page, relations), encoding="utf-8"
            )
        item_subjects = sorted(
            {row["subject"] for row in doc["rows"] if row["decision"] == "accept"}
            & set(active_names)
        )
        item_profiles = []
        for subject in item_subjects:
            profile = build_item_profile(
                subject, active_names[subject], status[subject], shown_doc, graph, terms
            )
            page = render_item_markdown(profile).splitlines()
            relations = item_relations(subject, graph)
            profile = {
                **{k: v for k, v in profile.items() if k not in ("countered_by", "can_counter")},
                "candidate_relations": relations,
            }
            item_profiles.append(profile)
            (item_dir / f"{subject}.md").write_text(
                render_item_relations(page, relations), encoding="utf-8"
            )
        mapping = load(MAPPING)
        traits = build_traits_v3(mapping, doc, heroes, rules)

        _dump(
            output / "hero-profiles.json",
            {
                "schema": "mechanics-hero-profiles/3",
                **DRAFT,
                "sources": {"facts": FACTS, "evaluation": EVALUATION, "rules": RULES},
                "profiles": hero_profiles,
            },
        )
        _dump(
            output / "item-profiles.json",
            {
                "schema": "mechanics-item-profiles/3",
                **DRAFT,
                "sources": {"facts": FACTS, "evaluation": EVALUATION, "rules": RULES},
                "profiles": item_profiles,
            },
        )
        _dump(output / "counter-graph.json", graph)
        _dump(output / "hero-traits-v3.json", traits)
        changed = sorted(name for name in INPUTS if _digest(repo / name) != before[name])
        current = _digest_all(repo, IMPLEMENTATION)
        changed += sorted(
            name for name in IMPLEMENTATION if current[name] != IMPLEMENTATION_AT_IMPORT[name]
        )
        if changed:
            raise ValueError(f"Inputs changed during the build: {changed}")
        files = sorted(path for path in output.rglob("*") if path.is_file())
        _dump(
            output / "manifest.json",
            {
                "schema": "mechanics-derived-receipt/2",
                **DRAFT,
                "patch_verified": False,
                "semantics": graph["semantics"],
                "input_sha256": before,
                "implementation_sha256": {name: _digest(repo / name) for name in IMPLEMENTATION},
                "output_sha256": {str(p.relative_to(output)): _digest(p) for p in files},
            },
        )
        return {"heroes": hero_profiles, "items": item_profiles, "graph": graph, "traits": traits}

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        result = run(args.output)
        print(len(result["heroes"]), "heroes", len(result["items"]), "items")

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    return SimpleNamespace(
        ROOT=ROOT,
        FACTS=FACTS,
        EVALUATION=EVALUATION,
        RULES=RULES,
        VOCABULARY=VOCABULARY,
        REGISTRY=REGISTRY,
        EXTRA_ABILITIES=EXTRA_ABILITIES,
        STATUS=STATUS,
        ITEM_NAMES=ITEM_NAMES,
        TRAITS_V1=TRAITS_V1,
        MAPPING=MAPPING,
        INPUTS=INPUTS,
        IMPLEMENTATION=IMPLEMENTATION,
        _digest_all=_digest_all,
        IMPLEMENTATION_AT_IMPORT=IMPLEMENTATION_AT_IMPORT,
        _dump=_dump,
        _digest=_digest,
        with_extra_abilities=with_extra_abilities,
        run=run,
    )


_derived[9] = _init_derived_v9()


def _init_derived_v10():
    from dota_items.data.mechanics_conditions import annotate_graph_conditions
    from dota_items.data.mechanics_graph import (
        build_graph,
        build_item_profile,
        node_index,
        render_item_markdown,
    )
    from dota_items.data.mechanics_graph_v2 import annotate_graph, display_doc
    from dota_items.data.mechanics_profiles import build_hero_profile, render_markdown

    DRAFT = _profiles_history.v4.DRAFT
    hero_relations = _profiles_history.v4.hero_relations
    item_relations = _profiles_history.v4.item_relations
    render_hero_relations = _profiles_history.v4.render_hero_relations
    render_item_relations = _profiles_history.v4.render_item_relations
    from dota_items.data.mechanics_rules_v8 import mark_conditional_edges
    from dota_items.data.mechanics_traits_v3 import build_traits_v3

    ROOT = Path(__file__).resolve().parents[1]
    FACTS = "knowledge/mechanics/extractions/v19/facts-v19.json"
    EVALUATION = "knowledge/mechanics/extractions/v19/rules-evaluation.json"
    RULES = "knowledge/mechanics/extractions/v19/rules-expanded.json"
    VOCABULARY = "knowledge/mechanics/vocabulary-v13.json"
    REGISTRY = "knowledge/hero-capabilities/hero-registry.json"
    EXTRA_ABILITIES = "knowledge/mechanics/extra-abilities-v1.json"
    STATUS = "knowledge/mechanics/retired-items-v2.json"
    ITEM_NAMES = "knowledge/items/sources/itemlist-schinese.json"
    TRAITS_V1 = "knowledge/hero-traits/hero-traits-v1.json"
    MAPPING = "knowledge/hero-traits/trait-mapping-v4.json"
    INPUTS = (
        FACTS,
        EVALUATION,
        RULES,
        VOCABULARY,
        REGISTRY,
        EXTRA_ABILITIES,
        STATUS,
        ITEM_NAMES,
        TRAITS_V1,
        MAPPING,
    )
    IMPLEMENTATION = (
        "src/dota_items/data/mechanics_graph.py",
        "src/dota_items/data/mechanics_graph_v2.py",
        "src/dota_items/data/mechanics_profiles.py",
        "src/dota_items/data/mechanics_profiles_history.py",
        "src/dota_items/data/mechanics_profiles_history.py",
        "src/dota_items/data/mechanics_profiles_history.py",
        "src/dota_items/data/mechanics_conditions.py",
        "src/dota_items/data/mechanics_rules_v8.py",
        "src/dota_items/data/mechanics_traits_v3.py",
        "scripts/build_mechanics_history.py",
    )

    def _digest_all(repo, names):
        return {name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in names}

    IMPLEMENTATION_AT_IMPORT = _digest_all(ROOT, IMPLEMENTATION)

    def _dump(path, value):
        path.write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    def _digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def with_extra_abilities(heroes, extra):
        """Registry heroes plus abilities listed under them, without changing the registry."""
        added = {entry["hero_id"]: entry["abilities"] for entry in extra["heroes"]}
        return [
            {**hero, "abilities": [*hero["abilities"], *added.get(hero["hero_id"], [])]}
            for hero in heroes
        ]

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        before = {name: _digest(repo / name) for name in INPUTS}
        load = lambda name: json.loads((repo / name).read_text(encoding="utf-8"))  # noqa: E731
        doc, evaluation = load(FACTS), load(EVALUATION)
        rules = load(RULES)["rules"]
        terms = {term["id"]: term for term in load(VOCABULARY)["mechanisms"]}
        heroes = with_extra_abilities(load(REGISTRY)["heroes"], load(EXTRA_ABILITIES))
        status = load(STATUS)["status"]
        names = {
            row["name"].removeprefix("item_"): row["name_loc"]
            for row in load(ITEM_NAMES)["result"]["data"]["itemabilities"]
            if row["name_loc"]
        }
        active_names = {
            subject: name
            for subject, name in names.items()
            if status.get(subject) in ("purchasable", "other_source")
        }
        graph = annotate_graph_conditions(
            mark_conditional_edges(
                annotate_graph(
                    build_graph(rules, evaluation, doc, node_index(heroes, names, status)),
                    rules,
                    doc,
                ),
                rules,
            ),
            evaluation,
        )
        shown_doc = display_doc(doc)

        hero_dir, item_dir = output / "heroes", output / "items"
        hero_dir.mkdir(parents=True)
        item_dir.mkdir()
        hero_profiles = []
        for hero in sorted(heroes, key=lambda h: h["hero_id"]):
            profile = build_hero_profile(hero, shown_doc, evaluation, terms, active_names)
            page = render_markdown(profile).splitlines()
            relations = hero_relations(hero, graph, active_names)
            profile = {
                **{k: v for k, v in profile.items() if k not in ("countered_by", "can_counter")},
                "candidate_relations": relations,
            }
            hero_profiles.append(profile)
            (hero_dir / f"hero-{hero['hero_id']}.md").write_text(
                render_hero_relations(page, relations), encoding="utf-8"
            )
        item_subjects = sorted(
            {row["subject"] for row in doc["rows"] if row["decision"] == "accept"}
            & set(active_names)
        )
        item_profiles = []
        subject_names = {
            entry["subject"]: f"{entry['hero_zh']}·{entry['name_zh']}"
            if entry.get("hero_zh")
            else entry["name_zh"]
            for rule in graph["rules"]
            for side in ("sources", "targets")
            for entry in rule[side]
        }
        for subject in item_subjects:
            profile = build_item_profile(
                subject, active_names[subject], status[subject], shown_doc, graph, terms
            )
            page = render_item_markdown(profile).splitlines()
            relations = item_relations(subject, graph)
            profile = {
                **{k: v for k, v in profile.items() if k not in ("countered_by", "can_counter")},
                "candidate_relations": relations,
            }
            item_profiles.append(profile)
            (item_dir / f"{subject}.md").write_text(
                render_item_relations(page, relations, subject_names), encoding="utf-8"
            )
        mapping = load(MAPPING)
        traits = build_traits_v3(mapping, doc, heroes, rules)

        _dump(
            output / "hero-profiles.json",
            {
                "schema": "mechanics-hero-profiles/3",
                **DRAFT,
                "sources": {"facts": FACTS, "evaluation": EVALUATION, "rules": RULES},
                "profiles": hero_profiles,
            },
        )
        _dump(
            output / "item-profiles.json",
            {
                "schema": "mechanics-item-profiles/3",
                **DRAFT,
                "sources": {"facts": FACTS, "evaluation": EVALUATION, "rules": RULES},
                "profiles": item_profiles,
            },
        )
        _dump(output / "counter-graph.json", graph)
        _dump(output / "hero-traits-v3.json", traits)
        changed = sorted(name for name in INPUTS if _digest(repo / name) != before[name])
        current = _digest_all(repo, IMPLEMENTATION)
        changed += sorted(
            name for name in IMPLEMENTATION if current[name] != IMPLEMENTATION_AT_IMPORT[name]
        )
        if changed:
            raise ValueError(f"Inputs changed during the build: {changed}")
        files = sorted(path for path in output.rglob("*") if path.is_file())
        _dump(
            output / "manifest.json",
            {
                "schema": "mechanics-derived-receipt/2",
                **DRAFT,
                "patch_verified": False,
                "semantics": graph["semantics"],
                "input_sha256": before,
                "implementation_sha256": {name: _digest(repo / name) for name in IMPLEMENTATION},
                "output_sha256": {str(p.relative_to(output)): _digest(p) for p in files},
            },
        )
        return {"heroes": hero_profiles, "items": item_profiles, "graph": graph, "traits": traits}

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        result = run(args.output)
        print(len(result["heroes"]), "heroes", len(result["items"]), "items")

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    return SimpleNamespace(
        ROOT=ROOT,
        FACTS=FACTS,
        EVALUATION=EVALUATION,
        RULES=RULES,
        VOCABULARY=VOCABULARY,
        REGISTRY=REGISTRY,
        EXTRA_ABILITIES=EXTRA_ABILITIES,
        STATUS=STATUS,
        ITEM_NAMES=ITEM_NAMES,
        TRAITS_V1=TRAITS_V1,
        MAPPING=MAPPING,
        INPUTS=INPUTS,
        IMPLEMENTATION=IMPLEMENTATION,
        _digest_all=_digest_all,
        IMPLEMENTATION_AT_IMPORT=IMPLEMENTATION_AT_IMPORT,
        _dump=_dump,
        _digest=_digest,
        with_extra_abilities=with_extra_abilities,
        run=run,
    )


_derived[10] = _init_derived_v10()


def _init_derived_v11():
    from dota_items.data.mechanics_conditions import annotate_graph_conditions
    from dota_items.data.mechanics_graph import (
        build_graph,
        build_item_profile,
        node_index,
        render_item_markdown,
    )
    from dota_items.data.mechanics_graph_v2 import annotate_graph, display_doc
    from dota_items.data.mechanics_profiles import build_hero_profile, render_markdown

    DRAFT = _profiles_history.v4.DRAFT
    hero_relations = _profiles_history.v4.hero_relations
    item_relations = _profiles_history.v4.item_relations
    render_hero_relations = _profiles_history.v4.render_hero_relations
    render_item_relations = _profiles_history.v4.render_item_relations
    from dota_items.data.mechanics_rules_v8 import mark_conditional_edges
    from dota_items.data.mechanics_traits_v3 import build_traits_v3

    ROOT = Path(__file__).resolve().parents[1]
    FACTS = "knowledge/mechanics/extractions/v20/facts-v20.json"
    EVALUATION = "knowledge/mechanics/extractions/v20/rules-evaluation.json"
    RULES = "knowledge/mechanics/extractions/v20/rules-expanded.json"
    VOCABULARY = "knowledge/mechanics/vocabulary-v13.json"
    REGISTRY = "knowledge/hero-capabilities/hero-registry.json"
    EXTRA_ABILITIES = "knowledge/mechanics/extra-abilities-v1.json"
    STATUS = "knowledge/mechanics/retired-items-v2.json"
    ITEM_NAMES = "knowledge/items/sources/itemlist-schinese.json"
    TRAITS_V1 = "knowledge/hero-traits/hero-traits-v1.json"
    MAPPING = "knowledge/hero-traits/trait-mapping-v4.json"
    INPUTS = (
        FACTS,
        EVALUATION,
        RULES,
        VOCABULARY,
        REGISTRY,
        EXTRA_ABILITIES,
        STATUS,
        ITEM_NAMES,
        TRAITS_V1,
        MAPPING,
    )
    IMPLEMENTATION = (
        "src/dota_items/data/mechanics_graph.py",
        "src/dota_items/data/mechanics_graph_v2.py",
        "src/dota_items/data/mechanics_profiles.py",
        "src/dota_items/data/mechanics_profiles_history.py",
        "src/dota_items/data/mechanics_profiles_history.py",
        "src/dota_items/data/mechanics_profiles_history.py",
        "src/dota_items/data/mechanics_conditions.py",
        "src/dota_items/data/mechanics_rules_v8.py",
        "src/dota_items/data/mechanics_traits_v3.py",
        "scripts/build_mechanics_history.py",
    )

    def _digest_all(repo, names):
        return {name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in names}

    IMPLEMENTATION_AT_IMPORT = _digest_all(ROOT, IMPLEMENTATION)

    def _dump(path, value):
        path.write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    def _digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def with_extra_abilities(heroes, extra):
        """Registry heroes plus abilities listed under them, without changing the registry."""
        added = {entry["hero_id"]: entry["abilities"] for entry in extra["heroes"]}
        return [
            {**hero, "abilities": [*hero["abilities"], *added.get(hero["hero_id"], [])]}
            for hero in heroes
        ]

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        before = {name: _digest(repo / name) for name in INPUTS}
        load = lambda name: json.loads((repo / name).read_text(encoding="utf-8"))  # noqa: E731
        doc, evaluation = load(FACTS), load(EVALUATION)
        rules = load(RULES)["rules"]
        terms = {term["id"]: term for term in load(VOCABULARY)["mechanisms"]}
        heroes = with_extra_abilities(load(REGISTRY)["heroes"], load(EXTRA_ABILITIES))
        status = load(STATUS)["status"]
        names = {
            row["name"].removeprefix("item_"): row["name_loc"]
            for row in load(ITEM_NAMES)["result"]["data"]["itemabilities"]
            if row["name_loc"]
        }
        active_names = {
            subject: name
            for subject, name in names.items()
            if status.get(subject) in ("purchasable", "other_source")
        }
        graph = annotate_graph_conditions(
            mark_conditional_edges(
                annotate_graph(
                    build_graph(rules, evaluation, doc, node_index(heroes, names, status)),
                    rules,
                    doc,
                ),
                rules,
            ),
            evaluation,
        )
        shown_doc = display_doc(doc)

        hero_dir, item_dir = output / "heroes", output / "items"
        hero_dir.mkdir(parents=True)
        item_dir.mkdir()
        hero_profiles = []
        for hero in sorted(heroes, key=lambda h: h["hero_id"]):
            profile = build_hero_profile(hero, shown_doc, evaluation, terms, active_names)
            page = render_markdown(profile).splitlines()
            relations = hero_relations(hero, graph, active_names)
            profile = {
                **{k: v for k, v in profile.items() if k not in ("countered_by", "can_counter")},
                "candidate_relations": relations,
            }
            hero_profiles.append(profile)
            (hero_dir / f"hero-{hero['hero_id']}.md").write_text(
                render_hero_relations(page, relations), encoding="utf-8"
            )
        item_subjects = sorted(
            {row["subject"] for row in doc["rows"] if row["decision"] == "accept"}
            & set(active_names)
        )
        item_profiles = []
        subject_names = {
            entry["subject"]: f"{entry['hero_zh']}·{entry['name_zh']}"
            if entry.get("hero_zh")
            else entry["name_zh"]
            for rule in graph["rules"]
            for side in ("sources", "targets")
            for entry in rule[side]
        }
        for subject in item_subjects:
            profile = build_item_profile(
                subject, active_names[subject], status[subject], shown_doc, graph, terms
            )
            page = render_item_markdown(profile).splitlines()
            relations = item_relations(subject, graph)
            profile = {
                **{k: v for k, v in profile.items() if k not in ("countered_by", "can_counter")},
                "candidate_relations": relations,
            }
            item_profiles.append(profile)
            (item_dir / f"{subject}.md").write_text(
                render_item_relations(page, relations, subject_names), encoding="utf-8"
            )
        mapping = load(MAPPING)
        traits = build_traits_v3(mapping, doc, heroes, rules)

        _dump(
            output / "hero-profiles.json",
            {
                "schema": "mechanics-hero-profiles/3",
                **DRAFT,
                "sources": {"facts": FACTS, "evaluation": EVALUATION, "rules": RULES},
                "profiles": hero_profiles,
            },
        )
        _dump(
            output / "item-profiles.json",
            {
                "schema": "mechanics-item-profiles/3",
                **DRAFT,
                "sources": {"facts": FACTS, "evaluation": EVALUATION, "rules": RULES},
                "profiles": item_profiles,
            },
        )
        _dump(output / "counter-graph.json", graph)
        _dump(output / "hero-traits-v3.json", traits)
        changed = sorted(name for name in INPUTS if _digest(repo / name) != before[name])
        current = _digest_all(repo, IMPLEMENTATION)
        changed += sorted(
            name for name in IMPLEMENTATION if current[name] != IMPLEMENTATION_AT_IMPORT[name]
        )
        if changed:
            raise ValueError(f"Inputs changed during the build: {changed}")
        files = sorted(path for path in output.rglob("*") if path.is_file())
        _dump(
            output / "manifest.json",
            {
                "schema": "mechanics-derived-receipt/2",
                **DRAFT,
                "patch_verified": False,
                "semantics": graph["semantics"],
                "input_sha256": before,
                "implementation_sha256": {name: _digest(repo / name) for name in IMPLEMENTATION},
                "output_sha256": {str(p.relative_to(output)): _digest(p) for p in files},
            },
        )
        return {"heroes": hero_profiles, "items": item_profiles, "graph": graph, "traits": traits}

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        result = run(args.output)
        print(len(result["heroes"]), "heroes", len(result["items"]), "items")

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    return SimpleNamespace(
        ROOT=ROOT,
        FACTS=FACTS,
        EVALUATION=EVALUATION,
        RULES=RULES,
        VOCABULARY=VOCABULARY,
        REGISTRY=REGISTRY,
        EXTRA_ABILITIES=EXTRA_ABILITIES,
        STATUS=STATUS,
        ITEM_NAMES=ITEM_NAMES,
        TRAITS_V1=TRAITS_V1,
        MAPPING=MAPPING,
        INPUTS=INPUTS,
        IMPLEMENTATION=IMPLEMENTATION,
        _digest_all=_digest_all,
        IMPLEMENTATION_AT_IMPORT=IMPLEMENTATION_AT_IMPORT,
        _dump=_dump,
        _digest=_digest,
        with_extra_abilities=with_extra_abilities,
        run=run,
    )


_derived[11] = _init_derived_v11()


def _init_derived_v12():
    from dota_items.data.mechanics_conditions import annotate_graph_conditions
    from dota_items.data.mechanics_graph import (
        build_graph,
        build_item_profile,
        node_index,
        render_item_markdown,
    )
    from dota_items.data.mechanics_graph_v2 import annotate_graph, display_doc
    from dota_items.data.mechanics_profiles import build_hero_profile, render_markdown

    DRAFT = _profiles_history.v4.DRAFT
    hero_relations = _profiles_history.v4.hero_relations
    item_relations = _profiles_history.v4.item_relations
    render_hero_relations = _profiles_history.v4.render_hero_relations
    render_item_relations = _profiles_history.v4.render_item_relations
    from dota_items.data.mechanics_rules_v8 import mark_conditional_edges
    from dota_items.data.mechanics_traits_v3 import build_traits_v3

    ROOT = Path(__file__).resolve().parents[1]
    FACTS = "knowledge/mechanics/extractions/v21/facts-v21.json"
    EVALUATION = "knowledge/mechanics/extractions/v21/rules-evaluation.json"
    RULES = "knowledge/mechanics/extractions/v21/rules-expanded.json"
    VOCABULARY = "knowledge/mechanics/vocabulary-v13.json"
    REGISTRY = "knowledge/hero-capabilities/hero-registry.json"
    EXTRA_ABILITIES = "knowledge/mechanics/extra-abilities-v1.json"
    STATUS = "knowledge/mechanics/retired-items-v2.json"
    ITEM_NAMES = "knowledge/items/sources/itemlist-schinese.json"
    TRAITS_V1 = "knowledge/hero-traits/hero-traits-v1.json"
    MAPPING = "knowledge/hero-traits/trait-mapping-v4.json"
    INPUTS = (
        FACTS,
        EVALUATION,
        RULES,
        VOCABULARY,
        REGISTRY,
        EXTRA_ABILITIES,
        STATUS,
        ITEM_NAMES,
        TRAITS_V1,
        MAPPING,
    )
    IMPLEMENTATION = (
        "src/dota_items/data/mechanics_graph.py",
        "src/dota_items/data/mechanics_graph_v2.py",
        "src/dota_items/data/mechanics_profiles.py",
        "src/dota_items/data/mechanics_profiles_history.py",
        "src/dota_items/data/mechanics_profiles_history.py",
        "src/dota_items/data/mechanics_profiles_history.py",
        "src/dota_items/data/mechanics_conditions.py",
        "src/dota_items/data/mechanics_rules_v8.py",
        "src/dota_items/data/mechanics_traits_v3.py",
        "scripts/build_mechanics_history.py",
    )

    def _digest_all(repo, names):
        return {name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in names}

    IMPLEMENTATION_AT_IMPORT = _digest_all(ROOT, IMPLEMENTATION)

    def _dump(path, value):
        path.write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    def _digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def with_extra_abilities(heroes, extra):
        """Registry heroes plus abilities listed under them, without changing the registry."""
        added = {entry["hero_id"]: entry["abilities"] for entry in extra["heroes"]}
        return [
            {**hero, "abilities": [*hero["abilities"], *added.get(hero["hero_id"], [])]}
            for hero in heroes
        ]

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        before = {name: _digest(repo / name) for name in INPUTS}
        load = lambda name: json.loads((repo / name).read_text(encoding="utf-8"))  # noqa: E731
        doc, evaluation = load(FACTS), load(EVALUATION)
        rules = load(RULES)["rules"]
        terms = {term["id"]: term for term in load(VOCABULARY)["mechanisms"]}
        heroes = with_extra_abilities(load(REGISTRY)["heroes"], load(EXTRA_ABILITIES))
        status = load(STATUS)["status"]
        names = {
            row["name"].removeprefix("item_"): row["name_loc"]
            for row in load(ITEM_NAMES)["result"]["data"]["itemabilities"]
            if row["name_loc"]
        }
        active_names = {
            subject: name
            for subject, name in names.items()
            if status.get(subject) in ("purchasable", "other_source")
        }
        graph = annotate_graph_conditions(
            mark_conditional_edges(
                annotate_graph(
                    build_graph(rules, evaluation, doc, node_index(heroes, names, status)),
                    rules,
                    doc,
                ),
                rules,
            ),
            evaluation,
        )
        shown_doc = display_doc(doc)

        hero_dir, item_dir = output / "heroes", output / "items"
        hero_dir.mkdir(parents=True)
        item_dir.mkdir()
        hero_profiles = []
        for hero in sorted(heroes, key=lambda h: h["hero_id"]):
            profile = build_hero_profile(hero, shown_doc, evaluation, terms, active_names)
            page = render_markdown(profile).splitlines()
            relations = hero_relations(hero, graph, active_names)
            profile = {
                **{k: v for k, v in profile.items() if k not in ("countered_by", "can_counter")},
                "candidate_relations": relations,
            }
            hero_profiles.append(profile)
            (hero_dir / f"hero-{hero['hero_id']}.md").write_text(
                render_hero_relations(page, relations), encoding="utf-8"
            )
        item_subjects = sorted(
            {row["subject"] for row in doc["rows"] if row["decision"] == "accept"}
            & set(active_names)
        )
        item_profiles = []
        subject_names = {
            entry["subject"]: f"{entry['hero_zh']}·{entry['name_zh']}"
            if entry.get("hero_zh")
            else entry["name_zh"]
            for rule in graph["rules"]
            for side in ("sources", "targets")
            for entry in rule[side]
        }
        for subject in item_subjects:
            profile = build_item_profile(
                subject, active_names[subject], status[subject], shown_doc, graph, terms
            )
            page = render_item_markdown(profile).splitlines()
            relations = item_relations(subject, graph)
            profile = {
                **{k: v for k, v in profile.items() if k not in ("countered_by", "can_counter")},
                "candidate_relations": relations,
            }
            item_profiles.append(profile)
            (item_dir / f"{subject}.md").write_text(
                render_item_relations(page, relations, subject_names), encoding="utf-8"
            )
        mapping = load(MAPPING)
        traits = build_traits_v3(mapping, doc, heroes, rules)

        _dump(
            output / "hero-profiles.json",
            {
                "schema": "mechanics-hero-profiles/3",
                **DRAFT,
                "sources": {"facts": FACTS, "evaluation": EVALUATION, "rules": RULES},
                "profiles": hero_profiles,
            },
        )
        _dump(
            output / "item-profiles.json",
            {
                "schema": "mechanics-item-profiles/3",
                **DRAFT,
                "sources": {"facts": FACTS, "evaluation": EVALUATION, "rules": RULES},
                "profiles": item_profiles,
            },
        )
        _dump(output / "counter-graph.json", graph)
        _dump(output / "hero-traits-v3.json", traits)
        changed = sorted(name for name in INPUTS if _digest(repo / name) != before[name])
        current = _digest_all(repo, IMPLEMENTATION)
        changed += sorted(
            name for name in IMPLEMENTATION if current[name] != IMPLEMENTATION_AT_IMPORT[name]
        )
        if changed:
            raise ValueError(f"Inputs changed during the build: {changed}")
        files = sorted(path for path in output.rglob("*") if path.is_file())
        _dump(
            output / "manifest.json",
            {
                "schema": "mechanics-derived-receipt/2",
                **DRAFT,
                "patch_verified": False,
                "semantics": graph["semantics"],
                "input_sha256": before,
                "implementation_sha256": {name: _digest(repo / name) for name in IMPLEMENTATION},
                "output_sha256": {str(p.relative_to(output)): _digest(p) for p in files},
            },
        )
        return {"heroes": hero_profiles, "items": item_profiles, "graph": graph, "traits": traits}

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        result = run(args.output)
        print(len(result["heroes"]), "heroes", len(result["items"]), "items")

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    return SimpleNamespace(
        ROOT=ROOT,
        FACTS=FACTS,
        EVALUATION=EVALUATION,
        RULES=RULES,
        VOCABULARY=VOCABULARY,
        REGISTRY=REGISTRY,
        EXTRA_ABILITIES=EXTRA_ABILITIES,
        STATUS=STATUS,
        ITEM_NAMES=ITEM_NAMES,
        TRAITS_V1=TRAITS_V1,
        MAPPING=MAPPING,
        INPUTS=INPUTS,
        IMPLEMENTATION=IMPLEMENTATION,
        _digest_all=_digest_all,
        IMPLEMENTATION_AT_IMPORT=IMPLEMENTATION_AT_IMPORT,
        _dump=_dump,
        _digest=_digest,
        with_extra_abilities=with_extra_abilities,
        run=run,
    )


_derived[12] = _init_derived_v12()


def _init_derived_v13():
    from dota_items.data.mechanics_conditions import annotate_graph_conditions
    from dota_items.data.mechanics_graph import (
        build_graph,
        build_item_profile,
        node_index,
        render_item_markdown,
    )
    from dota_items.data.mechanics_graph_v2 import annotate_graph, display_doc
    from dota_items.data.mechanics_profiles import build_hero_profile, render_markdown

    DRAFT = _profiles_history.v4.DRAFT
    hero_relations = _profiles_history.v4.hero_relations
    item_relations = _profiles_history.v4.item_relations
    render_hero_relations = _profiles_history.v4.render_hero_relations
    render_item_relations = _profiles_history.v4.render_item_relations
    from dota_items.data.mechanics_rules_v8 import mark_conditional_edges
    from dota_items.data.mechanics_traits_v3 import build_traits_v3

    ROOT = Path(__file__).resolve().parents[1]
    FACTS = "knowledge/mechanics/extractions/v22/facts-v22.json"
    EVALUATION = "knowledge/mechanics/extractions/v22/rules-evaluation.json"
    RULES = "knowledge/mechanics/extractions/v22/rules-expanded.json"
    VOCABULARY = "knowledge/mechanics/vocabulary-v13.json"
    REGISTRY = "knowledge/hero-capabilities/hero-registry.json"
    EXTRA_ABILITIES = "knowledge/mechanics/extra-abilities-v1.json"
    STATUS = "knowledge/mechanics/retired-items-v2.json"
    ITEM_NAMES = "knowledge/items/sources/itemlist-schinese.json"
    TRAITS_V1 = "knowledge/hero-traits/hero-traits-v1.json"
    MAPPING = "knowledge/hero-traits/trait-mapping-v4.json"
    INPUTS = (
        FACTS,
        EVALUATION,
        RULES,
        VOCABULARY,
        REGISTRY,
        EXTRA_ABILITIES,
        STATUS,
        ITEM_NAMES,
        TRAITS_V1,
        MAPPING,
    )
    IMPLEMENTATION = (
        "src/dota_items/data/mechanics_graph.py",
        "src/dota_items/data/mechanics_graph_v2.py",
        "src/dota_items/data/mechanics_profiles.py",
        "src/dota_items/data/mechanics_profiles_history.py",
        "src/dota_items/data/mechanics_profiles_history.py",
        "src/dota_items/data/mechanics_profiles_history.py",
        "src/dota_items/data/mechanics_conditions.py",
        "src/dota_items/data/mechanics_rules_v8.py",
        "src/dota_items/data/mechanics_traits_v3.py",
        "scripts/build_mechanics_history.py",
    )

    def _digest_all(repo, names):
        return {name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in names}

    IMPLEMENTATION_AT_IMPORT = _digest_all(ROOT, IMPLEMENTATION)

    def _dump(path, value):
        path.write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    def _digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def with_extra_abilities(heroes, extra):
        """Registry heroes plus abilities listed under them, without changing the registry."""
        added = {entry["hero_id"]: entry["abilities"] for entry in extra["heroes"]}
        return [
            {**hero, "abilities": [*hero["abilities"], *added.get(hero["hero_id"], [])]}
            for hero in heroes
        ]

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        before = {name: _digest(repo / name) for name in INPUTS}
        load = lambda name: json.loads((repo / name).read_text(encoding="utf-8"))  # noqa: E731
        doc, evaluation = load(FACTS), load(EVALUATION)
        rules = load(RULES)["rules"]
        terms = {term["id"]: term for term in load(VOCABULARY)["mechanisms"]}
        heroes = with_extra_abilities(load(REGISTRY)["heroes"], load(EXTRA_ABILITIES))
        status = load(STATUS)["status"]
        names = {
            row["name"].removeprefix("item_"): row["name_loc"]
            for row in load(ITEM_NAMES)["result"]["data"]["itemabilities"]
            if row["name_loc"]
        }
        active_names = {
            subject: name
            for subject, name in names.items()
            if status.get(subject) in ("purchasable", "other_source")
        }
        graph = annotate_graph_conditions(
            mark_conditional_edges(
                annotate_graph(
                    build_graph(rules, evaluation, doc, node_index(heroes, names, status)),
                    rules,
                    doc,
                ),
                rules,
            ),
            evaluation,
        )
        shown_doc = display_doc(doc)

        hero_dir, item_dir = output / "heroes", output / "items"
        hero_dir.mkdir(parents=True)
        item_dir.mkdir()
        hero_profiles = []
        for hero in sorted(heroes, key=lambda h: h["hero_id"]):
            profile = build_hero_profile(hero, shown_doc, evaluation, terms, active_names)
            page = render_markdown(profile).splitlines()
            relations = hero_relations(hero, graph, active_names)
            profile = {
                **{k: v for k, v in profile.items() if k not in ("countered_by", "can_counter")},
                "candidate_relations": relations,
            }
            hero_profiles.append(profile)
            (hero_dir / f"hero-{hero['hero_id']}.md").write_text(
                render_hero_relations(page, relations), encoding="utf-8"
            )
        item_subjects = sorted(
            {row["subject"] for row in doc["rows"] if row["decision"] == "accept"}
            & set(active_names)
        )
        item_profiles = []
        subject_names = {
            entry["subject"]: f"{entry['hero_zh']}·{entry['name_zh']}"
            if entry.get("hero_zh")
            else entry["name_zh"]
            for rule in graph["rules"]
            for side in ("sources", "targets")
            for entry in rule[side]
        }
        for subject in item_subjects:
            profile = build_item_profile(
                subject, active_names[subject], status[subject], shown_doc, graph, terms
            )
            page = render_item_markdown(profile).splitlines()
            relations = item_relations(subject, graph)
            profile = {
                **{k: v for k, v in profile.items() if k not in ("countered_by", "can_counter")},
                "candidate_relations": relations,
            }
            item_profiles.append(profile)
            (item_dir / f"{subject}.md").write_text(
                render_item_relations(page, relations, subject_names), encoding="utf-8"
            )
        mapping = load(MAPPING)
        traits = build_traits_v3(mapping, doc, heroes, rules)

        _dump(
            output / "hero-profiles.json",
            {
                "schema": "mechanics-hero-profiles/3",
                **DRAFT,
                "sources": {"facts": FACTS, "evaluation": EVALUATION, "rules": RULES},
                "profiles": hero_profiles,
            },
        )
        _dump(
            output / "item-profiles.json",
            {
                "schema": "mechanics-item-profiles/3",
                **DRAFT,
                "sources": {"facts": FACTS, "evaluation": EVALUATION, "rules": RULES},
                "profiles": item_profiles,
            },
        )
        _dump(output / "counter-graph.json", graph)
        _dump(output / "hero-traits-v3.json", traits)
        changed = sorted(name for name in INPUTS if _digest(repo / name) != before[name])
        current = _digest_all(repo, IMPLEMENTATION)
        changed += sorted(
            name for name in IMPLEMENTATION if current[name] != IMPLEMENTATION_AT_IMPORT[name]
        )
        if changed:
            raise ValueError(f"Inputs changed during the build: {changed}")
        files = sorted(path for path in output.rglob("*") if path.is_file())
        _dump(
            output / "manifest.json",
            {
                "schema": "mechanics-derived-receipt/2",
                **DRAFT,
                "patch_verified": False,
                "semantics": graph["semantics"],
                "input_sha256": before,
                "implementation_sha256": {name: _digest(repo / name) for name in IMPLEMENTATION},
                "output_sha256": {str(p.relative_to(output)): _digest(p) for p in files},
            },
        )
        return {"heroes": hero_profiles, "items": item_profiles, "graph": graph, "traits": traits}

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        result = run(args.output)
        print(len(result["heroes"]), "heroes", len(result["items"]), "items")

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    return SimpleNamespace(
        ROOT=ROOT,
        FACTS=FACTS,
        EVALUATION=EVALUATION,
        RULES=RULES,
        VOCABULARY=VOCABULARY,
        REGISTRY=REGISTRY,
        EXTRA_ABILITIES=EXTRA_ABILITIES,
        STATUS=STATUS,
        ITEM_NAMES=ITEM_NAMES,
        TRAITS_V1=TRAITS_V1,
        MAPPING=MAPPING,
        INPUTS=INPUTS,
        IMPLEMENTATION=IMPLEMENTATION,
        _digest_all=_digest_all,
        IMPLEMENTATION_AT_IMPORT=IMPLEMENTATION_AT_IMPORT,
        _dump=_dump,
        _digest=_digest,
        with_extra_abilities=with_extra_abilities,
        run=run,
    )


_derived[13] = _init_derived_v13()


def _init_derived_v14():
    from dota_items.data.mechanics_conditions import annotate_graph_conditions
    from dota_items.data.mechanics_graph import (
        build_graph,
        build_item_profile,
        node_index,
        render_item_markdown,
    )
    from dota_items.data.mechanics_graph_v2 import annotate_graph, display_doc
    from dota_items.data.mechanics_profiles import build_hero_profile, render_markdown

    DRAFT = _profiles_history.v4.DRAFT
    hero_relations = _profiles_history.v4.hero_relations
    item_relations = _profiles_history.v4.item_relations
    render_hero_relations = _profiles_history.v4.render_hero_relations
    render_item_relations = _profiles_history.v4.render_item_relations
    from dota_items.data.mechanics_rules_v8 import mark_conditional_edges
    from dota_items.data.mechanics_traits_v3 import build_traits_v3

    ROOT = Path(__file__).resolve().parents[1]
    FACTS = "knowledge/mechanics/extractions/v23/facts-v23.json"
    EVALUATION = "knowledge/mechanics/extractions/v23/rules-evaluation.json"
    RULES = "knowledge/mechanics/extractions/v23/rules-expanded.json"
    VOCABULARY = "knowledge/mechanics/vocabulary-v13.json"
    REGISTRY = "knowledge/hero-capabilities/hero-registry.json"
    EXTRA_ABILITIES = "knowledge/mechanics/extra-abilities-v1.json"
    STATUS = "knowledge/mechanics/retired-items-v2.json"
    ITEM_NAMES = "knowledge/items/sources/itemlist-schinese.json"
    TRAITS_V1 = "knowledge/hero-traits/hero-traits-v1.json"
    MAPPING = "knowledge/hero-traits/trait-mapping-v5.json"
    INPUTS = (
        FACTS,
        EVALUATION,
        RULES,
        VOCABULARY,
        REGISTRY,
        EXTRA_ABILITIES,
        STATUS,
        ITEM_NAMES,
        TRAITS_V1,
        MAPPING,
    )
    IMPLEMENTATION = (
        "src/dota_items/data/mechanics_graph.py",
        "src/dota_items/data/mechanics_graph_v2.py",
        "src/dota_items/data/mechanics_profiles.py",
        "src/dota_items/data/mechanics_profiles_history.py",
        "src/dota_items/data/mechanics_profiles_history.py",
        "src/dota_items/data/mechanics_profiles_history.py",
        "src/dota_items/data/mechanics_conditions.py",
        "src/dota_items/data/mechanics_rules_v8.py",
        "src/dota_items/data/mechanics_traits_v3.py",
        "scripts/build_mechanics_history.py",
    )

    def _digest_all(repo, names):
        return {name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in names}

    IMPLEMENTATION_AT_IMPORT = _digest_all(ROOT, IMPLEMENTATION)

    def _dump(path, value):
        path.write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    def _digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def with_extra_abilities(heroes, extra):
        """Registry heroes plus abilities listed under them, without changing the registry."""
        added = {entry["hero_id"]: entry["abilities"] for entry in extra["heroes"]}
        return [
            {**hero, "abilities": [*hero["abilities"], *added.get(hero["hero_id"], [])]}
            for hero in heroes
        ]

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        before = {name: _digest(repo / name) for name in INPUTS}
        load = lambda name: json.loads((repo / name).read_text(encoding="utf-8"))  # noqa: E731
        doc, evaluation = load(FACTS), load(EVALUATION)
        rules = load(RULES)["rules"]
        terms = {term["id"]: term for term in load(VOCABULARY)["mechanisms"]}
        heroes = with_extra_abilities(load(REGISTRY)["heroes"], load(EXTRA_ABILITIES))
        status = load(STATUS)["status"]
        names = {
            row["name"].removeprefix("item_"): row["name_loc"]
            for row in load(ITEM_NAMES)["result"]["data"]["itemabilities"]
            if row["name_loc"]
        }
        active_names = {
            subject: name
            for subject, name in names.items()
            if status.get(subject) in ("purchasable", "other_source")
        }
        graph = annotate_graph_conditions(
            mark_conditional_edges(
                annotate_graph(
                    build_graph(rules, evaluation, doc, node_index(heroes, names, status)),
                    rules,
                    doc,
                ),
                rules,
            ),
            evaluation,
        )
        shown_doc = display_doc(doc)

        hero_dir, item_dir = output / "heroes", output / "items"
        hero_dir.mkdir(parents=True)
        item_dir.mkdir()
        hero_profiles = []
        for hero in sorted(heroes, key=lambda h: h["hero_id"]):
            profile = build_hero_profile(hero, shown_doc, evaluation, terms, active_names)
            page = render_markdown(profile).splitlines()
            relations = hero_relations(hero, graph, active_names)
            profile = {
                **{k: v for k, v in profile.items() if k not in ("countered_by", "can_counter")},
                "candidate_relations": relations,
            }
            hero_profiles.append(profile)
            (hero_dir / f"hero-{hero['hero_id']}.md").write_text(
                render_hero_relations(page, relations), encoding="utf-8"
            )
        item_subjects = sorted(
            {row["subject"] for row in doc["rows"] if row["decision"] == "accept"}
            & set(active_names)
        )
        item_profiles = []
        subject_names = {
            entry["subject"]: f"{entry['hero_zh']}·{entry['name_zh']}"
            if entry.get("hero_zh")
            else entry["name_zh"]
            for rule in graph["rules"]
            for side in ("sources", "targets")
            for entry in rule[side]
        }
        for subject in item_subjects:
            profile = build_item_profile(
                subject, active_names[subject], status[subject], shown_doc, graph, terms
            )
            page = render_item_markdown(profile).splitlines()
            relations = item_relations(subject, graph)
            profile = {
                **{k: v for k, v in profile.items() if k not in ("countered_by", "can_counter")},
                "candidate_relations": relations,
            }
            item_profiles.append(profile)
            (item_dir / f"{subject}.md").write_text(
                render_item_relations(page, relations, subject_names), encoding="utf-8"
            )
        mapping = load(MAPPING)
        traits = build_traits_v3(mapping, doc, heroes, rules)

        _dump(
            output / "hero-profiles.json",
            {
                "schema": "mechanics-hero-profiles/3",
                **DRAFT,
                "sources": {"facts": FACTS, "evaluation": EVALUATION, "rules": RULES},
                "profiles": hero_profiles,
            },
        )
        _dump(
            output / "item-profiles.json",
            {
                "schema": "mechanics-item-profiles/3",
                **DRAFT,
                "sources": {"facts": FACTS, "evaluation": EVALUATION, "rules": RULES},
                "profiles": item_profiles,
            },
        )
        _dump(output / "counter-graph.json", graph)
        _dump(output / "hero-traits-v3.json", traits)
        changed = sorted(name for name in INPUTS if _digest(repo / name) != before[name])
        current = _digest_all(repo, IMPLEMENTATION)
        changed += sorted(
            name for name in IMPLEMENTATION if current[name] != IMPLEMENTATION_AT_IMPORT[name]
        )
        if changed:
            raise ValueError(f"Inputs changed during the build: {changed}")
        files = sorted(path for path in output.rglob("*") if path.is_file())
        _dump(
            output / "manifest.json",
            {
                "schema": "mechanics-derived-receipt/2",
                **DRAFT,
                "patch_verified": False,
                "semantics": graph["semantics"],
                "input_sha256": before,
                "implementation_sha256": {name: _digest(repo / name) for name in IMPLEMENTATION},
                "output_sha256": {str(p.relative_to(output)): _digest(p) for p in files},
            },
        )
        return {"heroes": hero_profiles, "items": item_profiles, "graph": graph, "traits": traits}

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        result = run(args.output)
        print(len(result["heroes"]), "heroes", len(result["items"]), "items")

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    return SimpleNamespace(
        ROOT=ROOT,
        FACTS=FACTS,
        EVALUATION=EVALUATION,
        RULES=RULES,
        VOCABULARY=VOCABULARY,
        REGISTRY=REGISTRY,
        EXTRA_ABILITIES=EXTRA_ABILITIES,
        STATUS=STATUS,
        ITEM_NAMES=ITEM_NAMES,
        TRAITS_V1=TRAITS_V1,
        MAPPING=MAPPING,
        INPUTS=INPUTS,
        IMPLEMENTATION=IMPLEMENTATION,
        _digest_all=_digest_all,
        IMPLEMENTATION_AT_IMPORT=IMPLEMENTATION_AT_IMPORT,
        _dump=_dump,
        _digest=_digest,
        with_extra_abilities=with_extra_abilities,
        run=run,
    )


_derived[14] = _init_derived_v14()


def _init_derived_v15():
    from dota_items.data.mechanics_conditions import annotate_graph_conditions
    from dota_items.data.mechanics_graph import (
        build_graph,
        build_item_profile,
        node_index,
        render_item_markdown,
    )
    from dota_items.data.mechanics_graph_v2 import annotate_graph, display_doc
    from dota_items.data.mechanics_profiles import build_hero_profile, render_markdown

    DRAFT = _profiles_history.v4.DRAFT
    hero_relations = _profiles_history.v4.hero_relations
    item_relations = _profiles_history.v4.item_relations
    render_hero_relations = _profiles_history.v4.render_hero_relations
    render_item_relations = _profiles_history.v4.render_item_relations
    from dota_items.data.mechanics_rules_v8 import mark_conditional_edges
    from dota_items.data.mechanics_traits_v3 import build_traits_v3

    ROOT = Path(__file__).resolve().parents[1]
    FACTS = "knowledge/mechanics/extractions/v24/facts-v24.json"
    EVALUATION = "knowledge/mechanics/extractions/v24/rules-evaluation.json"
    RULES = "knowledge/mechanics/extractions/v24/rules-expanded.json"
    VOCABULARY = "knowledge/mechanics/vocabulary-v13.json"
    REGISTRY = "knowledge/hero-capabilities/hero-registry.json"
    EXTRA_ABILITIES = "knowledge/mechanics/extra-abilities-v1.json"
    STATUS = "knowledge/mechanics/retired-items-v2.json"
    ITEM_NAMES = "knowledge/items/sources/itemlist-schinese.json"
    TRAITS_V1 = "knowledge/hero-traits/hero-traits-v1.json"
    MAPPING = "knowledge/hero-traits/trait-mapping-v5.json"
    INPUTS = (
        FACTS,
        EVALUATION,
        RULES,
        VOCABULARY,
        REGISTRY,
        EXTRA_ABILITIES,
        STATUS,
        ITEM_NAMES,
        TRAITS_V1,
        MAPPING,
    )
    IMPLEMENTATION = (
        "src/dota_items/data/mechanics_graph.py",
        "src/dota_items/data/mechanics_graph_v2.py",
        "src/dota_items/data/mechanics_profiles.py",
        "src/dota_items/data/mechanics_profiles_history.py",
        "src/dota_items/data/mechanics_profiles_history.py",
        "src/dota_items/data/mechanics_profiles_history.py",
        "src/dota_items/data/mechanics_conditions.py",
        "src/dota_items/data/mechanics_rules_v8.py",
        "src/dota_items/data/mechanics_traits_v3.py",
        "scripts/build_mechanics_history.py",
    )

    def _digest_all(repo, names):
        return {name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in names}

    IMPLEMENTATION_AT_IMPORT = _digest_all(ROOT, IMPLEMENTATION)

    def _dump(path, value):
        path.write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    def _digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def with_extra_abilities(heroes, extra):
        """Registry heroes plus abilities listed under them, without changing the registry."""
        added = {entry["hero_id"]: entry["abilities"] for entry in extra["heroes"]}
        return [
            {**hero, "abilities": [*hero["abilities"], *added.get(hero["hero_id"], [])]}
            for hero in heroes
        ]

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        before = {name: _digest(repo / name) for name in INPUTS}
        load = lambda name: json.loads((repo / name).read_text(encoding="utf-8"))  # noqa: E731
        doc, evaluation = load(FACTS), load(EVALUATION)
        rules = load(RULES)["rules"]
        terms = {term["id"]: term for term in load(VOCABULARY)["mechanisms"]}
        heroes = with_extra_abilities(load(REGISTRY)["heroes"], load(EXTRA_ABILITIES))
        status = load(STATUS)["status"]
        names = {
            row["name"].removeprefix("item_"): row["name_loc"]
            for row in load(ITEM_NAMES)["result"]["data"]["itemabilities"]
            if row["name_loc"]
        }
        active_names = {
            subject: name
            for subject, name in names.items()
            if status.get(subject) in ("purchasable", "other_source")
        }
        graph = annotate_graph_conditions(
            mark_conditional_edges(
                annotate_graph(
                    build_graph(rules, evaluation, doc, node_index(heroes, names, status)),
                    rules,
                    doc,
                ),
                rules,
            ),
            evaluation,
        )
        shown_doc = display_doc(doc)

        hero_dir, item_dir = output / "heroes", output / "items"
        hero_dir.mkdir(parents=True)
        item_dir.mkdir()
        hero_profiles = []
        for hero in sorted(heroes, key=lambda h: h["hero_id"]):
            profile = build_hero_profile(hero, shown_doc, evaluation, terms, active_names)
            page = render_markdown(profile).splitlines()
            relations = hero_relations(hero, graph, active_names)
            profile = {
                **{k: v for k, v in profile.items() if k not in ("countered_by", "can_counter")},
                "candidate_relations": relations,
            }
            hero_profiles.append(profile)
            (hero_dir / f"hero-{hero['hero_id']}.md").write_text(
                render_hero_relations(page, relations), encoding="utf-8"
            )
        item_subjects = sorted(
            {row["subject"] for row in doc["rows"] if row["decision"] == "accept"}
            & set(active_names)
        )
        item_profiles = []
        subject_names = {
            entry["subject"]: f"{entry['hero_zh']}·{entry['name_zh']}"
            if entry.get("hero_zh")
            else entry["name_zh"]
            for rule in graph["rules"]
            for side in ("sources", "targets")
            for entry in rule[side]
        }
        for subject in item_subjects:
            profile = build_item_profile(
                subject, active_names[subject], status[subject], shown_doc, graph, terms
            )
            page = render_item_markdown(profile).splitlines()
            relations = item_relations(subject, graph)
            profile = {
                **{k: v for k, v in profile.items() if k not in ("countered_by", "can_counter")},
                "candidate_relations": relations,
            }
            item_profiles.append(profile)
            (item_dir / f"{subject}.md").write_text(
                render_item_relations(page, relations, subject_names), encoding="utf-8"
            )
        mapping = load(MAPPING)
        traits = build_traits_v3(mapping, doc, heroes, rules)

        _dump(
            output / "hero-profiles.json",
            {
                "schema": "mechanics-hero-profiles/3",
                **DRAFT,
                "sources": {"facts": FACTS, "evaluation": EVALUATION, "rules": RULES},
                "profiles": hero_profiles,
            },
        )
        _dump(
            output / "item-profiles.json",
            {
                "schema": "mechanics-item-profiles/3",
                **DRAFT,
                "sources": {"facts": FACTS, "evaluation": EVALUATION, "rules": RULES},
                "profiles": item_profiles,
            },
        )
        _dump(output / "counter-graph.json", graph)
        _dump(output / "hero-traits-v3.json", traits)
        changed = sorted(name for name in INPUTS if _digest(repo / name) != before[name])
        current = _digest_all(repo, IMPLEMENTATION)
        changed += sorted(
            name for name in IMPLEMENTATION if current[name] != IMPLEMENTATION_AT_IMPORT[name]
        )
        if changed:
            raise ValueError(f"Inputs changed during the build: {changed}")
        files = sorted(path for path in output.rglob("*") if path.is_file())
        _dump(
            output / "manifest.json",
            {
                "schema": "mechanics-derived-receipt/2",
                **DRAFT,
                "patch_verified": False,
                "semantics": graph["semantics"],
                "input_sha256": before,
                "implementation_sha256": {name: _digest(repo / name) for name in IMPLEMENTATION},
                "output_sha256": {str(p.relative_to(output)): _digest(p) for p in files},
            },
        )
        return {"heroes": hero_profiles, "items": item_profiles, "graph": graph, "traits": traits}

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        result = run(args.output)
        print(len(result["heroes"]), "heroes", len(result["items"]), "items")

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    return SimpleNamespace(
        ROOT=ROOT,
        FACTS=FACTS,
        EVALUATION=EVALUATION,
        RULES=RULES,
        VOCABULARY=VOCABULARY,
        REGISTRY=REGISTRY,
        EXTRA_ABILITIES=EXTRA_ABILITIES,
        STATUS=STATUS,
        ITEM_NAMES=ITEM_NAMES,
        TRAITS_V1=TRAITS_V1,
        MAPPING=MAPPING,
        INPUTS=INPUTS,
        IMPLEMENTATION=IMPLEMENTATION,
        _digest_all=_digest_all,
        IMPLEMENTATION_AT_IMPORT=IMPLEMENTATION_AT_IMPORT,
        _dump=_dump,
        _digest=_digest,
        with_extra_abilities=with_extra_abilities,
        run=run,
    )


_derived[15] = _init_derived_v15()


def _init_derived_v16():
    from dota_items.data.mechanics_conditions import annotate_graph_conditions
    from dota_items.data.mechanics_graph import (
        build_graph,
        build_item_profile,
        node_index,
        render_item_markdown,
    )
    from dota_items.data.mechanics_graph_v2 import annotate_graph, display_doc
    from dota_items.data.mechanics_profiles import build_hero_profile, render_markdown

    DRAFT = _profiles_history.v4.DRAFT
    hero_relations = _profiles_history.v4.hero_relations
    item_relations = _profiles_history.v4.item_relations
    render_hero_relations = _profiles_history.v4.render_hero_relations
    render_item_relations = _profiles_history.v4.render_item_relations
    from dota_items.data.mechanics_rules_v8 import mark_conditional_edges
    from dota_items.data.mechanics_traits_v4 import build_traits_v4

    ROOT = Path(__file__).resolve().parents[1]
    FACTS = "knowledge/mechanics/extractions/v25/facts-v25.json"
    EVALUATION = "knowledge/mechanics/extractions/v25/rules-evaluation.json"
    RULES = "knowledge/mechanics/extractions/v25/rules-expanded.json"
    VOCABULARY = "knowledge/mechanics/vocabulary-v14.json"
    REGISTRY = "knowledge/hero-capabilities/hero-registry.json"
    EXTRA_ABILITIES = "knowledge/mechanics/extra-abilities-v1.json"
    STATUS = "knowledge/mechanics/retired-items-v2.json"
    ITEM_NAMES = "knowledge/items/sources/itemlist-schinese.json"
    TRAITS_V1 = "knowledge/hero-traits/hero-traits-v1.json"
    MAPPING = "knowledge/hero-traits/trait-mapping-v6.json"
    INPUTS = (
        FACTS,
        EVALUATION,
        RULES,
        VOCABULARY,
        REGISTRY,
        EXTRA_ABILITIES,
        STATUS,
        ITEM_NAMES,
        TRAITS_V1,
        MAPPING,
    )
    IMPLEMENTATION = (
        "src/dota_items/data/mechanics_graph.py",
        "src/dota_items/data/mechanics_graph_v2.py",
        "src/dota_items/data/mechanics_profiles.py",
        "src/dota_items/data/mechanics_profiles_history.py",
        "src/dota_items/data/mechanics_profiles_history.py",
        "src/dota_items/data/mechanics_profiles_history.py",
        "src/dota_items/data/mechanics_conditions.py",
        "src/dota_items/data/mechanics_rules_v8.py",
        "src/dota_items/data/mechanics_traits_v3.py",
        "src/dota_items/data/mechanics_traits_v4.py",
        "scripts/build_mechanics_history.py",
    )

    def _digest_all(repo, names):
        return {name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in names}

    IMPLEMENTATION_AT_IMPORT = _digest_all(ROOT, IMPLEMENTATION)

    def _dump(path, value):
        path.write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    def _digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def with_extra_abilities(heroes, extra):
        """Registry heroes plus abilities listed under them, without changing the registry."""
        added = {entry["hero_id"]: entry["abilities"] for entry in extra["heroes"]}
        return [
            {**hero, "abilities": [*hero["abilities"], *added.get(hero["hero_id"], [])]}
            for hero in heroes
        ]

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        before = {name: _digest(repo / name) for name in INPUTS}
        load = lambda name: json.loads((repo / name).read_text(encoding="utf-8"))  # noqa: E731
        doc, evaluation = load(FACTS), load(EVALUATION)
        rules = load(RULES)["rules"]
        terms = {term["id"]: term for term in load(VOCABULARY)["mechanisms"]}
        heroes = with_extra_abilities(load(REGISTRY)["heroes"], load(EXTRA_ABILITIES))
        status = load(STATUS)["status"]
        names = {
            row["name"].removeprefix("item_"): row["name_loc"]
            for row in load(ITEM_NAMES)["result"]["data"]["itemabilities"]
            if row["name_loc"]
        }
        active_names = {
            subject: name
            for subject, name in names.items()
            if status.get(subject) in ("purchasable", "other_source")
        }
        graph = annotate_graph_conditions(
            mark_conditional_edges(
                annotate_graph(
                    build_graph(rules, evaluation, doc, node_index(heroes, names, status)),
                    rules,
                    doc,
                ),
                rules,
            ),
            evaluation,
        )
        shown_doc = display_doc(doc)

        hero_dir, item_dir = output / "heroes", output / "items"
        hero_dir.mkdir(parents=True)
        item_dir.mkdir()
        hero_profiles = []
        for hero in sorted(heroes, key=lambda h: h["hero_id"]):
            profile = build_hero_profile(hero, shown_doc, evaluation, terms, active_names)
            page = render_markdown(profile).splitlines()
            relations = hero_relations(hero, graph, active_names)
            profile = {
                **{k: v for k, v in profile.items() if k not in ("countered_by", "can_counter")},
                "candidate_relations": relations,
            }
            hero_profiles.append(profile)
            (hero_dir / f"hero-{hero['hero_id']}.md").write_text(
                render_hero_relations(page, relations), encoding="utf-8"
            )
        item_subjects = sorted(
            {row["subject"] for row in doc["rows"] if row["decision"] == "accept"}
            & set(active_names)
        )
        item_profiles = []
        subject_names = {
            entry["subject"]: f"{entry['hero_zh']}·{entry['name_zh']}"
            if entry.get("hero_zh")
            else entry["name_zh"]
            for rule in graph["rules"]
            for side in ("sources", "targets")
            for entry in rule[side]
        }
        for subject in item_subjects:
            profile = build_item_profile(
                subject, active_names[subject], status[subject], shown_doc, graph, terms
            )
            page = render_item_markdown(profile).splitlines()
            relations = item_relations(subject, graph)
            profile = {
                **{k: v for k, v in profile.items() if k not in ("countered_by", "can_counter")},
                "candidate_relations": relations,
            }
            item_profiles.append(profile)
            (item_dir / f"{subject}.md").write_text(
                render_item_relations(page, relations, subject_names), encoding="utf-8"
            )
        mapping = load(MAPPING)
        traits = build_traits_v4(mapping, doc, heroes, rules)

        _dump(
            output / "hero-profiles.json",
            {
                "schema": "mechanics-hero-profiles/3",
                **DRAFT,
                "sources": {"facts": FACTS, "evaluation": EVALUATION, "rules": RULES},
                "profiles": hero_profiles,
            },
        )
        _dump(
            output / "item-profiles.json",
            {
                "schema": "mechanics-item-profiles/3",
                **DRAFT,
                "sources": {"facts": FACTS, "evaluation": EVALUATION, "rules": RULES},
                "profiles": item_profiles,
            },
        )
        _dump(output / "counter-graph.json", graph)
        _dump(output / "hero-traits-v3.json", traits)
        changed = sorted(name for name in INPUTS if _digest(repo / name) != before[name])
        current = _digest_all(repo, IMPLEMENTATION)
        changed += sorted(
            name for name in IMPLEMENTATION if current[name] != IMPLEMENTATION_AT_IMPORT[name]
        )
        if changed:
            raise ValueError(f"Inputs changed during the build: {changed}")
        files = sorted(path for path in output.rglob("*") if path.is_file())
        _dump(
            output / "manifest.json",
            {
                "schema": "mechanics-derived-receipt/2",
                **DRAFT,
                "patch_verified": False,
                "semantics": graph["semantics"],
                "input_sha256": before,
                "implementation_sha256": {name: _digest(repo / name) for name in IMPLEMENTATION},
                "output_sha256": {str(p.relative_to(output)): _digest(p) for p in files},
            },
        )
        return {"heroes": hero_profiles, "items": item_profiles, "graph": graph, "traits": traits}

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        result = run(args.output)
        print(len(result["heroes"]), "heroes", len(result["items"]), "items")

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    return SimpleNamespace(
        ROOT=ROOT,
        FACTS=FACTS,
        EVALUATION=EVALUATION,
        RULES=RULES,
        VOCABULARY=VOCABULARY,
        REGISTRY=REGISTRY,
        EXTRA_ABILITIES=EXTRA_ABILITIES,
        STATUS=STATUS,
        ITEM_NAMES=ITEM_NAMES,
        TRAITS_V1=TRAITS_V1,
        MAPPING=MAPPING,
        INPUTS=INPUTS,
        IMPLEMENTATION=IMPLEMENTATION,
        _digest_all=_digest_all,
        IMPLEMENTATION_AT_IMPORT=IMPLEMENTATION_AT_IMPORT,
        _dump=_dump,
        _digest=_digest,
        with_extra_abilities=with_extra_abilities,
        run=run,
    )


_derived[16] = _init_derived_v16()


def _init_derived_v17():
    from dota_items.data.mechanics_conditions import annotate_graph_conditions
    from dota_items.data.mechanics_graph import (
        build_graph,
        build_item_profile,
        node_index,
        render_item_markdown,
    )
    from dota_items.data.mechanics_graph_v2 import annotate_graph, display_doc
    from dota_items.data.mechanics_profiles import build_hero_profile

    DRAFT = _profiles_history.v4.DRAFT
    hero_relations = _profiles_history.v4.hero_relations
    item_relations = _profiles_history.v4.item_relations
    render_hero_relations = _profiles_history.v4.render_hero_relations
    render_item_relations = _profiles_history.v4.render_item_relations
    render_markdown = _profiles_history.v5.render_markdown
    from dota_items.data.mechanics_rules_v8 import mark_conditional_edges
    from dota_items.data.mechanics_traits_v4 import build_traits_v4

    ROOT = Path(__file__).resolve().parents[1]
    FACTS = "knowledge/mechanics/extractions/v26/facts-v26.json"
    EVALUATION = "knowledge/mechanics/extractions/v26/rules-evaluation.json"
    RULES = "knowledge/mechanics/extractions/v26/rules-expanded.json"
    VOCABULARY = "knowledge/mechanics/vocabulary-v15.json"
    REGISTRY = "knowledge/hero-capabilities/hero-registry.json"
    EXTRA_ABILITIES = "knowledge/mechanics/extra-abilities-v1.json"
    STATUS = "knowledge/mechanics/retired-items-v2.json"
    ITEM_NAMES = "knowledge/items/sources/itemlist-schinese.json"
    TRAITS_V1 = "knowledge/hero-traits/hero-traits-v1.json"
    MAPPING = "knowledge/hero-traits/trait-mapping-v6.json"
    INPUTS = (
        FACTS,
        EVALUATION,
        RULES,
        VOCABULARY,
        REGISTRY,
        EXTRA_ABILITIES,
        STATUS,
        ITEM_NAMES,
        TRAITS_V1,
        MAPPING,
    )
    IMPLEMENTATION = (
        "src/dota_items/data/mechanics_graph.py",
        "src/dota_items/data/mechanics_graph_v2.py",
        "src/dota_items/data/mechanics_profiles.py",
        "src/dota_items/data/mechanics_profiles_history.py",
        "src/dota_items/data/mechanics_profiles_history.py",
        "src/dota_items/data/mechanics_profiles_history.py",
        "src/dota_items/data/mechanics_conditions.py",
        "src/dota_items/data/mechanics_rules_v8.py",
        "src/dota_items/data/mechanics_traits_v3.py",
        "src/dota_items/data/mechanics_traits_v4.py",
        "src/dota_items/data/mechanics_profiles_history.py",
        "scripts/build_mechanics_history.py",
    )

    def _digest_all(repo, names):
        return {name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in names}

    IMPLEMENTATION_AT_IMPORT = _digest_all(ROOT, IMPLEMENTATION)

    def _dump(path, value):
        path.write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    def _digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def with_extra_abilities(heroes, extra):
        """Registry heroes plus abilities listed under them, without changing the registry."""
        added = {entry["hero_id"]: entry["abilities"] for entry in extra["heroes"]}
        return [
            {**hero, "abilities": [*hero["abilities"], *added.get(hero["hero_id"], [])]}
            for hero in heroes
        ]

    def run(output, repo=ROOT):
        output = Path(output)
        if output.exists():
            raise ValueError("Output already exists; choose a new directory")
        before = {name: _digest(repo / name) for name in INPUTS}
        load = lambda name: json.loads((repo / name).read_text(encoding="utf-8"))  # noqa: E731
        doc, evaluation = load(FACTS), load(EVALUATION)
        rules = load(RULES)["rules"]
        terms = {term["id"]: term for term in load(VOCABULARY)["mechanisms"]}
        heroes = with_extra_abilities(load(REGISTRY)["heroes"], load(EXTRA_ABILITIES))
        status = load(STATUS)["status"]
        names = {
            row["name"].removeprefix("item_"): row["name_loc"]
            for row in load(ITEM_NAMES)["result"]["data"]["itemabilities"]
            if row["name_loc"]
        }
        active_names = {
            subject: name
            for subject, name in names.items()
            if status.get(subject) in ("purchasable", "other_source")
        }
        graph = annotate_graph_conditions(
            mark_conditional_edges(
                annotate_graph(
                    build_graph(rules, evaluation, doc, node_index(heroes, names, status)),
                    rules,
                    doc,
                ),
                rules,
            ),
            evaluation,
        )
        shown_doc = display_doc(doc)

        hero_dir, item_dir = output / "heroes", output / "items"
        hero_dir.mkdir(parents=True)
        item_dir.mkdir()
        hero_profiles = []
        for hero in sorted(heroes, key=lambda h: h["hero_id"]):
            profile = build_hero_profile(hero, shown_doc, evaluation, terms, active_names)
            page = render_markdown(profile).splitlines()
            relations = hero_relations(hero, graph, active_names)
            profile = {
                **{k: v for k, v in profile.items() if k not in ("countered_by", "can_counter")},
                "candidate_relations": relations,
            }
            hero_profiles.append(profile)
            (hero_dir / f"hero-{hero['hero_id']}.md").write_text(
                render_hero_relations(page, relations), encoding="utf-8"
            )
        item_subjects = sorted(
            {row["subject"] for row in doc["rows"] if row["decision"] == "accept"}
            & set(active_names)
        )
        item_profiles = []
        subject_names = {
            entry["subject"]: f"{entry['hero_zh']}·{entry['name_zh']}"
            if entry.get("hero_zh")
            else entry["name_zh"]
            for rule in graph["rules"]
            for side in ("sources", "targets")
            for entry in rule[side]
        }
        for subject in item_subjects:
            profile = build_item_profile(
                subject, active_names[subject], status[subject], shown_doc, graph, terms
            )
            page = render_item_markdown(profile).splitlines()
            relations = item_relations(subject, graph)
            profile = {
                **{k: v for k, v in profile.items() if k not in ("countered_by", "can_counter")},
                "candidate_relations": relations,
            }
            item_profiles.append(profile)
            (item_dir / f"{subject}.md").write_text(
                render_item_relations(page, relations, subject_names), encoding="utf-8"
            )
        mapping = load(MAPPING)
        traits = build_traits_v4(mapping, doc, heroes, rules)

        _dump(
            output / "hero-profiles.json",
            {
                "schema": "mechanics-hero-profiles/3",
                **DRAFT,
                "sources": {"facts": FACTS, "evaluation": EVALUATION, "rules": RULES},
                "profiles": hero_profiles,
            },
        )
        _dump(
            output / "item-profiles.json",
            {
                "schema": "mechanics-item-profiles/3",
                **DRAFT,
                "sources": {"facts": FACTS, "evaluation": EVALUATION, "rules": RULES},
                "profiles": item_profiles,
            },
        )
        _dump(output / "counter-graph.json", graph)
        _dump(output / "hero-traits-v3.json", traits)
        changed = sorted(name for name in INPUTS if _digest(repo / name) != before[name])
        current = _digest_all(repo, IMPLEMENTATION)
        changed += sorted(
            name for name in IMPLEMENTATION if current[name] != IMPLEMENTATION_AT_IMPORT[name]
        )
        if changed:
            raise ValueError(f"Inputs changed during the build: {changed}")
        files = sorted(path for path in output.rglob("*") if path.is_file())
        _dump(
            output / "manifest.json",
            {
                "schema": "mechanics-derived-receipt/2",
                **DRAFT,
                "patch_verified": False,
                "semantics": graph["semantics"],
                "input_sha256": before,
                "implementation_sha256": {name: _digest(repo / name) for name in IMPLEMENTATION},
                "output_sha256": {str(p.relative_to(output)): _digest(p) for p in files},
            },
        )
        return {"heroes": hero_profiles, "items": item_profiles, "graph": graph, "traits": traits}

    def main():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", required=True, type=Path, help="New directory")
        args = parser.parse_args()
        result = run(args.output)
        print(len(result["heroes"]), "heroes", len(result["items"]), "items")

    IMPLEMENTATION = tuple(dict.fromkeys(IMPLEMENTATION))
    return SimpleNamespace(
        ROOT=ROOT,
        FACTS=FACTS,
        EVALUATION=EVALUATION,
        RULES=RULES,
        VOCABULARY=VOCABULARY,
        REGISTRY=REGISTRY,
        EXTRA_ABILITIES=EXTRA_ABILITIES,
        STATUS=STATUS,
        ITEM_NAMES=ITEM_NAMES,
        TRAITS_V1=TRAITS_V1,
        MAPPING=MAPPING,
        INPUTS=INPUTS,
        IMPLEMENTATION=IMPLEMENTATION,
        _digest_all=_digest_all,
        IMPLEMENTATION_AT_IMPORT=IMPLEMENTATION_AT_IMPORT,
        _dump=_dump,
        _digest=_digest,
        with_extra_abilities=with_extra_abilities,
        run=run,
    )


_derived[17] = _init_derived_v17()

FACTS_BUILDERS = _facts
DERIVED_BUILDERS = _derived
ROOT = _facts[4].ROOT


def facts_builder(version):
    return FACTS_BUILDERS[int(version)]


def derived_builder(version):
    return DERIVED_BUILDERS[int(version)]


def run_facts(version, output, repo=ROOT):
    return facts_builder(version).run(output, repo=repo)


def run_derived(version, output, repo=ROOT):
    return derived_builder(version).run(output, repo=repo)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="kind", required=True)
    for name, table in (("facts", FACTS_BUILDERS), ("derived", DERIVED_BUILDERS)):
        cmd = sub.add_parser(name)
        cmd.add_argument("--version", type=int, required=True, choices=sorted(table))
        cmd.add_argument("--output", type=Path, required=True, help="New directory")
    args = parser.parse_args()
    if args.kind == "facts":
        print(json.dumps(run_facts(args.version, args.output)[0]["counts"], ensure_ascii=False))
    else:
        summary = run_derived(args.version, args.output)
        print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
