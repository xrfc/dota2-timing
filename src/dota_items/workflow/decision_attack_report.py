"""Offer a single revealed start over loopback, or all public cases offline."""

from copy import deepcopy
from functools import lru_cache

from dota_items.contracts.decision_match import SCHEMA
from dota_items.contracts.review_study_versions import protocol_digest

from .decision_attack_audit import attack_audit, verify_report
from .decision_report_html import asset, literal, page_bytes


@lru_cache(maxsize=1)
def _sheets():
    # No user input, ticket or answer in this cache. A POST can request only the
    # currently completed observation. Never serve the HTML or a whole catalog.
    report = attack_audit(details=True)
    verify_report(report)
    sheets = {}
    for card in report["originals"]:
        for i, view in enumerate(card["starts"]):
            item = view["item"]
            case_id = protocol_digest([SCHEMA, item, view["state"]])
            sheets[case_id] = dict(
                schema=report["schema"],
                scope=report["scope"],
                case_id=case_id,
                originals=[dict(card, starts=[view])],
                examples=[
                    dict(c, starts=[c["starts"][i]])
                    for c in report["examples"]
                    if c["original"] == card["key"]
                ],
            )
    return sheets


def revealed(case_id):
    sheet = deepcopy(_sheets()[case_id])
    for card in sheet["examples"]:
        view = card["starts"][0]
        # Never narrate what the neighboring start learns after this cutoff.
        if view["end"] + view["wave"]["window"]["step"] == 900 and not view["frames"][-1]["seal"]:
            card["note"] = "到本窗末步还没有收齐记录。未确认的金额保持未知。"
    return sheet


def render(report):
    verify_report(report)
    script = "\n".join(
        (
            asset("match-wave.js"),
            asset("match-attack.js"),
            asset("match-attack-view.js"),
            "const AttackReport=" + literal(report) + ";",
            asset("attack-report.js"),
        )
    )
    css = asset("attack-report.css") + "\n" + asset("match-attack.css")
    return page_bytes("attack-report.html", script, css)
