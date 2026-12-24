"""Consolidated historical mechanics profile builders (v2-v5).

Preserves the exact logic of frozen mechanics_profiles_v2..v5 modules in isolated
namespaces so historical derived layers remain reproducible without flat top-level files.
"""

from types import SimpleNamespace

from dota_items.data import mechanics_profiles as _v1
from dota_items.data.mechanics_conditions import is_conditional, label
from dota_items.data.mechanics_graph_v2 import STATUS_PENDING


def _build_v2():
    """Profile pages that keep each rule relation's status as data, not only in its title (U101)."""
    DRAFT = {
        "status": "draft",
        "relations": "candidate",
        "relation_verified": False,
        "note_zh": "规则算出的候选机制关联，未逐对核对条件和例外；两端事实都确认也不代表关联已验证",
    }

    def _rule_fields(rule):
        return {
            "rule": rule["id"],
            "zh": rule["zh"],
            "relation": rule["relation"],
            "status": rule["status"],
            "pending": rule.get("pending"),
            "not_evaluated": rule.get("not_evaluated", []),
            "relation_verified": False,
        }

    def hero_relations(hero, graph, item_names):
        """Candidate relations touching one hero, with subject ids for tracing back to facts."""
        names = {ability["name"] for ability in hero["abilities"]}
        zh = {ability["name"]: ability["name_zh"] for ability in hero["abilities"]}
        exceptions = {
            (edge["rule"], edge["hero_id"]): edge["exception"]
            for edge in graph["item_to_hero"]
            if edge.get("exception")
        }
        targeted, targeting = [], []
        for rule in graph["rules"]:
            targets = [t for t in rule["targets"] if t["subject"] in names]
            sources = [s for s in rule["sources"] if s["subject"] in names]
            if targets:
                items = [s for s in rule["sources"] if s["kind"] == "item"]
                targeted.append(
                    {
                        **_rule_fields(rule),
                        "own_subjects": [t["subject"] for t in targets],
                        "own_zh": [zh[t["subject"]] for t in targets],
                        "item_subjects": [s["subject"] for s in items],
                        "item_zh": sorted(
                            item_names.get(s["subject"], s["name_zh"]) for s in items
                        ),
                        "ability_sources": sum(
                            1 for s in rule["sources"] if s["kind"] == "ability"
                        ),
                        "own_facts_confirmed": any(t["confirmed"] for t in targets),
                        "exception": exceptions.get((rule["id"], hero["hero_id"])),
                    }
                )
            if sources:
                targeting.append(
                    {
                        **_rule_fields(rule),
                        "own_subjects": [s["subject"] for s in sources],
                        "own_zh": [zh[s["subject"]] for s in sources],
                        "own_facts_confirmed": any(s["confirmed"] for s in sources),
                    }
                )
        return {"targeted_by": targeted, "targeting": targeting}

    def item_relations(subject, graph):
        """Candidate relations touching one item."""
        targeting, targeted = [], []
        for rule in graph["rules"]:
            if any(s["subject"] == subject for s in rule["sources"]):
                heroes = sorted({t["hero_zh"] for t in rule["targets"] if t["kind"] == "ability"})
                targeting.append(
                    {
                        **_rule_fields(rule),
                        "target_subjects": [t["subject"] for t in rule["targets"]],
                        "heroes_zh": heroes,
                    }
                )
            if any(t["subject"] == subject for t in rule["targets"]):
                targeted.append(
                    {
                        **_rule_fields(rule),
                        "item_sources": [
                            s["subject"] for s in rule["sources"] if s["kind"] == "item"
                        ],
                        "ability_sources": sum(
                            1 for s in rule["sources"] if s["kind"] == "ability"
                        ),
                    }
                )
        return {"targeting": targeting, "targeted_by": targeted}

    def _tag(entry):
        tags = ["待定" if entry["status"] == STATUS_PENDING else "候选"]
        if entry.get("not_evaluated"):
            tags.append("部分字段未计算")
        if entry.get("exception"):
            tags.append(f"{entry['exception']['condition']}时例外")
        return "【" + "，".join(tags) + "】"

    HEADER = [
        "> 草稿。关联由规则算出，是候选，没有逐对核对条件和例外。",
        "> `?`表示这条事实只有AI一致；事实都确认也不代表这条关联已经验证。",
        "",
    ]

    def render_hero_relations(lines, relations):
        """Append relation sections to an existing hero page; the fact part stays as before."""
        out = []
        for line in lines:
            if line in ("## 会被什么克制", "## 能克制什么"):
                break
            out.append(line)
        out += ["## 候选机制关联：可能针对本英雄的", "", *HEADER]
        for entry in relations["targeted_by"]:
            items = "、".join(entry["item_zh"][:8]) or "无装备来源"
            own = "、".join(entry["own_zh"][:8])
            out.append(f"- {entry['rule']} {_tag(entry)} {entry['zh']}：涉及{own}；装备：{items}")
        out += ["", "## 候选机制关联：本英雄可能针对的", ""]
        for entry in relations["targeting"]:
            out.append(
                f"- {entry['rule']} {_tag(entry)} {entry['zh']}：靠{'、'.join(entry['own_zh'][:8])}"
            )
        return "\n".join(out) + "\n"

    def render_item_relations(lines, relations):
        out = []
        for line in lines:
            if line in ("## 能克制什么", "## 会被什么克制"):
                break
            out.append(line)
        out += ["## 候选机制关联：本装备可能针对的", "", *HEADER]
        for entry in relations["targeting"]:
            shown = "、".join(entry["heroes_zh"][:12]) or "规则未列出目标"
            more = f"等{len(entry['heroes_zh'])}人" if len(entry["heroes_zh"]) > 12 else ""
            out.append(f"- {entry['rule']} {_tag(entry)} {entry['zh']}：{shown}{more}")
        out += ["", "## 候选机制关联：可能针对本装备的", ""]
        for entry in relations["targeted_by"]:
            out.append(
                f"- {entry['rule']} {_tag(entry)} {entry['zh']}："
                f"装备来源{len(entry['item_sources'])}件；技能来源{entry['ability_sources']}个"
            )
        return "\n".join(out) + "\n"

    return SimpleNamespace(
        DRAFT=DRAFT,
        _rule_fields=_rule_fields,
        hero_relations=hero_relations,
        item_relations=item_relations,
        _tag=_tag,
        HEADER=HEADER,
        render_hero_relations=render_hero_relations,
        render_item_relations=render_item_relations,
    )


_ns_v2 = _build_v2()
v2 = _ns_v2


def _build_v3():
    """Profile relations with conditions (U104): which version of each ability a relation needs."""
    v2 = _ns_v2
    DRAFT = {**v2.DRAFT, "conditions": "每条关联带生效条件；条件由事实行和规则例外算出"}

    def _conditions(graph):
        found = {}
        for rule in graph["rules"]:
            for side in ("sources", "targets"):
                for entry in rule[side]:
                    found[(rule["id"], side, entry["subject"])] = entry.get("conditions", [])
        return found

    def _with(entries, found, side):
        out = []
        for entry in entries:
            own = {s: found.get((entry["rule"], side, s), []) for s in entry["own_subjects"]}
            out.append(
                {
                    **entry,
                    "own_conditions": own,
                    "conditional": all(is_conditional(c) for c in own.values()) if own else False,
                }
            )
        return out

    def hero_relations(hero, graph, item_names):
        relations = v2.hero_relations(hero, graph, item_names)
        found = _conditions(graph)
        return {
            "targeted_by": _with(relations["targeted_by"], found, "targets"),
            "targeting": _with(relations["targeting"], found, "sources"),
        }

    def item_relations(subject, graph):
        return v2.item_relations(subject, graph)

    def _names(entry):
        shown = []
        for subject, name in zip(entry["own_subjects"], entry["own_zh"], strict=True):
            note = label(entry["own_conditions"][subject])
            shown.append(f"{name}（{note}）" if note else name)
        return "、".join(shown[:8])

    def render_hero_relations(lines, relations):
        out = []
        for line in lines:
            if line in ("## 会被什么克制", "## 能克制什么"):
                break
            out.append(line)
        out += ["## 候选机制关联：可能针对本英雄的", "", *v2.HEADER]
        out.insert(
            len(out) - 1,
            "> 括号里是生效条件，如“需A杖”“有A杖时不成立”；没写就是基础版和装备都成立。",
        )
        for entry in relations["targeted_by"]:
            items = "、".join(entry["item_zh"][:8]) or "无装备来源"
            out.append(
                f"- {entry['rule']} {v2._tag(entry)} {entry['zh']}："
                f"涉及{_names(entry)}；装备：{items}"
            )
        out += ["", "## 候选机制关联：本英雄可能针对的", ""]
        for entry in relations["targeting"]:
            out.append(f"- {entry['rule']} {v2._tag(entry)} {entry['zh']}：靠{_names(entry)}")
        return "\n".join(out) + "\n"

    render_item_relations = v2.render_item_relations
    return SimpleNamespace(
        DRAFT=DRAFT,
        _conditions=_conditions,
        _with=_with,
        hero_relations=hero_relations,
        item_relations=item_relations,
        _names=_names,
        render_hero_relations=render_hero_relations,
        render_item_relations=render_item_relations,
    )


_ns_v3 = _build_v3()
v3 = _ns_v3


def _build_v4():
    """Item profiles with conditions (review of PR #17): what each related ability needs."""
    v2 = _ns_v2
    DRAFT = _ns_v3.DRAFT
    hero_relations = _ns_v3.hero_relations
    render_hero_relations = _ns_v3.render_hero_relations
    __all__ = ["DRAFT", "hero_relations", "item_relations", "render_hero_relations"]

    def _side(rule, side):
        return {entry["subject"]: entry.get("conditions", []) for entry in rule[side]}

    def item_relations(subject, graph):
        """v2 item relations, each with the conditions of every subject it names."""
        base = v2.item_relations(subject, graph)
        rules = {rule["id"]: rule for rule in graph["rules"]}
        targeting = []
        for entry in base["targeting"]:
            rule = rules[entry["rule"]]
            conditions = _side(rule, "targets")
            targeting.append(
                {
                    **entry,
                    "own_conditions": _side(rule, "sources").get(subject, []),
                    "target_conditions": {s: conditions[s] for s in entry["target_subjects"]},
                    "conditional_targets": [
                        s for s in entry["target_subjects"] if is_conditional(conditions[s])
                    ],
                }
            )
        targeted = []
        for entry in base["targeted_by"]:
            rule = rules[entry["rule"]]
            conditions = _side(rule, "sources")
            targeted.append(
                {
                    **entry,
                    "own_conditions": _side(rule, "targets").get(subject, []),
                    "source_conditions": {s: conditions[s] for s in entry["item_sources"]},
                }
            )
        return {"targeting": targeting, "targeted_by": targeted}

    def _conditional_names(entry, graph_names):
        shown = [
            f"{graph_names.get(s, s)}（{label(entry['target_conditions'][s])}）"
            for s in entry["conditional_targets"][:8]
        ]
        more = (
            f"等{len(entry['conditional_targets'])}个"
            if len(entry["conditional_targets"]) > 8
            else ""
        )
        return "、".join(shown) + more

    def render_item_relations(lines, relations, names):
        """v2 page plus a line per relation listing the targets that only hold under a condition.

        `names` maps a subject to "英雄·技能" so the condition line can be read on its own.
        """
        page = v2.render_item_relations(lines, relations).rstrip("\n").split("\n")
        out = []
        targeting = iter(relations["targeting"])
        in_targeting = False
        for line in page:
            out.append(line)
            if line == "## 候选机制关联：本装备可能针对的":
                in_targeting = True
            elif line.startswith("## "):
                in_targeting = False
            elif in_targeting and line.startswith("- "):
                entry = next(targeting)
                if entry["conditional_targets"]:
                    out.append(f"  - 有条件的目标：{_conditional_names(entry, names)}")
        return "\n".join(out) + "\n"

    return SimpleNamespace(
        __all__=__all__,
        DRAFT=DRAFT,
        hero_relations=hero_relations,
        render_hero_relations=render_hero_relations,
        _side=_side,
        item_relations=item_relations,
        _conditional_names=_conditional_names,
        render_item_relations=render_item_relations,
    )


_ns_v4 = _build_v4()
v4 = _ns_v4


def _build_v5():
    """Profile pages with the official wording "无视减益免疫" (U126)."""
    v1 = _v1
    OLD, NEW = "穿透减益免疫", "无视减益免疫"

    def render_markdown(profile):
        return v1.render_markdown(profile).replace(OLD, NEW)

    return SimpleNamespace(OLD=OLD, NEW=NEW, render_markdown=render_markdown)


_ns_v5 = _build_v5()
v5 = _ns_v5
