"""Moderator-only evidence sheet. Pending marks keep their own denominator."""


def blank_sheet(identity, total, rules):
    return {
        "pack": identity,
        "cases": [
            {
                "number": number,
                "marks": {
                    name: {"point": None, "evidence": [], "location_note": ""}
                    for name in (*rules["criteria"], "risk_gate")
                },
            }
            for number in range(1, total + 1)
        ],
    }


def score_summary(sheet, transcript, rules, identity):
    expected = blank_sheet(identity, len(transcript), rules)
    if sheet.get("pack") != identity or len(sheet["cases"]) != len(transcript):
        raise ValueError("评分表与冻结试读包不一致")
    names = list(expected["cases"][0]["marks"]) if transcript else [*rules["criteria"], "risk_gate"]
    counts = {k: {"points": 0, "scored": 0, "planned": rules["planned_cases"]} for k in names}
    for case, record in zip(sheet["cases"], transcript, strict=True):
        if case["number"] != record["number"] or set(case["marks"]) != set(names):
            raise ValueError("评分表题号或评分项无效")
        for name, mark in case["marks"].items():
            point = mark["point"]
            if point is None:
                continue
            if type(point) is not int or point not in (0, 1) or not record["first"]:
                raise ValueError("实答缺失或分值无效")
            if not mark["location_note"].strip() or (point and not mark["evidence"]):
                raise ValueError("请注明对应页面位置、理解或遗漏；得分须有逐字引用")
            for quote in mark["evidence"]:
                turn, question, text = quote["round"], quote["question"], quote["quote"]
                allowed = ["first"]
                if name in ("risk_gate", "other_outcome"):
                    allowed.append("follow_up")
                if turn not in allowed or not record[turn]:
                    raise ValueError("引用轮次不可用于此项评分")
                if (
                    type(question) is not int
                    or not 1 <= question <= len(record[turn])
                    or not text.strip()
                    or text not in record[turn][question - 1]
                ):
                    raise ValueError("引用与该题锁定的原话不符")
            counts[name]["points"] += point
            counts[name]["scored"] += 1

    points = sum(counts[key]["points"] for key in rules["criteria"])
    scored = sum(counts[key]["scored"] for key in rules["criteria"])
    planned = rules["planned_cases"]
    finished = sum(r["stage"] == "done" for r in transcript)
    verdict = None
    if finished == planned and all(c["scored"] == planned for c in counts.values()):
        verdict = points >= rules["points_required"] and (
            counts["risk_gate"]["points"] >= rules["risk_cases_required"]
        )
    return {
        "locked_cases": sum(r["first"] is not None for r in transcript),
        "finished_cases": finished,
        "points_on_scored_items": points if scored else None,
        "scored_items": scored,
        "planned_items": planned * len(rules["criteria"]),
        "by_item": counts,
        "passed": verdict,
    }
