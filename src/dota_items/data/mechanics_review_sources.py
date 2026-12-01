"""Complete, identity-checked source objects for fixed engineering reviews.

KeyValues paths retain duplicate-key occurrences and literal token positions.
They describe evidence, not inheritance or engine execution.
"""

import hashlib
import re
from copy import deepcopy
from pathlib import Path

from dota_items.data.mechanics_patch_continuity import canonical_sha256
from dota_items.data.mechanics_source_blocks import ability_definition_blocks, keyvalue_tokens
from dota_items.data.patch_asset_evidence import decode_json, validate_ref
from dota_items.data.patch_source_delta import json_changes
from dota_items.data.source_io import read_source_bytes


def require(value, message):
    if not value:
        raise ValueError(message)


def pointer_at(document, pointer):
    require(isinstance(pointer, str) and pointer.startswith("/"), "Invalid source pointer")
    value = document
    for token in pointer[1:].split("/"):
        require(not re.search(r"~(?![01])", token), "Invalid pointer escape")
        token = token.replace("~1", "/").replace("~0", "~")
        if isinstance(value, list):
            require(bool(re.fullmatch(r"0|[1-9][0-9]*", token)), "Invalid array selector")
            require(int(token) < len(value), "Array selector outside source")
            value = value[int(token)]
        else:
            require(isinstance(value, dict) and token in value, "Missing source member")
            value = value[token]
    return value


def kv_leaf_inventory(tokens):
    """Locate all literal leaves without collapsing duplicate keys or nesting."""
    leaves = []

    def literal(token):
        return token[1:-1] if token.startswith('"') else token

    def walk(index, parents, nested=False):
        counts = {}
        while index < len(tokens):
            key = tokens[index]
            if key == "}":
                require(nested, "Unbalanced KV closing brace")
                return index + 1
            require(key != "{" and index + 1 < len(tokens), "Incomplete KV entry")
            name, value = literal(key), tokens[index + 1]
            require(value != "}", "Missing KV value")
            counts[name] = counts.get(name, 0) + 1
            path = [*parents, {"key": name, "occurrence": counts[name]}]
            if value == "{":
                index = walk(index + 2, path, True)
            else:
                leaves.append(
                    {
                        "key_path": path,
                        "token_index": index + 1,
                        "raw_token": value,
                        "literal": literal(value),
                    }
                )
                index += 2
        require(not nested, "Unbalanced KV opening brace")
        return index

    walk(0, [])
    return leaves


def kv_literal_changes(old_tokens, new_tokens):
    old = {canonical_sha256(v["key_path"]): v for v in kv_leaf_inventory(old_tokens)}
    new = {canonical_sha256(v["key_path"]): v for v in kv_leaf_inventory(new_tokens)}
    changes = []
    for key in sorted(set(old) | set(new)):
        left, right = old.get(key), new.get(key)
        if left is not None and right is not None and left["raw_token"] == right["raw_token"]:
            continue
        changes.append(
            {
                "key_path": (left or right)["key_path"],
                "old": left,
                "new": right,
                "change": "added" if left is None else "deleted" if right is None else "replaced",
            }
        )
    return changes


def special_value_alignment(old, new):
    """Keep original indices while comparing exact unique API parameter names."""
    indexed = []
    for values in (old.get("special_values", []), new.get("special_values", [])):
        require(isinstance(values, list), "Invalid special value inventory")
        names = [v.get("name") if isinstance(v, dict) else None for v in values]
        require(
            all(isinstance(n, str) and n for n in names) and len(names) == len(set(names)),
            "Ambiguous special value names",
        )
        indexed.append({v["name"]: (i, v) for i, v in enumerate(values)})
    left, right = indexed
    result = []
    for name in sorted(set(left) | set(right)):
        old_index, old_value = left.get(name, (None, None))
        new_index, new_value = right.get(name, (None, None))
        changes = json_changes(old_value, new_value)
        if changes or old_index != new_index:
            result.append(
                {
                    "name": name,
                    "old_index": old_index,
                    "new_index": new_index,
                    "old": old_value,
                    "new": new_value,
                    "differences": changes,
                }
            )
    return result


class ReviewSources:
    """Cache only bytes whose original references are pinned and inside the repository."""

    def __init__(self, pins, repository_root):
        self.pins = pins
        self.root = Path(repository_root).resolve()
        self.cache = {}
        self.documents = {}
        self.contexts = {}
        self.definitions = {}

    def raw(self, reference):
        ref = {key: reference[key] for key in ("path", "sha256")}
        path = validate_ref(ref)
        require(path.is_relative_to(self.root), "Review source outside repository")
        pair = (ref["path"], ref["sha256"])
        if pair not in self.cache:
            raw = read_source_bytes(path)
            require(hashlib.sha256(raw).hexdigest() == ref["sha256"], "Source digest mismatch")
            self.pins.add(ref)
            self.cache[pair] = raw
        return self.cache[pair]

    def json(self, reference):
        pair = (reference["path"], reference["sha256"])
        if pair not in self.documents:
            self.documents[pair] = decode_json(self.raw(reference))
        return self.documents[pair]

    def _context(self, identifier, api_refs, script_refs):
        key = str(identifier)
        if key in self.contexts:
            return key
        objects, inventory = {}, []
        for ref in api_refs:
            phase, language = ref["phase"], ref["language"]
            value = pointer_at(self.json(ref), "/result/data/heroes/0")
            objects[(phase, language)] = value
            inventory.append(
                {
                    "source_ref": {**ref, "pointer": "/result/data/heroes/0"},
                    "complete_hero_sha256": canonical_sha256(value),
                }
            )
            inventory[-1]["source_ref"].pop("record_sha256")
        differences = [
            {"language": language, **change}
            for language in ("english", "schinese")
            for change in json_changes(objects[("old", language)], objects[("new", language)])
        ]
        tokens, scripts = {}, []
        for ref in script_refs:
            tokens[ref["phase"]] = keyvalue_tokens(self.raw(ref).decode("utf-8"))
            scripts.append(
                {
                    "source_ref": {k: ref[k] for k in ("path", "sha256", "phase")},
                    "complete_tokens_sha256": canonical_sha256(tokens[ref["phase"]]),
                }
            )
        self.contexts[key] = {
            "hero_id": identifier,
            "api_heroes": inventory,
            "api_differences": differences,
            "kv_files": scripts,
            "kv_literal_changes": kv_literal_changes(tokens["old"], tokens["new"]),
            "limits": (
                "Whole hero context includes other abilities; differences are not "
                "automatically attributed to each reviewed mechanism."
            ),
        }
        return key

    def subject(self, name, proof):
        item = proof.get("kind") == "item"
        require(proof.get("kind") in {"hero", "item"}, "Unsupported source kind")
        ids = proof.get("hero_ids")
        require(
            ids == [] if item else isinstance(ids, list) and len(ids) == 1 and type(ids[0]) is int,
            "Ambiguous source hero identity",
        )
        engine_name = "item_" + name if item else name
        pairs = {
            (p, lang)
            for p in ("old", "new")
            for lang in (("english",) if item else ("english", "schinese"))
        }
        objects, inventory, owner, identifier = {}, [], None, None
        refs = proof.get("raw_source_refs")
        require(isinstance(refs, list) and len(refs) == len(pairs), "Incomplete API inventory")
        for ref in refs:
            pair = (ref.get("phase"), ref.get("language", "english"))
            require(pair in pairs and pair not in objects, "Duplicate API phase or language")
            phase, language = pair
            date = "2026-11-19" if phase == "old" else "2026-12-01"
            expected = (
                f"knowledge/items/sources/itemdata-english-{date}/items.json"
                if item
                else (
                    f"knowledge/hero-capabilities/snapshots/{date}/sources/"
                    f"hero-{ids[0]}-{language}.json"
                )
            )
            require(ref["path"] == str(self.root / expected), "API source identity mismatch")
            document = self.json(ref)
            if not item:
                heroes = pointer_at(document, "/result/data/heroes")
                require(isinstance(heroes, list) and len(heroes) == 1, "Ambiguous hero container")
                hero = heroes[0]
                require(type(hero.get("id")) is int and hero["id"] == ids[0], "Wrong hero identity")
                require(owner is None or owner == hero.get("name"), "Hero owner changed")
                owner = hero.get("name")
                require(
                    isinstance(owner, str) and owner.startswith("npc_dota_hero_"),
                    "Invalid hero owner",
                )
                matches = [
                    (i, a)
                    for i, a in enumerate(hero.get("abilities", []))
                    if isinstance(a, dict) and a.get("name") == name
                ]
                require(
                    len(matches) == 1
                    and ref["pointer"] == f"/result/data/heroes/0/abilities/{matches[0][0]}",
                    "Ambiguous ability selector",
                )
            else:
                require(ref["pointer"] == "/" + name, "Item selector mismatch")
            value = pointer_at(document, ref["pointer"])
            require(
                isinstance(value, dict)
                and value.get("name") == engine_name
                and type(value.get("id")) is int
                and value.get("is_item") is item,
                "API object identity mismatch",
            )
            require(identifier is None or identifier == value["id"], "Ability ID changed")
            identifier = value["id"]
            require(canonical_sha256(value) == ref["record_sha256"], "Complete API object mismatch")
            objects[pair] = value
            inventory.append(
                {"source_ref": deepcopy(ref), "complete_object_sha256": canonical_sha256(value)}
            )
        api_changes = [
            {"language": lang, **change}
            for lang in (("english",) if item else ("english", "schinese"))
            for change in json_changes(objects[("old", lang)], objects[("new", lang)])
        ]
        scripts = proof.get("script_source_refs")
        require(isinstance(scripts, list) and len(scripts) == 2, "Incomplete script inventory")
        blocks, kv_inventory = {}, []
        for ref in scripts:
            phase = ref.get("phase")
            require(phase in {"old", "new"} and phase not in blocks, "Duplicate KV phase")
            date = "2026-11-19" if phase == "old" else "2026-12-01"
            expected = (
                f"knowledge/game-files/snapshots/{date}-items/sources/scripts/npc/items.txt"
                if item
                else f"knowledge/game-files/snapshots/{date}/sources/scripts/npc/heroes/{owner}.txt"
            )
            require(ref["path"] == str(self.root / expected), "KV source identity mismatch")
            cache_key = (ref["path"], ref["sha256"])
            if cache_key not in self.definitions:
                self.definitions[cache_key] = ability_definition_blocks(
                    self.raw(ref).decode("utf-8")
                )
            matches = [b for b in self.definitions[cache_key] if b["name"] == engine_name]
            require(len(matches) == 1 and matches[0]["owner"] == owner, "Ambiguous KV identity")
            block = matches[0]
            require(
                canonical_sha256(block) == ref["block_sha256"], "Complete KV definition mismatch"
            )
            blocks[phase] = block
            kv_inventory.append(
                {"source_ref": deepcopy(ref), "complete_definition_sha256": canonical_sha256(block)}
            )
        kv_changes = json_changes(blocks["old"], blocks["new"])
        expected_reasons = (["raw_record_changed"] if api_changes else []) + (
            ["script_block_changed"] if kv_changes else []
        )
        require(
            proof.get("reasons") == expected_reasons
            and proof.get("source_equivalent") is (not expected_reasons),
            "Source equality or reasons mismatch",
        )
        return {
            "subject": name,
            "source_kind": proof["kind"],
            "hero_id": None if item else ids[0],
            "ability_id": identifier,
            "owner": owner,
            "api_objects": inventory,
            "kv_definitions": kv_inventory,
            "api_differences": api_changes,
            "api_special_value_alignment": [
                {"language": lang, **entry}
                for lang in (("english",) if item else ("english", "schinese"))
                for entry in special_value_alignment(objects[("old", lang)], objects[("new", lang)])
            ],
            "kv_differences": kv_changes,
            "kv_literal_changes": kv_literal_changes(
                blocks["old"]["tokens"], blocks["new"]["tokens"]
            ),
            "hero_context_key": None if item else self._context(ids[0], refs, scripts),
        }
