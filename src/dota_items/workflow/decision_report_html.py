"""Exact assets and CSP digests for the two after-answer HTML exports."""

import json
from base64 import b64encode
from hashlib import sha256

from dota_items.data.source_io import read_source_bytes

from .decision_center import UI


def asset(path):
    return read_source_bytes(UI / path).decode("utf-8")


def _hash(text):
    return "sha256-" + b64encode(sha256(text.encode()).digest()).decode("ascii")


def literal(obj):
    return json.dumps(
        obj, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
    ).replace("<", "\\u003c")


def page_bytes(template, script, css):
    if "</script" in script.lower() or "</style" in css.lower():
        raise ValueError("Unexpected end tag in report")
    page = asset(template)
    for key, value in (
        ("SCRIPT_HASH", _hash(script)),
        ("STYLE_HASH", _hash(css)),
        ("STYLE", css),
        ("SCRIPT", script),
    ):
        marker = "<!--" + key + "-->"
        if page.count(marker) != 1:
            raise ValueError("Missing or ambiguous report template field")
        page = page.replace(marker, value)
    return page.encode("utf-8")
