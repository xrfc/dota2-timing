"""Consolidated historical mechanics facts & rules modules (rules v2, facts v2-v26).

Preserves the exact logic of frozen historical modules in isolated namespaces so
historical extractions remain reproducible without 24 flat top-level files.
Pinned PRODUCER_PATHS modules (mechanics_facts_v12, mechanics_facts_v19) remain
at their original paths. Versions 13-16 receive v12 explicitly to keep imports acyclic.
"""

from types import SimpleNamespace


def _build_rules_v2():
    """MK-T3 lexical candidates, version 2 (U33-U35 and Claude round-1 findings)."""
    import re

    from dota_items.data.mechanics_rules import NEGATIVE
    from dota_items.data.mechanics_rules import PATTERNS as V1_PATTERNS

    OVERRIDES = {
        "slow": V1_PATTERNS["slow"]
        + r"|\blower\w* (?:enemy |the |their )?(?:movement|attack speed)"
        + r"|\breduc\w* (?:the )?(?:movement|attack) speed of"
        + r"|\bhave (?:their )?(?:reduced|lowered) (?:movement|attack) speed",
        "heal_reduction": (
            r"降低.{0,20}(?:治疗|恢复)|恢复.{0,6}降低|治疗削减|"
            r"(?:reduc|lower)\w* .{0,40}(?:\bheal(?:ing|s)?\b|\bregen\w*|restoration)|"
            r"(?:regen\w*|restoration|healing) (?:is |are )?reduced|"
            r"prevent\w* .{0,20}(?:regenerating|healing)(?![^.]{0,20}\bmana\b)"
        ),
        "disarm": V1_PATTERNS["disarm"]
        + r"|prevents? (?:a |the )?(?:target|unit|enemy) from attacking",
        "forced_action": V1_PATTERNS["forced_action"]
        + r"|will attack (?:the )?(?:selected|chosen) target|会攻击[^，。]{0,10}选定的目标",
        "lifesteal": V1_PATTERNS["lifesteal"]
        + r"|regain health for a percentage of (?:the )?damage"
        + r"|heal for a percentage of (?:his |her |the )?target's max(?:imum)? health",
        "summons": (
            r"召唤.{0,20}(?:守卫|单位|狼|熊|蛇|骷髅|树人|魔像|小鬼|猛禽|佣兽|勇士|弓箭手|墓碑|米波)|"
            r"\bsummon\w* .{0,40}\b(?:wards?|units?|wolf|wolves|bear|serpent|skeletons?|golem|"
            r"imps?|familiars?|eidolons?|fragments?|hawks?|treants?|warriors?|archers?|boar|"
            r"zombies?|tombstone|forged spirits?)\b|\bsummons another\b|"
            r"\bconjur\w* .{0,30}familiars?\b|"
            r"\b(?:imps?|wards?|skeletons?|zombies?|units?) (?:is|are) summoned\b|"
            r"\bsplits?\s+(?:\w+\s+)?into elements\b|分裂成元素|"
            r"\btakes? control\b|\bcontrol creeps\b|\bdominat\w*|夺取.{0,6}控制"
        ),
        "damage_return": V1_PATTERNS["damage_return"]
        + r"|counter[\s-]?attack\w*|\bcounters all attacks\b|damage back to the attacker"
        + r"|damages .{0,40}any enemy that damages it|作出反击|进行反击",
        "damage_block": V1_PATTERNS["damage_block"]
        + r"|\bdelay\w* any .{0,20}damage|\bdelayed reaction to\b"
        + r"|延迟[^，。]{0,6}(?:受到|承受)的伤害",
    }
    PATTERNS = {**V1_PATTERNS, **OVERRIDES}
    RULES = {key: re.compile(value, re.IGNORECASE) for key, value in PATTERNS.items()}

    CONTROL = {
        "stun",
        "hex",
        "silence",
        "mute",
        "disarm",
        "root",
        "sleep",
        "cyclone_banish",
    }
    STATE = re.compile(
        r"\b(?:while|when|if|whenever)\b[^,.;]{0,40}\b(?:stunned|hexed|silenced|muted|disarmed|"
        r"rooted|slept|banished|cycloned|disabled)\b|\b(?:interrupted|canceled|cancelled) if\b|"
        r"\bdodge\w*\b|(?:受到|被)(?:眩晕|沉默|妖术|飓风|睡眠|放逐|控制)[^，。]{0,8}"
        r"(?:时|作用时|状态下|会|将)|在(?:眩晕|沉默)状态下|躲避",
        re.IGNORECASE,
    )
    INTERACTION = re.compile(
        r"\b(?:hits?|affects?|works on|can (?:be cast on|target|hit|heal|shock|travel)|"
        r"triggered by|can see|seek)\b[^.]{0,30}\b(?:invisible|invulnerable|spell immune|"
        r"debuff immune|magic immune)|\breveal\w*\b|对(?:隐身|无敌|减益免疫|技能免疫)[^，。]{0,6}"
        r"(?:单位|有效|无效)|可以(?:对|治疗)[^，。]{0,10}(?:无敌|技能免疫|减益免疫)|揭示|显形",
        re.IGNORECASE,
    )
    INTERACTION_TERMS = {"invisibility", "debuff_immunity", "invulnerable_untargetable"}
    CHANNEL_MENTION = re.compile(
        r"interrupt\w* (?:\w+ )?channel|while channel|cast while channel|"
        r"打断[^，。]{0,6}持续施法|可以在持续施法",
        re.IGNORECASE,
    )
    SUBTRACT = {
        "slow": r"slow resist\w*|减速抗性|slow heal|slow-moving|\bslowly\b|slows the unicycle",
        "self_mobility": (
            r"\b(?:leaps?|jumps?|bounces?|arcs?) (?:between|to nearby|through|from target)\w*|"
            r"(?:在|于)[^，。]{0,8}之间(?:跳跃|弹跳)|跳跃至[^，。]{0,6}(?:敌|单位|目标|队友)|"
            r"teleporting or blinking will break"
        ),
        "displace_other": r"pulling points|swaps from",
        "damage_return": (
            r"considered reflected damage|immun\w* to reflected[^.]*|cannot be reflected|"
            r"reflected back to (?:her|him)"
        ),
        "critical": r"attack (?:modifier|bonus)\w*[^.]*|攻击特效",
        "bash": r"attack (?:modifier|effect)\w*[^.]*|攻击特效",
        "forced_action": r"strikes fear",
        "summons": r"summon\w* (?:her|his|its) courier",
    }
    SUBTRACT_RULES = {key: re.compile(value, re.IGNORECASE) for key, value in SUBTRACT.items()}

    def strip_names(text, names):
        for name in sorted({n for n in names if n and len(n) > 1}, key=len, reverse=True):
            text = re.sub(re.escape(name), " ", text, flags=re.IGNORECASE)
        return text

    def text_hits(text, names=()):
        """Yield (mechanism, exact sentence) candidates; matching ignores the given names."""
        for match in re.finditer(r"[^。！？.!?\n]+(?:[。！？.!?]|$)", text):
            quote = match.group().strip()
            if not quote:
                continue
            cleaned = strip_names(quote, names)
            for mid, pattern in RULES.items():
                checked = cleaned
                if mid in SUBTRACT_RULES:
                    checked = SUBTRACT_RULES[mid].sub(" ", checked)
                negation = checked
                if mid == "death_prevention":
                    negation = re.sub(r"cannot die|不会死亡|无法死亡", "", negation, flags=re.I)
                elif mid == "pierce_evasion":
                    negation = re.sub(r"cannot miss", "", negation, flags=re.I)
                if NEGATIVE.search(negation) or not pattern.search(checked):
                    continue
                if mid in CONTROL and STATE.search(checked):
                    continue
                if mid in INTERACTION_TERMS and INTERACTION.search(checked):
                    continue
                if mid == "channeled" and CHANNEL_MENTION.search(checked):
                    continue
                if mid == "evasion" and re.search(r"pierc|穿透|无视", checked, re.I):
                    continue
                if mid == "debuff_immunity" and re.search(r"pierc|穿透", checked, re.I):
                    continue
                if mid == "applies_break" and re.search(r"破坏会|break disables", checked, re.I):
                    continue
                yield mid, quote

    return SimpleNamespace(
        OVERRIDES=OVERRIDES,
        PATTERNS=PATTERNS,
        RULES=RULES,
        CONTROL=CONTROL,
        STATE=STATE,
        INTERACTION=INTERACTION,
        INTERACTION_TERMS=INTERACTION_TERMS,
        CHANNEL_MENTION=CHANNEL_MENTION,
        SUBTRACT=SUBTRACT,
        SUBTRACT_RULES=SUBTRACT_RULES,
        strip_names=strip_names,
        text_hits=text_hits,
    )


_ns_rules_v2 = _build_rules_v2()
rules_v2 = _ns_rules_v2


def _build_v2():
    """MK-T3 evidence inventory, version 2. No I/O, training or strategy inference."""
    from dota_items.data.mechanics import load_enums, load_vocabulary, unconfirmed
    from dota_items.data.mechanics_facts import (
        HEROES,
        ITEM_TEXT,
        ITEMS,
        USER_EVIDENCE,
        canonical,
        digest,
        eligible,
        escape,
        pointer,
        text_leaves,
    )

    text_hits = _ns_rules_v2.text_hits
    ENUMS = "knowledge/mechanics/enums-v1.json"
    VOCAB = "knowledge/mechanics/vocabulary-v3.json"
    INPUTS = (HEROES, ITEMS, ITEM_TEXT, ENUMS, VOCAB, USER_EVIDENCE)
    VERSION = "mechanics-extractor/2"
    # U33: Medusa's Mana Shield cannot be broken; U35: neither can Grow or Divided We Stand.
    NOT_BREAKABLE = ("medusa_mana_shield", "tiny_grow", "meepo_divided_we_stand")
    ITEM_ATTRIBUTES = {
        "status_resistance": "status_resistance",
        "slow_resistance": "slow_resistance",
        "bonus_evasion": "evasion",
        "evasion": "evasion",
        "block_damage_melee": "damage_block",
        "damage_block_melee": "damage_block",
        "barrier_block": "damage_block",
        "heal_reduction": "heal_reduction",
        "lifesteal_percent": "lifesteal",
        "spell_lifesteal": "lifesteal",
        "true_sight_range": "true_sight",
    }

    def build_facts(sources):
        """Extract all subjects with v2 rules; prose and passive flags still need review."""
        enums = load_enums(sources[ENUMS], sources[HEROES]["heroes"])
        terms = load_vocabulary(sources[VOCAB], enums)
        if unconfirmed(enums):
            raise ValueError("Enums must be confirmed before extraction")
        facts, subjects, scanned = [], [], []

        def add(
            subject, mechanism, kind, file, path, value, condition, rule, review="auto", quote=None
        ):
            if kind not in terms[mechanism]["evidence"]:
                raise ValueError(f"Evidence not allowed for {mechanism}: {kind}")
            record = {
                "subject_type": subject["subject_type"],
                "subject": subject["subject"],
                "mechanism": mechanism,
                "evidence_kind": kind,
                "pointer": {"file": file, "path": path},
                "value": value,
                "quote": canonical(value) if quote is None else quote,
                "quote_encoding": "json" if quote is None else "text",
                "condition": condition,
                "extractor": rule,
                "review": review,
                "assertion": "candidate" if review == "needs_review" else "field_observation",
                "publisher": "OpenDota dotaconstants (community)"
                if file == ITEM_TEXT
                else "User decision U28"
                if file == USER_EVIDENCE
                else "Valve via hero registry",
            }
            record["fact_id"] = "mf2-" + digest(record)[:20]
            facts.append(record)

        def prose(subject, file, path, value, condition, names):
            for leaf, text in text_leaves(value, path):
                scanned.append(
                    {
                        "subject": subject["subject"],
                        "file": file,
                        "path": leaf,
                        "condition": condition,
                    }
                )
                for mid, quote in text_hits(text, names):
                    if "official_text" in terms[mid]["evidence"]:
                        add(
                            subject,
                            mid,
                            "official_text",
                            file,
                            leaf,
                            text,
                            condition,
                            "prose2/" + mid,
                            "needs_review",
                            quote,
                        )

        for hi, hero in enumerate(sources[HEROES]["heroes"]):
            names = (hero["name_zh"], hero["name_en"])
            for ai, ability in enumerate(hero["abilities"]):
                base = f"/heroes/{hi}/abilities/{ai}"
                condition = {
                    "requires_scepter": bool(ability["granted_by_scepter"]),
                    "requires_shard": bool(ability["granted_by_shard"]),
                    "context": "base",
                }
                subject = {
                    "subject_type": "hero_ability",
                    "subject": ability["name"],
                    "name_zh": ability["name_zh"],
                    "hero": hero["npc_name"],
                    "hero_name_zh": hero["name_zh"],
                    "pointer": base,
                    "condition": condition,
                }
                subjects.append(subject)
                if ability["name"] in ("antimage_mana_break", "tidehunter_kraken_shell"):
                    quote = "可以破坏的技能有特点的比如敌法师的法力损毁，潮汐猎人的外壳这类"
                    add(
                        subject,
                        "break_sensitive",
                        "manual",
                        USER_EVIDENCE,
                        "/text",
                        sources[USER_EVIDENCE]["text"],
                        condition,
                        "user-key-passive-example/U28",
                        "needs_review",
                        quote,
                    )
                raw = ability["raw_mechanics"]
                observations = [("effect_dispellability", "dispellable")]
                damage = {1: "physical_damage", 2: "magical_damage", 4: "pure_damage"}
                if int(raw["damage"]) in damage:
                    observations.append((damage[int(raw["damage"])], "damage"))
                if int(raw["immunity"]) == 3:
                    observations.append(("pierces_debuff_immunity", "immunity"))
                for mid, field in observations:
                    add(
                        subject,
                        mid,
                        "enum:" + field,
                        HEROES,
                        base + "/raw_mechanics/" + field,
                        raw[field],
                        condition,
                        "enum/" + field,
                    )
                add(
                    subject,
                    "mana_cost",
                    "field:mana_costs",
                    HEROES,
                    base + "/mana_costs",
                    ability["mana_costs"],
                    condition,
                    "field/mana_costs",
                )
                if int(raw["behavior"]) & 2 and ability["name"] not in NOT_BREAKABLE:
                    add(
                        subject,
                        "break_sensitive",
                        "field:behavior",
                        HEROES,
                        base + "/raw_mechanics/behavior",
                        raw["behavior"],
                        condition,
                        "passive-candidate",
                        "needs_review",
                    )
                if int(raw["behavior"]) & 8 and int(raw["target_team"]) in (2, 3):
                    for field, kind in [
                        ("behavior", "field:behavior"),
                        ("target_team", "enum:target_team"),
                    ]:
                        add(
                            subject,
                            "unit_target_spell",
                            kind,
                            HEROES,
                            base + "/raw_mechanics/" + field,
                            raw[field],
                            condition,
                            "enemy-unit-target-candidate",
                            "needs_review",
                        )
                for field in ("description_zh", "description_en", "notes_zh", "notes_en"):
                    prose(subject, HEROES, base + "/" + field, ability[field], condition, names)
                for upgrade, key in (("scepter", "scepter_loc"), ("shard", "shard_loc")):
                    upgraded = {
                        **condition,
                        "requires_" + upgrade: True,
                        "context": upgrade + "_upgrade",
                    }
                    prose(
                        subject,
                        HEROES,
                        base + "/upgrade_text/" + key,
                        ability["upgrade_text"][key],
                        upgraded,
                        names,
                    )

        for name, item in sorted(sources[ITEMS]["items"].items()):
            if not eligible(item):
                continue
            subject = {
                "subject_type": "item",
                "subject": name,
                "name_zh": item["name_zh"],
                "pointer": "/items/" + escape(name),
                "inventory_status": "registry_candidate",
            }
            subjects.append(subject)
            detail = sources[ITEM_TEXT].get(name, {})
            condition = {"context": "item", "requires_scepter": False, "requires_shard": False}
            for i, ability in enumerate(detail.get("abilities", [])):
                prose(
                    subject,
                    ITEM_TEXT,
                    f"/{escape(name)}/abilities/{i}/description",
                    ability.get("description", ""),
                    {**condition, "item_ability_type": ability.get("type")},
                    (),
                )
            prose(
                subject, ITEM_TEXT, f"/{escape(name)}/notes", detail.get("notes", ""), condition, ()
            )
            for i, attr in enumerate(detail.get("attrib", [])):
                mechanism = ITEM_ATTRIBUTES.get(attr["key"])
                if mechanism:
                    add(
                        subject,
                        mechanism,
                        "item_attr:" + attr["key"],
                        ITEM_TEXT,
                        f"/{escape(name)}/attrib/{i}/value",
                        attr["value"],
                        condition,
                        "item-attribute/" + attr["key"],
                    )

        unique = {f["fact_id"]: f for f in facts}
        return {
            "schema": "mechanics-facts/2",
            "extractor_version": VERSION,
            "patch_verified": False,
            "status": "pending_semantic_review",
            "source_hashes": {name: digest(sources[name]) for name in INPUTS},
            "scope": (
                "all registry abilities incl scepter/shard; "
                "positive-cost non-neutral non-recipe items"
            ),
            "subjects": subjects,
            "scanned_texts": scanned,
            "facts": sorted(
                unique.values(), key=lambda f: (f["subject"], f["mechanism"], f["fact_id"])
            ),
        }

    def load_facts(doc, sources):
        """Strict v2 verification: sources, quotes, and an exact replay of build_facts."""
        if doc.get("schema") != "mechanics-facts/2" or doc.get("extractor_version") != VERSION:
            raise ValueError("Unsupported facts schema or extractor")
        if doc.get("patch_verified") is not False:
            raise ValueError("Patch has not been verified")
        if doc.get("source_hashes") != {name: digest(sources[name]) for name in INPUTS}:
            raise ValueError("Source hash mismatch")
        ids = set()
        for fact in doc["facts"]:
            if fact["fact_id"] in ids:
                raise ValueError("Duplicate fact")
            ids.add(fact["fact_id"])
            ref = fact["pointer"]
            if ref["file"] not in INPUTS:
                raise ValueError("Unknown source")
            value = pointer(sources[ref["file"]], ref["path"])
            if canonical(value) != canonical(fact["value"]):
                raise ValueError("Source value mismatch")
            if fact["quote_encoding"] == "text":
                if not fact["quote"] or not isinstance(value, str) or fact["quote"] not in value:
                    raise ValueError("Quote absent from source")
            elif fact["quote_encoding"] != "json" or fact["quote"] != canonical(value):
                raise ValueError("Invalid structured quote")
        if canonical(doc) != canonical(build_facts(sources)):
            raise ValueError(
                "Facts differ from versioned extraction (rules, conditions or coverage)"
            )
        return doc["facts"]

    def group_key(fact):
        """Same grouping as v1 review queues, so v1 and v2 groups line up by review_id."""
        return digest(
            [fact["subject_type"], fact["subject"], fact["mechanism"], fact["condition"]]
        )[:20]

    return SimpleNamespace(
        HEROES=HEROES,
        ENUMS=ENUMS,
        VOCAB=VOCAB,
        INPUTS=INPUTS,
        VERSION=VERSION,
        NOT_BREAKABLE=NOT_BREAKABLE,
        ITEM_ATTRIBUTES=ITEM_ATTRIBUTES,
        build_facts=build_facts,
        load_facts=load_facts,
        group_key=group_key,
    )


_ns_v2 = _build_v2()
v2 = _ns_v2


def _build_v3():
    """MK-T3 evidence inventory, version 3: v2 minus upgrade text Valve no longer applies."""
    v2 = _ns_v2
    from dota_items.data.mechanics_facts import canonical, digest

    STALE = "knowledge/mechanics/stale-upgrade-text-v1.json"
    INPUTS = v2.INPUTS + (STALE,)
    VERSION = "mechanics-extractor/3"
    VOCAB = v2.VOCAB
    group_key = v2.group_key
    UPGRADES = {
        "scepter": ("scepter_loc", "ability_has_scepter", "ability_is_granted_by_scepter"),
        "shard": ("shard_loc", "ability_has_shard", "ability_is_granted_by_shard"),
    }

    def stale_upgrades(raw_heroes):
        """Upgrade strings present while the ability's has-upgrade flag is false.

        Abilities granted by that same upgrade are skipped: their text describes the
        granted ability itself (e.g. Sniper Concussive Grenade from shard).
        """
        rows = []
        for hero in raw_heroes:
            for ability in hero["abilities"]:
                for upgrade, (text, has, granted) in UPGRADES.items():
                    if ability.get(text) and not ability.get(has) and not ability.get(granted):
                        rows.append(
                            {
                                "hero_id": hero["id"],
                                "hero": hero["name"],
                                "ability": ability["name"],
                                "upgrade": upgrade,
                                "flag": has,
                                "flag_value": ability.get(has),
                            }
                        )
        return sorted(rows, key=lambda r: (r["hero_id"], r["ability"], r["upgrade"]))

    def load_stale(doc, registry):
        if doc.get("schema") != "stale-upgrade-text/1" or doc.get("patch_verified") is not False:
            raise ValueError("Unsupported stale upgrade list")
        texts = {
            ability["name"]: ability["upgrade_text"]
            for hero in registry["heroes"]
            for ability in hero["abilities"]
        }
        pairs = set()
        for row in doc["entries"]:
            key = UPGRADES[row["upgrade"]][0]
            if not any(texts.get(row["ability"], {}).get(key, {}).values()):
                raise ValueError(f"No registry upgrade text for {row['ability']} {row['upgrade']}")
            pairs.add((row["ability"], row["upgrade"] + "_upgrade"))
        return pairs

    def stale_fact(fact, pairs):
        return (
            fact["subject_type"] == "hero_ability"
            and (fact["subject"], fact["condition"]["context"]) in pairs
            and "/upgrade_text/" in fact["pointer"]["path"]
        )

    def build_facts(sources):
        doc = v2.build_facts(sources)
        pairs = load_stale(sources[STALE], sources[v2.HEROES])
        kept = [f for f in doc["facts"] if not stale_fact(f, pairs)]
        excluded = [
            {**f, "excluded_reason": "upgrade_flag_false"}
            for f in doc["facts"]
            if stale_fact(f, pairs)
        ]
        return {
            **doc,
            "schema": "mechanics-facts/3",
            "extractor_version": VERSION,
            "source_hashes": {name: digest(sources[name]) for name in INPUTS},
            "facts": kept,
            "excluded_facts": excluded,
        }

    def load_facts(doc, sources):
        """Strict v3 verification: v2 checks on kept facts, then an exact replay."""
        if doc.get("schema") != "mechanics-facts/3" or doc.get("extractor_version") != VERSION:
            raise ValueError("Unsupported facts schema or extractor")
        if doc.get("source_hashes") != {name: digest(sources[name]) for name in INPUTS}:
            raise ValueError("Source hash mismatch")
        if canonical(doc) != canonical(build_facts(sources)):
            raise ValueError(
                "Facts differ from versioned extraction (rules, conditions or coverage)"
            )
        return doc["facts"]

    return SimpleNamespace(
        STALE=STALE,
        INPUTS=INPUTS,
        VERSION=VERSION,
        VOCAB=VOCAB,
        group_key=group_key,
        UPGRADES=UPGRADES,
        stale_upgrades=stale_upgrades,
        load_stale=load_stale,
        stale_fact=stale_fact,
        build_facts=build_facts,
        load_facts=load_facts,
    )


_ns_v3 = _build_v3()
v3 = _ns_v3


def _build_v4():
    """MK-T3 reviewed facts, version 4: v3 evidence with all recorded decisions applied."""
    from collections import Counter

    SCHEMA = "mechanics-facts/4"
    VERSION = "mechanics-reviewed/4"
    RETIRED = {"obsolete", "retired_candidate"}
    DEFERRED = {"neutral_pool"}  # U27: neutral items come later; U55: kept aside, not deleted.
    EXTRA_NOTES = {
        (
            "nullifier",
            "applies_basic_dispel",
        ): "持续驱散，推推推不出去、吹风吹不起来（U51，user_reported）",
    }

    def _tier(ruling, verdict, codex, claude, decision):
        if ruling:
            return f"user:{ruling['decision_ref']}"
        if verdict in ("ok", "wrong"):
            return "user_spot_check"
        if codex == decision and claude == decision:
            return "two_ai"
        if codex is None:
            return "claude_only"
        return "ai_conflict"

    def _review_rows(sources, status):
        rulings = sources["rulings"]
        conditions = sources["break_conditions"]
        rows = []
        for group in sources["review_rows"]:
            rid = group["review_id"]
            claude = sources["claude"][rid]["decision"]
            ruling = rulings.get(rid)
            decision = ruling["decision"] if ruling else claude
            notes = [ruling["note_zh"]] if ruling else []
            codex = sources["codex"].get(rid)
            tier = _tier(ruling, sources["verdicts"].get(rid), codex, claude, decision)
            if group["mechanism"] == "break_sensitive":
                tagged = sources["break_tags"].get(group["subject"]) == "1"
                if decision != ("accept" if tagged else "reject"):
                    raise ValueError(f"break decision differs from IsBreakable: {group['subject']}")
                tier = tier if ruling else "field:IsBreakable"
            extra = EXTRA_NOTES.get((group["subject"], group["mechanism"]))
            if extra:
                notes.append(extra)
            rows.append(
                {
                    "review_id": rid,
                    "origin": "v3_review",
                    "subject": group["subject"],
                    "subject_zh": "·".join(n for n in (group["hero_zh"], group["name_zh"]) if n),
                    "mechanism": group["mechanism"],
                    "condition": group["condition"],
                    "decision": decision,
                    "basis": tier,
                    "claude": claude,
                    "codex": codex,
                    "notes_zh": notes,
                    "break_conditions_en": conditions.get(rid, []),
                    "quotes": group["quotes"],
                    "item_status": status.get(group["subject"]),
                }
            )
        return rows

    def _audit_rows(sources, status, known):
        rows = []
        for candidate in sources["audit"]:
            pair = (candidate["subject"], candidate["mechanism"])
            if pair in known:
                continue
            rid = candidate["review_id"]
            ruling = sources["rulings"].get(rid)
            claude, codex = candidate["claude_decision"], candidate["decision"]
            if ruling:
                decision, basis, notes = ruling["decision"], f"user:{ruling['decision_ref']}", None
                notes = [ruling["note_zh"]]
            elif claude == codex and claude != "uncertain":
                decision, basis, notes = claude, "two_ai", []
            else:
                decision, basis, notes = "uncertain", "ai_conflict", []
            if status.get(candidate["subject"]) in RETIRED:
                basis = "retired"
            rows.append(
                {
                    "review_id": rid,
                    "origin": "audit_round4",
                    "subject": candidate["subject"],
                    "subject_zh": candidate["subject_zh"],
                    "mechanism": candidate["mechanism"],
                    "condition": candidate["condition"],
                    "decision": decision,
                    "basis": basis,
                    "claude": claude,
                    "codex": codex,
                    "notes_zh": notes,
                    "break_conditions_en": [],
                    "quotes": [candidate["reason_zh"]],
                    "item_status": status.get(candidate["subject"]),
                }
            )
        return rows

    def _user_added_rows(sources, status, known):
        rows = []
        for row in sources["user_added"]:
            if (row["subject"], row["mechanism"]) in known:
                continue
            rows.append(
                {
                    "review_id": row["review_id"],
                    "origin": "user_added",
                    "subject": row["subject"],
                    "subject_zh": row["subject_zh"],
                    "mechanism": row["mechanism"],
                    "condition": row["condition"],
                    "decision": row["decision"],
                    "basis": f"user:{row['decision_ref']}",
                    "claude": None,
                    "codex": None,
                    "notes_zh": [row["note_zh"]],
                    "break_conditions_en": row.get("condition_en", []),
                    "quotes": [row["source_quote"]],
                    "item_status": status.get(row["subject"]),
                }
            )
        return rows

    def build_reviewed(sources):
        """Return the v4 document from plain inputs; deterministic and side-effect free."""
        status = sources["item_status"]
        rows = _review_rows(sources, status)
        known = {(row["subject"], row["mechanism"]) for row in rows}
        rows += _audit_rows(sources, status, known)
        known |= {(row["subject"], row["mechanism"]) for row in rows}
        rows += _user_added_rows(sources, status, known)
        rows.sort(key=lambda row: (row["mechanism"], row["subject"], row["review_id"]))
        retired = [row for row in rows if row["item_status"] in RETIRED]
        deferred = [row for row in rows if row["item_status"] in DEFERRED]
        active = [row for row in rows if row["item_status"] not in RETIRED | DEFERRED]
        open_rows = [row["review_id"] for row in active if row["basis"] == "ai_conflict"]
        return {
            "schema": SCHEMA,
            "extractor_version": VERSION,
            "patch_verified": False,
            "vocabulary": "knowledge/mechanics/vocabulary-v4.json",
            "counts": {
                "rows": len(active),
                "decisions": dict(Counter(row["decision"] for row in active)),
                "basis": dict(Counter(row["basis"].split(":")[0] for row in active)),
                "retired_rows": len(retired),
                "deferred_rows": len(deferred),
                "open_ai_conflicts": len(open_rows),
            },
            "open_ai_conflicts": open_rows,
            "rows": active,
            "retired_rows": retired,
            "deferred_rows": deferred,
            "field_observations": sources["field_observations"],
        }

    return SimpleNamespace(
        SCHEMA=SCHEMA,
        VERSION=VERSION,
        RETIRED=RETIRED,
        DEFERRED=DEFERRED,
        EXTRA_NOTES=EXTRA_NOTES,
        _tier=_tier,
        _review_rows=_review_rows,
        _audit_rows=_audit_rows,
        _user_added_rows=_user_added_rows,
        build_reviewed=build_reviewed,
    )


_ns_v4 = _build_v4()
v4 = _ns_v4


def _build_v5():
    """MK-T3 reviewed facts, version 5: v4 logic with vocabulary v5 and later reviews."""
    v4 = _ns_v4
    SCHEMA = "mechanics-facts/5"
    VERSION = "mechanics-reviewed/5"
    VOCABULARY = "knowledge/mechanics/vocabulary-v5.json"

    def build_reviewed(sources):
        """Same precedence as v4; only the identifying fields change."""
        return {
            **v4.build_reviewed(sources),
            "schema": SCHEMA,
            "extractor_version": VERSION,
            "vocabulary": VOCABULARY,
        }

    return SimpleNamespace(
        SCHEMA=SCHEMA, VERSION=VERSION, VOCABULARY=VOCABULARY, build_reviewed=build_reviewed
    )


_ns_v5 = _build_v5()
v5 = _ns_v5


def _build_v6():
    """MK-T3 reviewed facts, version 6: vocabulary v6 additions and the upgrade-number rule."""
    v5 = _ns_v5
    SCHEMA = "mechanics-facts/6"
    VERSION = "mechanics-reviewed/6"
    VOCABULARY = "knowledge/mechanics/vocabulary-v6.json"
    UPGRADE_CONTEXTS = {"scepter_upgrade", "shard_upgrade"}
    UPGRADE_NUMERIC = {
        "cooldown_reduction"
    }  # U65: upgrades changing only numbers are not mechanisms.

    def _is_numeric_upgrade(row, numeric_ids):
        if row["review_id"] in numeric_ids:
            return True
        return (
            row["mechanism"] in UPGRADE_NUMERIC and row["condition"]["context"] in UPGRADE_CONTEXTS
        )

    def build_reviewed(sources):
        """Same precedence as v5; numeric upgrades stay with field values."""
        doc = v5.build_reviewed(sources)
        fields = sources["numeric_fields"]
        numeric_ids = sources["numeric_ids"]
        active = [*doc["rows"], *sources["extra_rows"]]
        numeric = [
            {
                "subject": row["subject"],
                "subject_zh": row["subject_zh"],
                "kind": row["mechanism"],
                "condition": row["condition"],
                "field_values": fields.get((row["subject"], row["condition"]["context"]))
                if row["mechanism"] in UPGRADE_NUMERIC
                else None,
                "quotes": row["quotes"],
            }
            for row in active
            if _is_numeric_upgrade(row, numeric_ids)
        ]
        rows = [row for row in active if not _is_numeric_upgrade(row, numeric_ids)]
        rows.sort(key=lambda row: (row["mechanism"], row["subject"], row["review_id"]))
        decisions = {}
        basis = {}
        for row in rows:
            decisions[row["decision"]] = decisions.get(row["decision"], 0) + 1
            key = row["basis"].split(":")[0]
            basis[key] = basis.get(key, 0) + 1
        return {
            **doc,
            "schema": SCHEMA,
            "extractor_version": VERSION,
            "vocabulary": VOCABULARY,
            "rows": rows,
            "numeric_upgrades": numeric,
            "counts": {
                **doc["counts"],
                "rows": len(rows),
                "decisions": decisions,
                "basis": basis,
                "numeric_upgrades": len(numeric),
            },
        }

    return SimpleNamespace(
        SCHEMA=SCHEMA,
        VERSION=VERSION,
        VOCABULARY=VOCABULARY,
        UPGRADE_CONTEXTS=UPGRADE_CONTEXTS,
        UPGRADE_NUMERIC=UPGRADE_NUMERIC,
        _is_numeric_upgrade=_is_numeric_upgrade,
        build_reviewed=build_reviewed,
    )


_ns_v6 = _build_v6()
v6 = _ns_v6


def _build_v7():
    """MK-T3 reviewed facts, version 7: v6 logic with vocabulary v7 and skill notes."""
    v6 = _ns_v6
    SCHEMA = "mechanics-facts/7"
    VERSION = "mechanics-reviewed/7"
    VOCABULARY = "knowledge/mechanics/vocabulary-v7.json"

    def build_reviewed(sources):
        """Same precedence as v6; adds notes that are not mechanisms."""
        return {
            **v6.build_reviewed(sources),
            "schema": SCHEMA,
            "extractor_version": VERSION,
            "vocabulary": VOCABULARY,
            "skill_notes": sources["skill_notes"],
        }

    return SimpleNamespace(
        SCHEMA=SCHEMA, VERSION=VERSION, VOCABULARY=VOCABULARY, build_reviewed=build_reviewed
    )


_ns_v7 = _build_v7()
v7 = _ns_v7


def _build_v8():
    """MK-T3 reviewed facts, version 8: v7 logic with vocabulary v8 and aoe_damage."""
    v7 = _ns_v7
    SCHEMA = "mechanics-facts/8"
    VERSION = "mechanics-reviewed/8"
    VOCABULARY = "knowledge/mechanics/vocabulary-v8.json"

    def build_reviewed(sources):
        """Same precedence as v7; only the identifying fields change."""
        return {
            **v7.build_reviewed(sources),
            "schema": SCHEMA,
            "extractor_version": VERSION,
            "vocabulary": VOCABULARY,
        }

    return SimpleNamespace(
        SCHEMA=SCHEMA, VERSION=VERSION, VOCABULARY=VOCABULARY, build_reviewed=build_reviewed
    )


_ns_v8 = _build_v8()
v8 = _ns_v8


def _build_v9():
    """MK-T5 reviewed facts, version 9: v8 plus corrections found while reading profiles."""
    v8 = _ns_v8
    SCHEMA = "mechanics-facts/9"
    VERSION = "mechanics-reviewed/9"
    VOCABULARY = "knowledge/mechanics/vocabulary-v9.json"
    BASE = {"context": "base", "requires_scepter": False, "requires_shard": False}

    def _added_row(correction):
        return {
            "review_id": f"t5:{correction['subject']}:{correction['mechanism']}",
            "origin": "t5_correction",
            "subject": correction["subject"],
            "subject_zh": correction.get("subject_zh", correction["subject"]),
            "mechanism": correction["mechanism"],
            "condition": correction.get("condition", BASE),
            "decision": "accept",
            "basis": f"user:{correction['decision_ref']}",
            "claude": None,
            "codex": None,
            "notes_zh": [correction["note_zh"]],
            "break_conditions_en": [],
            "quotes": [correction["source_quote"]],
            "item_status": None,
        }

    def apply_corrections(doc, corrections, zh_names):
        """Apply T5 corrections; a correction matching no row fails loudly."""
        rows = [dict(row) for row in doc["rows"]]
        fields = list(doc["field_observations"])
        notes = list(doc["skill_notes"])
        for correction in corrections:
            kind = correction["kind"]
            if kind in ("confirm", "reject"):
                matched = [
                    row
                    for row in rows
                    if row["subject"] == correction["subject"]
                    and row["mechanism"] == correction["mechanism"]
                ]
                if not matched:
                    raise ValueError(f"No row for correction: {correction}")
                for row in matched:
                    row["basis"] = f"user:{correction['decision_ref']}"
                    row["notes_zh"] = [correction["note_zh"], *row["notes_zh"]]
                    if kind == "reject":
                        row["decision"] = "reject"
            elif kind == "add":
                added = {**correction, "subject_zh": zh_names.get(correction["subject"], "")}
                rows.append(_added_row(added))
            elif kind == "note":
                notes.append(
                    {
                        "subject": correction["subject"],
                        "subject_zh": zh_names.get(correction["subject"], ""),
                        "kind": correction["mechanism"],
                        "note_zh": correction["note_zh"],
                        "decision": correction["decision_ref"],
                    }
                )
            elif kind == "field_fix":
                fields = [
                    fact
                    for fact in fields
                    if not (
                        fact["subject"] == correction["subject"]
                        and fact["evidence_kind"] == correction["evidence_kind"]
                    )
                ]
            elif kind not in ("rule", "definition"):
                raise ValueError(f"Unknown correction kind: {kind}")
        rows.sort(key=lambda row: (row["mechanism"], row["subject"], row["review_id"]))
        decisions, basis = {}, {}
        for row in rows:
            decisions[row["decision"]] = decisions.get(row["decision"], 0) + 1
            key = row["basis"].split(":")[0]
            basis[key] = basis.get(key, 0) + 1
        return {
            **doc,
            "rows": rows,
            "field_observations": fields,
            "skill_notes": notes,
            "counts": {**doc["counts"], "rows": len(rows), "decisions": decisions, "basis": basis},
        }

    def build_reviewed(sources):
        """v8 result with T5 corrections applied."""
        doc = apply_corrections(
            v8.build_reviewed(sources), sources["t5_corrections"], sources["zh_names"]
        )
        return {**doc, "schema": SCHEMA, "extractor_version": VERSION, "vocabulary": VOCABULARY}

    return SimpleNamespace(
        SCHEMA=SCHEMA,
        VERSION=VERSION,
        VOCABULARY=VOCABULARY,
        BASE=BASE,
        _added_row=_added_row,
        apply_corrections=apply_corrections,
        build_reviewed=build_reviewed,
    )


_ns_v9 = _build_v9()
v9 = _ns_v9


def _build_v10():
    """MK-T5 reviewed facts, version 10: v9 plus the illusion rows round 4 skipped (U80)."""
    v9 = _ns_v9
    SCHEMA = "mechanics-facts/10"
    VERSION = "mechanics-reviewed/10"

    def build_reviewed(sources):
        """v9 result with the second batch of T5 corrections applied."""
        doc = v9.apply_corrections(
            v9.build_reviewed(sources), sources["t5_corrections_2"], sources["zh_names"]
        )
        status = sources["item_status"]
        rows = [
            {**row, "item_status": row["item_status"] or status.get(row["subject"])}
            for row in doc["rows"]
        ]
        return {**doc, "rows": rows, "schema": SCHEMA, "extractor_version": VERSION}

    return SimpleNamespace(SCHEMA=SCHEMA, VERSION=VERSION, build_reviewed=build_reviewed)


_ns_v10 = _build_v10()
v10 = _ns_v10


def _build_v11():
    """MK-T5 reviewed facts, version 11: v10 plus the full recall audit and the U83 rulings."""
    v10 = _ns_v10
    SCHEMA = "mechanics-facts/11"
    VERSION = "mechanics-reviewed/11"
    VOCABULARY = "knowledge/mechanics/vocabulary-v10.json"
    CONDITIONS = {
        "base": {"context": "base", "requires_scepter": False, "requires_shard": False},
        "item": {"context": "item", "requires_scepter": False, "requires_shard": False},
        "scepter": {
            "context": "scepter_upgrade",
            "requires_scepter": True,
            "requires_shard": False,
        },
        "shard": {"context": "shard_upgrade", "requires_scepter": False, "requires_shard": True},
    }

    def _key(subject, mechanism, condition):
        return subject, mechanism, condition["context"]

    def _new_row(entry, zh_names, status):
        both = entry["origin"] == "full_audit_both"
        return {
            "review_id": f"audit:{entry['subject']}:{entry['mechanism']}:{entry['condition']}",
            "origin": entry["origin"],
            "subject": entry["subject"],
            "subject_zh": zh_names.get(entry["subject"], ""),
            "mechanism": entry["mechanism"],
            "condition": CONDITIONS[entry["condition"]],
            "decision": entry["decision"],
            "basis": entry["basis"],
            "claude": "accept" if entry["decision"] == "accept" else None,
            "codex": "accept" if both or entry["origin"] == "full_audit_sequential" else None,
            "notes_zh": [entry["note_zh"]],
            "break_conditions_en": [],
            "quotes": [entry["quote"]] if entry["quote"] else [],
            "item_status": status.get(entry["subject"]),
        }

    def apply_adoptions(doc, adoptions, zh_names, status):
        """Update the matching row or add a new one; rows from user rulings replace AI rows."""
        rows = [dict(row) for row in doc["rows"]]
        notes = list(doc["skill_notes"])
        index = {_key(r["subject"], r["mechanism"], r["condition"]): r for r in rows}
        for entry in adoptions:
            if entry["kind"] == "note":
                notes.append(
                    {
                        "subject": entry["subject"],
                        "subject_zh": zh_names.get(entry["subject"], ""),
                        "kind": entry["mechanism"],
                        "note_zh": entry["note_zh"],
                        "decision": entry["decision_ref"],
                    }
                )
                continue
            key = _key(entry["subject"], entry["mechanism"], CONDITIONS[entry["condition"]])
            existing = index.get(key)
            if existing is None:
                row = _new_row(entry, zh_names, status)
                rows.append(row)
                index[key] = row
            elif entry["basis"].startswith("user:"):
                existing["decision"] = entry["decision"]
                existing["basis"] = entry["basis"]
                existing["notes_zh"] = [entry["note_zh"], *existing["notes_zh"]]
            else:
                raise ValueError(f"Audit row would overwrite an existing row: {entry}")
        rows.sort(key=lambda row: (row["mechanism"], row["subject"], row["review_id"]))
        decisions, basis = {}, {}
        for row in rows:
            decisions[row["decision"]] = decisions.get(row["decision"], 0) + 1
            name = row["basis"].split(":")[0]
            basis[name] = basis.get(name, 0) + 1
        counts = {**doc["counts"], "rows": len(rows), "decisions": decisions, "basis": basis}
        return {**doc, "rows": rows, "skill_notes": notes, "counts": counts}

    def build_reviewed(sources):
        """v10 result with the audit adoptions applied."""
        doc = apply_adoptions(
            v10.build_reviewed(sources),
            sources["audit_adoptions"],
            sources["zh_names"],
            sources["item_status"],
        )
        return {**doc, "schema": SCHEMA, "extractor_version": VERSION, "vocabulary": VOCABULARY}

    return SimpleNamespace(
        SCHEMA=SCHEMA,
        VERSION=VERSION,
        VOCABULARY=VOCABULARY,
        CONDITIONS=CONDITIONS,
        _key=_key,
        _new_row=_new_row,
        apply_adoptions=apply_adoptions,
        build_reviewed=build_reviewed,
    )


_ns_v11 = _build_v11()
v11 = _ns_v11


def _build_v13():
    """MK-T5 reviewed facts, version 13: v12 plus kept condition notes and honest user feedback."""
    SCHEMA = "mechanics-facts/13"
    VERSION = "mechanics-reviewed/13"
    VOCABULARY = "knowledge/mechanics/vocabulary-v13.json"
    RETIRED_HERE = {"flying"}
    BASIS_DISPUTED = "disputed_by_user"
    CONDITION_POLICY = "AI写的文字说明，只供阅读；不能用于自动推理。没有说明不代表无条件。"
    PREFIX_ROUND_2 = "基础技能；A杖要求=False，魔晶要求=False。"

    def attach_condition_notes(rows, reviews):
        """Keep every reviewer's condition text on its row; say so when a row has none."""
        notes = {}
        for review in reviews:
            text = review.get("condition_zh") or review.get("conditions_zh")
            if text:
                notes.setdefault(review["review_id"], []).append(
                    {"text": text, "round": review["round"], "reviewer": review["reviewer"]}
                )
        for row in rows:
            row["condition_notes"] = notes.get(row["review_id"], [])
            row["condition_review"] = "ai_note" if row["condition_notes"] else "none"

    def apply_feedback(rows, feedback, corrections):
        """Attach user feedback to rows and set basis by what the feedback actually said.

        `ok` confirms an AI-only row. `wrong` disputes the row whatever its basis was,
        a user ruling or a game field included, until a correction is listed.
        `unsure` changes nothing. Feedback whose row no longer exists is returned, not dropped.
        """
        by_id = {row["review_id"]: row for row in rows}
        resolved = {entry["review_id"]: entry for entry in corrections}
        unattached = []
        for entry in feedback:
            row = by_id.get(entry["review_id"])
            if row is None:
                unattached.append(entry)
                continue
            row.setdefault("user_feedback", []).append(entry)
            if entry["verdict"] == "ok" and row["basis"] == "two_ai":
                row["basis"] = "user_spot_check"
            elif entry["verdict"] == "wrong":
                row["basis"] = BASIS_DISPUTED
        for review_id, entry in resolved.items():
            row = by_id[review_id]
            row["basis"] = entry["basis"]
            row["notes_zh"] = [entry["note_zh"], *row["notes_zh"]]
        return unattached

    def _counts(doc, rows, unattached):
        decisions, basis = {}, {}
        for row in rows:
            decisions[row["decision"]] = decisions.get(row["decision"], 0) + 1
            name = row["basis"].split(":")[0]
            basis[name] = basis.get(name, 0) + 1
        with_note = sum(1 for row in rows if row["condition_review"] == "ai_note")
        return {
            **doc["counts"],
            "rows": len(rows),
            "decisions": decisions,
            "basis": basis,
            "rows_with_condition_note": with_note,
            "unattached_feedback": len(unattached),
        }

    def build_reviewed(sources, *, v12):
        """v12 result with bear rulings, condition notes and user feedback applied."""
        base = v12.build_reviewed(sources)
        doc = v12.apply_rulings(
            base, sources["v13_rulings"], sources["zh_names"], sources["item_status"]
        )
        rows = [row for row in doc["rows"] if row["mechanism"] not in RETIRED_HERE]
        retired = [
            *base["retired_term_rows"],
            *(row for row in doc["rows"] if row["mechanism"] in RETIRED_HERE),
        ]
        attach_condition_notes(rows, sources["condition_reviews"])
        unattached = apply_feedback(rows, sources["user_feedback"], sources["feedback_corrections"])
        rows.sort(key=lambda row: (row["mechanism"], row["subject"], row["review_id"]))
        return {
            **doc,
            "schema": SCHEMA,
            "extractor_version": VERSION,
            "vocabulary": VOCABULARY,
            "rows": rows,
            "retired_term_rows": retired,
            "skill_notes": [*doc["skill_notes"], *sources["v13_notes"]],
            "condition_policy": CONDITION_POLICY,
            "unattached_feedback": unattached,
            "counts": {
                **_counts(doc, rows, unattached),
                "retired_term_rows": len(retired),
            },
        }

    return SimpleNamespace(
        SCHEMA=SCHEMA,
        VERSION=VERSION,
        VOCABULARY=VOCABULARY,
        RETIRED_HERE=RETIRED_HERE,
        BASIS_DISPUTED=BASIS_DISPUTED,
        CONDITION_POLICY=CONDITION_POLICY,
        PREFIX_ROUND_2=PREFIX_ROUND_2,
        attach_condition_notes=attach_condition_notes,
        apply_feedback=apply_feedback,
        _counts=_counts,
        build_reviewed=build_reviewed,
    )


_ns_v13 = _build_v13()
v13 = _ns_v13


def _build_v14():
    """MK-T5 reviewed facts, version 14: frozen v13 plus rulings it missed and newer spot checks."""
    v13 = _ns_v13
    SCHEMA = "mechanics-facts/14"
    VERSION = "mechanics-reviewed/14"
    VOCABULARY = v13.VOCABULARY

    def build_reviewed(base, inputs, feedback, *, v12):
        """Apply rulings and new feedback to a copy of v13; v13 itself is never rewritten."""
        rows = [{**row, "notes_zh": list(row["notes_zh"])} for row in base["rows"]]
        names = {entry["subject"]: entry.get("subject_zh", "") for entry in inputs["rulings"]}
        for entry in inputs["rulings"]:
            v12._set(rows, entry, names, {})
        for row in rows:
            row.setdefault("condition_notes", [])
            row.setdefault("condition_review", "none")
        unattached = [
            *base["unattached_feedback"],
            *v13.apply_feedback(rows, feedback, inputs.get("corrections", [])),
        ]
        rows.sort(key=lambda row: (row["mechanism"], row["subject"], row["review_id"]))
        return {
            **base,
            "schema": SCHEMA,
            "extractor_version": VERSION,
            "vocabulary": VOCABULARY,
            "rows": rows,
            "unattached_feedback": unattached,
            "counts": {
                **v13._counts(base, rows, unattached),
                "retired_term_rows": len(base["retired_term_rows"]),
            },
        }

    return SimpleNamespace(
        SCHEMA=SCHEMA, VERSION=VERSION, VOCABULARY=VOCABULARY, build_reviewed=build_reviewed
    )


_ns_v14 = _build_v14()
v14 = _ns_v14


def _build_v15():
    """MK-T5 reviewed facts, version 15: frozen v14 plus U99-U100 and the last spot check marks."""
    v13 = _ns_v13
    SCHEMA = "mechanics-facts/15"
    VERSION = "mechanics-reviewed/15"
    VOCABULARY = v13.VOCABULARY

    def build_reviewed(base, inputs, feedback, *, v12):
        """Apply rulings and feedback to a copy of v14, then retire items the user said are gone."""
        rows = [{**row, "notes_zh": list(row["notes_zh"])} for row in base["rows"]]
        for entry in inputs["rulings"]:
            v12._set(rows, entry, {}, {})
        unattached = [
            *base["unattached_feedback"],
            *v13.apply_feedback(rows, feedback, inputs.get("corrections", [])),
        ]
        gone = set(inputs.get("retired_subjects", []))
        retired = [{**row, "item_status": "obsolete"} for row in rows if row["subject"] in gone]
        rows = [row for row in rows if row["subject"] not in gone]
        rows.sort(key=lambda row: (row["mechanism"], row["subject"], row["review_id"]))
        return {
            **base,
            "schema": SCHEMA,
            "extractor_version": VERSION,
            "vocabulary": VOCABULARY,
            "rows": rows,
            "retired_rows": [*base["retired_rows"], *retired],
            "unattached_feedback": unattached,
            "counts": {
                **v13._counts(base, rows, unattached),
                "retired_rows": len(base["retired_rows"]) + len(retired),
                "retired_term_rows": len(base["retired_term_rows"]),
            },
        }

    return SimpleNamespace(
        SCHEMA=SCHEMA, VERSION=VERSION, VOCABULARY=VOCABULARY, build_reviewed=build_reviewed
    )


_ns_v15 = _build_v15()
v15 = _ns_v15


def _build_v16():
    """MK-T5 reviewed facts, version 16: frozen v15, U101, and feedback resolved by identity."""
    v13 = _ns_v13
    from dota_items.data.mechanics_feedback import claim_of, feedback_id, resolve

    SCHEMA = "mechanics-facts/16"
    VERSION = "mechanics-reviewed/16"
    VOCABULARY = v13.VOCABULARY

    def _entries(row, claims):
        return [
            {
                **entry,
                "feedback_id": feedback_id(entry),
                "claim": claims.get(row["review_id"], {}).get(entry.get("file")),
            }
            for entry in row.get("user_feedback", [])
        ]

    def build_reviewed(base, inputs, corrections, claims, *, v12):
        """Apply U101, then resolve feedback per row; nothing in v15 is rewritten."""
        rows = [{**row, "notes_zh": list(row["notes_zh"])} for row in base["rows"]]
        names = {entry["subject"]: entry.get("subject_zh", "") for entry in inputs["rulings"]}
        for entry in inputs["rulings"]:
            v12._set(rows, entry, names, {})
        for row in rows:
            row.setdefault("condition_notes", [])
            row.setdefault("condition_review", "none")
        by_review = {}
        for correction in corrections:
            by_review.setdefault(correction["review_id"], []).append(correction)
        changed = []
        for row in rows:
            entries = _entries(row, claims)
            row_corrections = by_review.get(row["review_id"], [])
            if not entries and not row_corrections:
                continue
            before = row["basis"]
            basis, open_wrongs, reason = resolve(row, entries, row_corrections)
            row["user_feedback"] = entries
            row["basis"] = basis
            row["feedback_status"] = {
                "open_wrongs": open_wrongs,
                "reason_zh": reason,
                "resolved_by": [c["from"] for c in row_corrections],
                "claim_now": claim_of(row),
                "basis_v15": before,
            }
            if basis != before:
                changed.append(
                    {
                        "review_id": row["review_id"],
                        "from": before,
                        "to": basis,
                        "reason_zh": reason,
                    }
                )
        rows.sort(key=lambda row: (row["mechanism"], row["subject"], row["review_id"]))
        return {
            **base,
            "schema": SCHEMA,
            "extractor_version": VERSION,
            "vocabulary": VOCABULARY,
            "rows": rows,
            "skill_notes": [*base["skill_notes"], *inputs.get("notes", [])],
            "feedback_changes": changed,
            "counts": {
                **v13._counts(base, rows, base["unattached_feedback"]),
                "retired_rows": len(base["retired_rows"]),
                "retired_term_rows": len(base["retired_term_rows"]),
                "feedback_changes": len(changed),
            },
        }

    return SimpleNamespace(
        SCHEMA=SCHEMA,
        VERSION=VERSION,
        VOCABULARY=VOCABULARY,
        _entries=_entries,
        build_reviewed=build_reviewed,
    )


_ns_v16 = _build_v16()
v16 = _ns_v16


def _build_v17():
    """MK-T5 reviewed facts, version 17: frozen v16 plus condition exceptions (U102, U104)."""
    v13 = _ns_v13
    SCHEMA = "mechanics-facts/17"
    VERSION = "mechanics-reviewed/17"
    VOCABULARY = v13.VOCABULARY

    def build_reviewed(base, inputs):
        known = {
            (row["subject"], row["mechanism"])
            for row in base["rows"]
            if row["decision"] == "accept"
        }
        for entry in inputs["condition_exceptions"]:
            if (entry["subject"], entry["mechanism"]) not in known:
                raise ValueError(f"Exception for a fact that is not accepted: {entry}")
        return {
            **base,
            "schema": SCHEMA,
            "extractor_version": VERSION,
            "condition_exceptions": inputs["condition_exceptions"],
            "counts": {
                **base["counts"],
                "condition_exceptions": len(inputs["condition_exceptions"]),
            },
        }

    return SimpleNamespace(
        SCHEMA=SCHEMA, VERSION=VERSION, VOCABULARY=VOCABULARY, build_reviewed=build_reviewed
    )


_ns_v17 = _build_v17()
v17 = _ns_v17


def _build_v18():
    """MK-T5 reviewed facts, version 18: the rows of frozen v17, evaluated with rules v10 (U106)."""
    SCHEMA = "mechanics-facts/18"
    VERSION = "mechanics-reviewed/18"
    VOCABULARY = "knowledge/mechanics/vocabulary-v13.json"

    def build_reviewed(base, inputs):
        """Same rows and condition exceptions as v17; only the schema and the version move on."""
        extra = inputs.get("condition_exceptions", [])
        if extra:
            raise ValueError("v18 adds no condition exceptions; put new ones in a later version")
        return {**base, "schema": SCHEMA, "extractor_version": VERSION, "vocabulary": VOCABULARY}

    return SimpleNamespace(
        SCHEMA=SCHEMA, VERSION=VERSION, VOCABULARY=VOCABULARY, build_reviewed=build_reviewed
    )


_ns_v18 = _build_v18()
v18 = _ns_v18


def _build_v20():
    """MK-T6c reviewed facts, version 20: every numeric upgrade says who ruled it (U113)."""
    SCHEMA = "mechanics-facts/20"
    VERSION = "mechanics-reviewed/20"
    VOCABULARY = "knowledge/mechanics/vocabulary-v13.json"
    RULINGS = "knowledge/mechanics/reviews/user-rulings-001.jsonl"
    UPGRADE_CONTEXTS = {"scepter_upgrade", "shard_upgrade"}
    COOLDOWN_RULE = {
        "how": "rule",
        "decision": "U65",
        "rule_zh": "A杖、魔晶升级只减冷却时不记机制，移到数值（U65第1条）",
    }

    def _ruling(row):
        return {
            "how": "user_ruling",
            "decision": row["decision_ref"],
            "review_id": row["review_id"],
            "note_zh": row["note_zh"],
            "date": row["date"],
            "source": RULINGS,
        }

    def build_reviewed(base, rulings):
        """Same rows as v19; numeric upgrades gain `ruling`."""
        numeric_rulings = {
            (row["subject"], row["mechanism"]): row for row in rulings if row.get("numeric_upgrade")
        }
        used = set()
        upgrades = []
        for entry in base["numeric_upgrades"]:
            key = (entry["subject"], entry["kind"])
            if key in numeric_rulings:
                ruling = _ruling(numeric_rulings[key])
                used.add(key)
            elif (
                entry["kind"] == "cooldown_reduction"
                and entry["condition"]["context"] in UPGRADE_CONTEXTS
            ):
                ruling = dict(COOLDOWN_RULE)
            else:
                raise ValueError(f"No ruling for numeric upgrade {key}")
            upgrades.append({**entry, "ruling": ruling})
        unused = sorted(set(numeric_rulings) - used)
        if unused:
            raise ValueError(f"Numeric rulings without an upgrade entry: {unused}")
        return {
            **base,
            "schema": SCHEMA,
            "extractor_version": VERSION,
            "vocabulary": VOCABULARY,
            "numeric_upgrades": upgrades,
        }

    return SimpleNamespace(
        SCHEMA=SCHEMA,
        VERSION=VERSION,
        VOCABULARY=VOCABULARY,
        RULINGS=RULINGS,
        UPGRADE_CONTEXTS=UPGRADE_CONTEXTS,
        COOLDOWN_RULE=COOLDOWN_RULE,
        _ruling=_ruling,
        build_reviewed=build_reviewed,
    )


_ns_v20 = _build_v20()
v20 = _ns_v20


def _build_v21():
    """MK-T6g reviewed facts v21 (U114): move small passive regen rows to user basis."""
    SCHEMA = "mechanics-facts/21"
    VERSION = "mechanics-reviewed/21"
    VOCABULARY = "knowledge/mechanics/vocabulary-v13.json"
    NOTE = "用户U114：小额被动生命恢复算治疗（对线回血，时间长了有价值）"

    def build_reviewed(base, inputs):
        """Same rows as v20; listed rows get the new basis and a note."""
        if inputs.get("condition_exceptions"):
            raise ValueError("v21 adds no condition exceptions")
        updates = {u["review_id"]: u for u in inputs["basis_updates"]}
        if len(updates) != len(inputs["basis_updates"]):
            raise ValueError("Duplicate review_id in basis updates")
        rows, seen = [], set()
        for row in base["rows"]:
            update = updates.get(row["review_id"])
            if update and (row["subject"], row["mechanism"]) == (
                update["subject"],
                update["mechanism"],
            ):
                if row["decision"] != "accept" or row["basis"] != update["from"]:
                    raise ValueError(
                        f"{row['review_id']}: expected an accepted {update['from']} row"
                    )
                row = {**row, "basis": update["to"], "notes_zh": [*row["notes_zh"], NOTE]}
                seen.add(row["review_id"])
            rows.append(row)
        missing = sorted(set(updates) - seen)
        if missing:
            raise ValueError(f"Basis updates without a matching row: {missing}")
        basis = {}
        for row in rows:
            key = row["basis"].split(":")[0]
            basis[key] = basis.get(key, 0) + 1
        return {
            **base,
            "schema": SCHEMA,
            "extractor_version": VERSION,
            "vocabulary": VOCABULARY,
            "rows": rows,
            "counts": {**base["counts"], "basis": basis},
        }

    return SimpleNamespace(
        SCHEMA=SCHEMA,
        VERSION=VERSION,
        VOCABULARY=VOCABULARY,
        NOTE=NOTE,
        build_reviewed=build_reviewed,
    )


_ns_v21 = _build_v21()
v21 = _ns_v21


def _build_v22():
    """MK reviewed facts, version 22: rows the user added after the trait spot check (U117)."""
    SCHEMA = "mechanics-facts/22"
    VERSION = "mechanics-reviewed/22"
    VOCABULARY = "knowledge/mechanics/vocabulary-v13.json"
    BASE_CONDITION = {"context": "base", "requires_scepter": False, "requires_shard": False}

    def build_reviewed(base, inputs, terms):
        if inputs.get("condition_exceptions"):
            raise ValueError("v22 adds no condition exceptions")
        subjects = {row["subject"] for row in base["rows"]}
        existing = {(r["subject"], r["mechanism"], r["condition"]["context"]) for r in base["rows"]}
        ids = {row["review_id"] for row in base["rows"]}
        added = []
        for spec in inputs["added_rows"]:
            if spec["mechanism"] not in terms:
                raise ValueError(f"Unknown mechanism {spec['mechanism']}")
            if spec["subject"] not in subjects:
                raise ValueError(f"Unknown subject {spec['subject']}")
            if not spec["basis"].startswith("user:"):
                raise ValueError("Added rows need a user basis")
            key = (spec["subject"], spec["mechanism"], BASE_CONDITION["context"])
            if key in existing or spec["review_id"] in ids:
                raise ValueError(f"Row already exists: {key}")
            added.append(
                {
                    "review_id": spec["review_id"],
                    "origin": "user_added",
                    "subject": spec["subject"],
                    "subject_zh": spec["subject_zh"],
                    "mechanism": spec["mechanism"],
                    "condition": dict(BASE_CONDITION),
                    "decision": spec["decision"],
                    "basis": spec["basis"],
                    "claude": None,
                    "codex": None,
                    "notes_zh": list(spec["notes_zh"]),
                    "break_conditions_en": [],
                    "quotes": list(spec["quotes"]),
                    "item_status": None,
                    "condition_notes": [],
                    "condition_review": "none",
                }
            )
        rows = sorted(
            [*base["rows"], *added], key=lambda r: (r["mechanism"], r["subject"], r["review_id"])
        )
        decisions, basis = {}, {}
        for row in rows:
            decisions[row["decision"]] = decisions.get(row["decision"], 0) + 1
            key = row["basis"].split(":")[0]
            basis[key] = basis.get(key, 0) + 1
        return {
            **base,
            "schema": SCHEMA,
            "extractor_version": VERSION,
            "vocabulary": VOCABULARY,
            "rows": rows,
            "counts": {**base["counts"], "rows": len(rows), "decisions": decisions, "basis": basis},
        }

    return SimpleNamespace(
        SCHEMA=SCHEMA,
        VERSION=VERSION,
        VOCABULARY=VOCABULARY,
        BASE_CONDITION=BASE_CONDITION,
        build_reviewed=build_reviewed,
    )


_ns_v22 = _build_v22()
v22 = _ns_v22


def _build_v23():
    """Reviewed facts, version 23: decision changes from the hero trait spot check (U118)."""
    SCHEMA = "mechanics-facts/23"
    VERSION = "mechanics-reviewed/23"
    VOCABULARY = "knowledge/mechanics/vocabulary-v13.json"

    def build_reviewed(base, inputs):
        if inputs.get("condition_exceptions"):
            raise ValueError("v23 adds no condition exceptions")
        changes = {c["review_id"]: c for c in inputs["decision_changes"]}
        if len(changes) != len(inputs["decision_changes"]):
            raise ValueError("Duplicate review_id in decision changes")
        rows, seen = [], set()
        for row in base["rows"]:
            change = changes.get(row["review_id"])
            if change:
                if (row["subject"], row["mechanism"], row["decision"]) != (
                    change["subject"],
                    change["mechanism"],
                    change["from"],
                ):
                    raise ValueError(f"{row['review_id']}: row does not match the change")
                if not change["basis"].startswith("user:"):
                    raise ValueError("Decision changes need a user basis")
                row = {
                    **row,
                    "decision": change["to"],
                    "basis": change["basis"],
                    "notes_zh": [*row["notes_zh"], change["note_zh"]],
                }
                seen.add(row["review_id"])
            rows.append(row)
        missing = sorted(set(changes) - seen)
        if missing:
            raise ValueError(f"Decision changes without a matching row: {missing}")
        decisions, basis = {}, {}
        for row in rows:
            decisions[row["decision"]] = decisions.get(row["decision"], 0) + 1
            key = row["basis"].split(":")[0]
            basis[key] = basis.get(key, 0) + 1
        return {
            **base,
            "schema": SCHEMA,
            "extractor_version": VERSION,
            "vocabulary": VOCABULARY,
            "rows": rows,
            "counts": {**base["counts"], "decisions": decisions, "basis": basis},
        }

    return SimpleNamespace(
        SCHEMA=SCHEMA, VERSION=VERSION, VOCABULARY=VOCABULARY, build_reviewed=build_reviewed
    )


_ns_v23 = _build_v23()
v23 = _ns_v23


def _build_v24():
    """Reviewed facts, version 24: user-added rows that carry their own condition (U119)."""
    SCHEMA = "mechanics-facts/24"
    VERSION = "mechanics-reviewed/24"
    VOCABULARY = "knowledge/mechanics/vocabulary-v13.json"

    def build_reviewed(base, inputs, terms):
        if inputs.get("condition_exceptions"):
            raise ValueError("v24 adds no condition exceptions")
        conditions = {}
        for row in base["rows"]:
            conditions.setdefault(row["subject"], []).append(row["condition"])
        existing = {(r["subject"], r["mechanism"], r["condition"]["context"]) for r in base["rows"]}
        ids = {row["review_id"] for row in base["rows"]}
        added = []
        for spec in inputs["added_rows"]:
            if spec["mechanism"] not in terms:
                raise ValueError(f"Unknown mechanism {spec['mechanism']}")
            if spec["subject"] not in conditions:
                raise ValueError(f"Unknown subject {spec['subject']}")
            if spec["condition"] not in conditions[spec["subject"]]:
                raise ValueError(f"{spec['subject']}: condition not used by its other rows")
            if not spec["basis"].startswith("user:"):
                raise ValueError("Added rows need a user basis")
            key = (spec["subject"], spec["mechanism"], spec["condition"]["context"])
            if key in existing or spec["review_id"] in ids:
                raise ValueError(f"Row already exists: {key}")
            added.append(
                {
                    "review_id": spec["review_id"],
                    "origin": "user_added",
                    "subject": spec["subject"],
                    "subject_zh": spec["subject_zh"],
                    "mechanism": spec["mechanism"],
                    "condition": dict(spec["condition"]),
                    "decision": spec["decision"],
                    "basis": spec["basis"],
                    "claude": None,
                    "codex": None,
                    "notes_zh": list(spec["notes_zh"]),
                    "break_conditions_en": [],
                    "quotes": list(spec["quotes"]),
                    "item_status": None,
                    "condition_notes": [],
                    "condition_review": "none",
                }
            )
        rows = sorted(
            [*base["rows"], *added], key=lambda r: (r["mechanism"], r["subject"], r["review_id"])
        )
        decisions, basis = {}, {}
        for row in rows:
            decisions[row["decision"]] = decisions.get(row["decision"], 0) + 1
            key = row["basis"].split(":")[0]
            basis[key] = basis.get(key, 0) + 1
        return {
            **base,
            "schema": SCHEMA,
            "extractor_version": VERSION,
            "vocabulary": VOCABULARY,
            "rows": rows,
            "counts": {**base["counts"], "rows": len(rows), "decisions": decisions, "basis": basis},
        }

    return SimpleNamespace(
        SCHEMA=SCHEMA, VERSION=VERSION, VOCABULARY=VOCABULARY, build_reviewed=build_reviewed
    )


_ns_v24 = _build_v24()
v24 = _ns_v24


def _build_v25():
    """Reviewed facts, version 25: the new "haste" mechanism (U120, U121)."""
    SCHEMA = "mechanics-facts/25"
    VERSION = "mechanics-reviewed/25"
    VOCABULARY = "knowledge/mechanics/vocabulary-v14.json"
    CONDITIONS = (
        {"context": "base", "requires_scepter": False, "requires_shard": False},
        {"context": "scepter_upgrade", "requires_scepter": True, "requires_shard": False},
        {"context": "shard_upgrade", "requires_scepter": False, "requires_shard": True},
        {"context": "item", "requires_scepter": False, "requires_shard": False},
    )
    NOTE_KEYS = (
        "review_id",
        "subject",
        "subject_zh",
        "mechanism",
        "decision",
        "basis",
        "condition",
    )

    def build_reviewed(base, inputs, terms, known_subjects):
        added, seen = [], {(r["subject"], r["mechanism"]) for r in base["rows"]}
        ids = {row["review_id"] for row in base["rows"]}
        for spec in inputs["added_rows"]:
            if spec["mechanism"] != "haste" or "haste" not in terms:
                raise ValueError("v25 only adds haste rows, and the vocabulary must define haste")
            if spec["subject"] not in known_subjects:
                raise ValueError(f"Unknown subject {spec['subject']}")
            if spec["condition"] not in CONDITIONS:
                raise ValueError(f"{spec['subject']}: unexpected condition")
            if (spec["subject"], "haste") in seen or spec["review_id"] in ids:
                raise ValueError(f"Duplicate haste row for {spec['subject']}")
            seen.add((spec["subject"], "haste"))
            added.append(
                {
                    **{key: spec[key] for key in NOTE_KEYS},
                    "origin": "haste_review",
                    "claude": "accept",
                    "codex": "accept",
                    "notes_zh": list(spec["notes_zh"]),
                    "break_conditions_en": [],
                    "quotes": list(spec["quotes"]),
                    "item_status": None,
                    "condition_notes": [],
                    "condition_review": "none",
                }
            )
        rows = sorted(
            [*base["rows"], *added], key=lambda r: (r["mechanism"], r["subject"], r["review_id"])
        )
        decisions, basis = {}, {}
        for row in rows:
            decisions[row["decision"]] = decisions.get(row["decision"], 0) + 1
            key = row["basis"].split(":")[0]
            basis[key] = basis.get(key, 0) + 1
        return {
            **base,
            "schema": SCHEMA,
            "extractor_version": VERSION,
            "vocabulary": VOCABULARY,
            "rows": rows,
            "counts": {**base["counts"], "rows": len(rows), "decisions": decisions, "basis": basis},
        }

    return SimpleNamespace(
        SCHEMA=SCHEMA,
        VERSION=VERSION,
        VOCABULARY=VOCABULARY,
        CONDITIONS=CONDITIONS,
        NOTE_KEYS=NOTE_KEYS,
        build_reviewed=build_reviewed,
    )


_ns_v25 = _build_v25()
v25 = _ns_v25


def _build_v26():
    """Reviewed facts v26 (U126): Huskar's Life Break rows and '无视减益免疫' wording."""
    v21 = _ns_v21
    v23 = _ns_v23
    SCHEMA = "mechanics-facts/26"
    VERSION = "mechanics-reviewed/26"
    VOCABULARY = "knowledge/mechanics/vocabulary-v15.json"
    OLD, NEW = "穿透减益免疫", "无视减益免疫"

    def build_reviewed(base, inputs):
        if inputs.get("condition_exceptions"):
            raise ValueError("v26 adds no condition exceptions")
        doc = v23.build_reviewed(base, {"decision_changes": inputs["decision_changes"]})
        doc = v21.build_reviewed(doc, {"basis_updates": inputs["basis_updates"]})
        rows = [_reword(row) for row in doc["rows"]]
        return {
            **doc,
            "rows": rows,
            "schema": SCHEMA,
            "extractor_version": VERSION,
            "vocabulary": VOCABULARY,
        }

    def _reword(row):
        """Notes written by AIs use the new wording; quoted source text stays as it was."""
        return {
            **row,
            "notes_zh": [n.replace(OLD, NEW) for n in row["notes_zh"]],
            "condition_notes": [
                {**note, "text": note["text"].replace(OLD, NEW)} for note in row["condition_notes"]
            ],
        }

    return SimpleNamespace(
        SCHEMA=SCHEMA,
        VERSION=VERSION,
        VOCABULARY=VOCABULARY,
        OLD=OLD,
        NEW=NEW,
        build_reviewed=build_reviewed,
        _reword=_reword,
    )


_ns_v26 = _build_v26()
v26 = _ns_v26
