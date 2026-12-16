"""Only the front-door examples. Parse argv and intercept dispatch before reading any book."""

import re
import shlex
import sys
from inspect import signature
from unittest.mock import Mock

import pytest
from test_carry_map_views import ROOT, module

# Each example may have its own fence, or share a block of alternative commands.
EXPECTED = {
    ("review_carry_maps", "serve", 18782),
    ("review_carry_maps", "with-single", 18782),
    ("assess_lane_decisions", "serve", 18774),
    ("assess_lane_decisions", "serve-original", 18772),
    ("review_casebook", "view", 18770),
    ("review_casebook", "center", 18773),
    ("review_attack_arrival", "original-single", 18774),
}
SCRIPTS = {f"scripts/{stem}.py": stem for stem, _, _ in EXPECTED}


def fences(markdown):
    # Consume both delimiters even when we don't interpret the language.
    # Otherwise the closing delimiter can become an unlabelled opening fence.
    yield from re.findall(r"^```([^`\n]*)\n(.*?)^```[ \t]*$", markdown, re.M | re.S)


def examples(markdown):
    """Recognize documented shell examples, never evaluate their text."""
    for language, block in fences(markdown):
        if language.strip() not in ("", "bash", "sh", "shell"):
            continue
        commands = []
        path_set = False
        writes = False
        for line in block.replace("\\\n", " ").splitlines():
            words = shlex.split(line, comments=True)
            if not words:
                continue
            if words[0] == "export":
                for word in words[1:]:
                    if word.startswith("PYTHONPATH="):
                        path_set = "src" in word.split("=", 1)[1].split(":")
                continue
            for i, script in enumerate(words):
                if not script.startswith("scripts/") or not script.endswith(".py"):
                    continue
                argv = words[i + 1 :]
                if not argv:
                    continue
                writes |= argv[0] in {"prepare", "freeze", "grade", "collect", "publish"}
                writes |= any(word.split("=")[0] == "--output" for word in argv)
                if script not in SCRIPTS or argv[0] not in (
                    "serve",
                    "serve-original",
                    "view",
                    "center",
                ):
                    continue
                assert i and words[i - 1] == ".venv/bin/python", line
                assert path_set or "PYTHONPATH=src" in words[:i], line
                commands.append((SCRIPTS[script], argv))
        if commands:
            # No reconstruction or private audit writes in a viewing block.
            assert not writes, block
            yield from commands


class Dispatched(Exception):
    """Stop at the server factory, before any read, socket or browser operation."""


def destination(monkeypatch, stem, argv):
    cli = module(stem)
    name = "make_center_server" if argv[0] == "center" else "make_server"
    factory = signature(getattr(cli, name))
    intercepted = Mock(side_effect=Dispatched)
    extra = object()
    if stem == "review_carry_maps":
        monkeypatch.setattr(cli, "load_reports", lambda _: ({}, {}, {}))
        monkeypatch.setattr(cli, "load_review", lambda *_: extra, raising=False)
    monkeypatch.setattr(cli, name, intercepted)
    monkeypatch.setattr(sys, "argv", [stem, *argv])
    with pytest.raises(Dispatched):
        cli.main()
    args, kwargs = intercepted.call_args
    bound = factory.bind(*args, **kwargs)
    bound.apply_defaults()
    values = bound.arguments
    port = values["port"]
    mode = argv[0]
    if stem == "review_carry_maps":
        assert (values.get("review") is extra) == ("--with-single" in argv)
        if values.get("review") is extra:
            mode = "with-single"
    elif mode == "center":
        assert stem == "review_casebook" and not values["with_local"]
    elif stem == "review_casebook":
        assert values["viewer"] == (mode == "view")
    elif stem == "assess_lane_decisions":
        assert values["original"] == (mode == "serve-original")
        if values.get("original_view"):
            mode = "original-view"
    elif values["map_name"] == "single" and values["original_view"]:
        assert "--original-view" in argv
        mode = "original-single"
        if port is None:
            port = cli.ARCHIVED_MAPS["single"][-1]
    return stem, mode, port


def test_recommended_carry_commands_reach_the_documented_views(monkeypatch):
    doc = (ROOT / "docs/carry-integration.md").read_text(encoding="utf-8")
    actual = {destination(monkeypatch, stem, args) for stem, args in examples(doc)}
    assert not (EXPECTED - actual), EXPECTED - actual


def test_powershell_center_uses_only_the_public_default(monkeypatch):
    doc = (ROOT / "docs/carry-integration.md").read_text(encoding="utf-8")
    (block,) = [b for lang, b in fences(doc) if lang.strip() == "powershell"]
    setting, launch = block.splitlines()
    assert setting == '$env:PYTHONPATH = "src"'
    args = launch.split()
    assert args[:5] == ["py", "-3", "-B", "-S", "scripts/review_casebook.py"]
    assert destination(monkeypatch, "review_casebook", args[5:]) == (
        "review_casebook",
        "center",
        18773,
    )


def test_readme_center_enters_practice_without_loading_an_archive(monkeypatch):
    doc = (ROOT / "README.md").read_text(encoding="utf-8")
    center = [
        args for stem, args in examples(doc) if stem == "review_casebook" and args[0] == "center"
    ]
    assert center
    for args in center:
        assert destination(monkeypatch, "review_casebook", args) == (
            "review_casebook",
            "center",
            18773,
        )


def test_shell_examples_do_not_lose_the_block_after_another_language():
    doc = """```powershell
$env:PYTHONPATH = "src"
```
Prose about scripts/review_casebook.py center is outside the example.
```bash
PYTHONPATH=src .venv/bin/python scripts/review_casebook.py center --port 18773
```
"""
    assert list(examples(doc)) == [("review_casebook", ["center", "--port", "18773"])]
    with pytest.raises(AssertionError):
        list(examples(doc.replace(".venv/bin/python", "wrong-interpreter")))
