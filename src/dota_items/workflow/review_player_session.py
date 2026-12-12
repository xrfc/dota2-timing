"""Local, durable first responses for one participant and one frozen reading pack."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path

TRANSITIONS = {
    "lock": ("decision", "locked"),
    "clarify": ("locked", "clarified"),
    "action": ("clarified", "action"),
    "outcome": ("action", "outcome"),
    "next": ("outcome", "done"),
}


class ReadingSession:
    def __init__(self, directory: Path, identity: str, case_ids: list[str]):
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.database = directory / "responses.sqlite3"
        self.case_ids = tuple(case_ids)
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS pack (identity TEXT PRIMARY KEY)")
            db.execute(
                "CREATE TABLE IF NOT EXISTS records (number INTEGER PRIMARY KEY, "
                "clip TEXT UNIQUE NOT NULL, stage TEXT NOT NULL, answers TEXT, clarification TEXT)"
            )
            previous = db.execute("SELECT identity FROM pack").fetchall()
            if not previous:
                db.execute("INSERT INTO pack VALUES (?)", (identity,))
                db.executemany(
                    "INSERT INTO records VALUES (?, ?, 'decision', NULL, NULL)",
                    enumerate(self.case_ids, 1),
                )
            stored = db.execute("SELECT clip FROM records ORDER BY number").fetchall()
            if previous not in ([], [(identity,)]) or tuple(r[0] for r in stored) != self.case_ids:
                raise ValueError("本地记录与冻结试读包不一致")

    def _current(self, db):
        row = db.execute(
            "SELECT number, stage, answers, clarification FROM records WHERE stage != 'done' "
            "ORDER BY number LIMIT 1"
        ).fetchone()
        total = len(self.case_ids)
        number, stage, answers, clarification = row or (total, "complete", None, None)
        return {
            "number": number,
            "total": total,
            "stage": stage,
            "answers": json.loads(answers) if answers else None,
            "clarification": json.loads(clarification) if clarification else None,
        }

    def current(self):
        with closing(sqlite3.connect(self.database)) as db:
            return self._current(db)

    def transition(self, operation, body):
        required, following = TRANSITIONS[operation]
        expects_answers = operation in ("lock", "clarify")
        keys = {"number", "answers"} if expects_answers else {"number"}
        if not isinstance(body, dict) or set(body) != keys or type(body["number"]) is not int:
            raise ValueError("题号或回答格式无效")
        answers = body.get("answers")
        if expects_answers and (
            not isinstance(answers, list)
            or len(answers) != (3 if operation == "lock" else 2)
            or not all(isinstance(a, str) and a.strip() and len(a) <= 12000 for a in answers)
        ):
            raise ValueError("请逐题填写原话，每题最多 12000 字")
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            state = self._current(db)
            number = state["number"]
            if state["stage"] != required or number != body["number"]:
                raise ValueError("本例状态已更新，请刷新页面")
            if expects_answers:
                column = "answers" if operation == "lock" else "clarification"
                db.execute(
                    f"UPDATE records SET {column} = ? WHERE number = ?",
                    (json.dumps(answers, ensure_ascii=False), number),
                )
            db.execute("UPDATE records SET stage = ? WHERE number = ?", (following, number))
            return self._current(db)

    def transcript(self):
        with closing(sqlite3.connect(self.database)) as db:
            rows = db.execute(
                "SELECT number, stage, answers, clarification FROM records ORDER BY number"
            )
            return [
                {
                    "number": n,
                    "stage": stage,
                    "first": json.loads(first) if first else None,
                    "follow_up": json.loads(second) if second else None,
                }
                for n, stage, first, second in rows
            ]
