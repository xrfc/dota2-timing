"""Single-participant local blind review of a six-position selection from the frozen release."""

import hashlib
import itertools
import json
import math
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from dota_items.workflow.attack_arrival_book import (
    DEFAULT,
    RELEASE,
    ROOT,
    document,
    encode,
    receipt,
)

ACCEPTANCE = ROOT / "docs/acceptance/attack-arrival-20261211.json"
RELEASE_PATH = DEFAULT / "published"
DATABASE = ROOT / "reports/arrival-blind/session.sqlite3"
VERDICTS = ("conditional_before", "conditional_late", "unknown")
QUESTIONS = ("action", "reason", "change")
FEEDBACK = ("reflection",)
SCHEMA = "arrival-blind/1"


def project(before, frame, target, names):
    """Use only one published team-visible frame, excluding its later sibling frames."""

    def position(unit):
        return {k: unit[k] for k in ("x", "y")}

    def hero(unit):
        return {**position(unit), "name": names.get(unit["id"], unit["id"])}

    def located(unit):
        return all(type(unit.get(k)) in (int, float) and math.isfinite(unit[k]) for k in ("x", "y"))

    contacts = []
    for unit in frame["enemies"]:
        label = names.get(unit["id"], unit["id"])
        last = unit.get("last")
        if unit["status"] == "visible" and located(unit):
            contacts.append(
                {"name": label, "has_current_position": True, "age": 0, **position(unit)}
            )
        elif last and type(last.get("t")) is int and 0 <= last["t"] <= frame["t"] and located(last):
            contacts.append(
                {
                    "name": label,
                    "has_current_position": False,
                    "age": frame["t"] - last["t"],
                    **position(last),
                }
            )
        else:
            contacts.append({"name": label, "has_current_position": False, "age": None})
    return {
        "second": frame["t"],
        "team": before["team"],
        "actor": hero(frame["actor"]),
        "allies": [hero(unit) for unit in frame["allies"]],
        "contacts": contacts,
        "creeps": [{**position(unit), "team": unit["team"]} for unit in frame["creeps"]],
        "target": {
            **{k: target[k] for k in ("x", "y", "kind", "hp", "max_hp", "distance", "range")},
            "damage_low": target["damage"]["low"],
            "damage_high": target["damage"]["high"],
        },
    }


def select(rows):
    """Two per timing category, six different matches, balanced attack forms when available."""

    def order(row, salt):
        return hashlib.sha256(encode([salt, row["key"]])).digest()

    rows = sorted(rows, key=lambda r: order(r, "sample"))
    modes = ("melee", "ranged")
    pairs = tuple(itertools.combinations_with_replacement(modes, 2))
    patterns = sorted(
        itertools.product(pairs, repeat=3),
        key=lambda p: (abs(sum(x.count("melee") for x in p) - 3), -sum(x[0] != x[1] for x in p)),
    )
    grouped = {
        (v, m): [r for r in rows if r["verdict"] == v and r["mode"] == m]
        for v in VERDICTS
        for m in modes
    }

    def choose(groups, selected, matches):
        if not groups:
            return selected
        for row in groups[0]:
            if row["match"] not in matches:
                result = choose(groups[1:], [*selected, row], matches | {row["match"]})
                if result:
                    return result
        return None

    for pattern in patterns:
        groups = [grouped[v, m] for v, pair in zip(VERDICTS, pattern, strict=True) for m in pair]
        if all(groups):
            result = choose(groups, [], set())
            if result:
                return sorted(result, key=lambda r: order(r, "display"))
    raise ValueError("原档案无法选出覆盖三类时序的六场独立对局，请核对来源。")


def feedback_view(event):
    """Adapt the pinned book for post-answer display without changing the selected stratum."""
    arrival = event["components"]["arrival"]
    life = event["components"]["death"]
    observed = life["status"] == "observed" and life["hi"] is not None
    label = "末次存活至生命记录终点" if observed else "只有末次存活采样"
    bounds = (
        "区间从末次存活采样到首次见到零血、濒死或死亡。旧记录无法区分这三种情况，实际死亡时刻与致死单位未知。"
        if observed
        else "只核实到末次存活采样，此后去向不明。目标消失或录像截止都不能证明死亡。"
    )
    headline = "暂时无法判定"
    if event["verdict"] == "conditional_before":
        headline = "假设到达早于末次存活采样"
        reason = "录像中目标到最晚出手时仍在参考射程内。不能据此确认命中或正补。"
    elif event["verdict"] == "conditional_late":
        headline = "假设到达晚于生命记录终点"
        reason = "这里只比较到达时间，无法判定是否漏补。"
    elif arrival["hi"] is None:
        reason = arrival["detail"]
    elif arrival["hi"] < life["lo"]:
        reason = "到达估计虽早于末次存活采样，但无法确认目标到出手时仍在参考射程内。"
    else:
        reason = "到达估计和生命采样区间重叠。" if observed else "只有末次存活采样，无法排定先后。"
    # The first three registered assumptions concern the attack, the fourth the old endpoint.
    return {
        "headline": headline,
        "detail": reason + bounds,
        "assumptions": [
            *event["assumptions"][:3],
            "对照录像中的存活与掉血记录。改操作可能改变其他单位的行动。",
        ],
        "timeline": [
            dict(row, label=label, detail=bounds) if row["kind"] == "death" else row
            for row in event["timeline"]
        ],
    }


def load_release(path):
    expected = json.loads(ACCEPTANCE.read_bytes())["local_book_sha256"]["published"]
    release, digest = receipt(Path(path), RELEASE, expected)
    files = release["files"]
    catalog = document(path, files, "catalog.json")
    rows = []
    for case in catalog["cases"]:
        key = case["id"]
        before = document(path, files, f"before/{key}.json")
        after = document(path, files, f"after/{key}.json")
        frames = {s["t"]: s for s in before["seconds"]}
        for event in after["opportunities"]:
            frame = frames[event["t"]]
            target = next(t for t in frame["targets"] if t["id"] == event["target"])
            flight = event["components"]["flight"]
            # In the pinned rules, ranged flight has a conditional or unknown estimate.
            mode = "melee" if flight["label"] == "近战攻击没有飞行段" else "ranged"
            if flight["label"] == "攻击种类未知":
                continue
            rows.append(
                {
                    "key": [key, event["t"], event["target"]],
                    "verdict": event["verdict"],
                    "mode": mode,
                    "match": case["match"],
                    "scene": project(before, frame, target, catalog["hero_names"]),
                    "replay": feedback_view(event),
                }
            )
    return digest, select(rows)


class Session:
    def __init__(self, database, release_digest, rows):
        self.database, self.digest, self.rows = Path(database), release_digest, rows
        self.database.parent.mkdir(parents=True, exist_ok=True)
        identity = encode([SCHEMA, release_digest, [row["key"] for row in rows]])
        with closing(self.connect()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS selection (id INTEGER PRIMARY KEY, value BLOB)")
            db.execute("INSERT OR IGNORE INTO selection VALUES (1, ?)", (identity,))
            if db.execute("SELECT value FROM selection WHERE id=1").fetchone()[0] != identity:
                raise ValueError("该记录绑定了另一组样本，请为新一轮选择新的记录文件。")
            db.execute("""CREATE TABLE IF NOT EXISTS entries (
                step TEXT, position INTEGER, payload TEXT, saved TEXT,
                PRIMARY KEY(step, position))""")

    def connect(self):
        return sqlite3.connect(self.database, timeout=10)

    def entries(self, db):
        records = {"answer": [], "feedback": []}
        for step, position, payload, saved in db.execute(
            "SELECT step, position, payload, saved FROM entries ORDER BY position"
        ):
            records[step].append({"position": position, "saved": saved, **json.loads(payload)})
        return records

    def state(self):
        with closing(self.connect()) as db:
            entries = self.entries(db)
        answering = len(entries["answer"]) < len(self.rows)
        step = "answer" if answering else "feedback"
        position = len(entries[step])
        if position == len(self.rows):
            return {"step": "done", "total": len(self.rows)}
        row = self.rows[position]
        result = {
            "step": step,
            "position": position,
            "total": len(self.rows),
            "scene": row["scene"],
        }
        if step == "feedback":
            result.update(replay=row["replay"], answer=entries["answer"][position], key=row["key"])
        return result

    def submit(self, value):
        if not isinstance(value, dict):
            raise ValueError("需要一份有效的作答。")
        step, position = value.get("step"), value.get("position")
        if step not in ("answer", "feedback") or type(position) is not int:
            raise ValueError("未知的作答阶段或片段。")
        fields = QUESTIONS if step == "answer" else FEEDBACK
        if any(
            not isinstance(value.get(k), str) or not 1 <= len(value[k].strip()) <= 2000
            for k in fields
        ):
            raise ValueError("请填写每项回答，每项最多 2000 字。")
        payload = {k: value[k].strip() for k in fields}
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            entries = self.entries(db)
            if (
                not 0 <= position < len(self.rows)
                or position != len(entries[step])
                or step == "feedback"
                and len(entries["answer"]) != len(self.rows)
            ):
                raise ValueError("这页已提交或尚未开放，请刷新后继续。")
            db.execute(
                "INSERT INTO entries VALUES (?, ?, ?, ?)",
                (
                    step,
                    position,
                    json.dumps(payload, ensure_ascii=False),
                    datetime.now(UTC).isoformat(),
                ),
            )

    def export(self):
        with closing(self.connect()) as db:
            entries = self.entries(db)
        answers, feedback = entries["answer"], entries["feedback"]
        if len(answers) != len(self.rows) or len(feedback) != len(self.rows):
            raise ValueError("完成全部判断和反馈后才能导出。")
        return {
            "schema": SCHEMA,
            "release_sha256": self.digest,
            "sampling": "开发样本；按事后时序分层选六场，仅用于玩家读图。",
            "answer_count": len(answers),
            "feedback_count": len(feedback),
            "cases": [
                {
                    "key": r["key"],
                    "answer": answers[i],
                    "feedback": feedback[i],
                }
                for i, r in enumerate(self.rows)
            ],
        }
