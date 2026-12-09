"""Relative links in maintained Markdown resolve (archive snapshots keep original paths)."""

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Local evidence and private workspaces are never distributed by Git (docs/README.md).
LOCAL_ONLY = ("data", "reports", "coach-workspace", "memory", "configs")
LINK = re.compile(r"\]\(([^)\s]+)\)")
FENCE = re.compile(r"```.*?```|~~~.*?~~~", re.S)


def maintained_markdown():
    listed = (
        subprocess.run(
            ["git", "ls-files", "-z", "*.md"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        .stdout.rstrip("\0")
        .split("\0")
    )
    return [ROOT / name for name in listed if not name.startswith("docs/archive/")]


def broken_links(path, root=ROOT):
    text = FENCE.sub("", path.read_text(encoding="utf-8"))
    for match in LINK.finditer(text):
        target = match.group(1).split("#", 1)[0]
        if not target or re.match(r"[a-zA-Z][a-zA-Z0-9+.-]*:", target):
            continue
        resolved = (path.parent / target).resolve()
        try:
            top = resolved.relative_to(root).parts[0]
        except (ValueError, IndexError):
            yield target
            continue
        if top in LOCAL_ONLY:
            continue
        if not resolved.exists():
            yield target


def test_maintained_markdown_relative_links_resolve():
    files = maintained_markdown()
    assert files, "git ls-files returned no Markdown"
    problems = [
        f"{path.relative_to(ROOT)} -> {target}" for path in files for target in broken_links(path)
    ]
    assert not problems, "\n".join(problems)


def test_link_checker_flags_missing_targets(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "ok.md").write_text("ok", "utf-8")
    page = tmp_path / "docs" / "page.md"
    page.write_text(
        "[ok](ok.md#a) [gone](missing.md) [web](https://example.com) [local](../reports/x.json)"
        " [outside](../../elsewhere.md)\n```\n[fenced](nope.md)\n```\n",
        "utf-8",
    )
    assert list(broken_links(page, tmp_path)) == ["missing.md", "../../elsewhere.md"]


def linked_from(index):
    text = FENCE.sub("", index.read_text(encoding="utf-8"))
    return {
        (index.parent / match.group(1).split("#", 1)[0]).resolve()
        for match in LINK.finditer(text)
        if match.group(1).split("#", 1)[0]
    }


def test_every_maintained_doc_is_indexed():
    docs = ROOT / "docs"
    decisions = docs / "decisions"
    maintained = [path for path in maintained_markdown() if docs in path.parents]
    index = linked_from(docs / "README.md")
    missing = [
        path.relative_to(ROOT).as_posix()
        for path in maintained
        if decisions not in path.parents and path != docs / "README.md" and path not in index
    ]
    assert not missing, "List these in docs/README.md:\n" + "\n".join(missing)
    decision_index = linked_from(decisions / "README.md")
    unlisted = [
        path.name
        for path in maintained
        if path.parent == decisions and path.name != "README.md" and path not in decision_index
    ]
    assert not unlisted, "List these in docs/decisions/README.md:\n" + "\n".join(unlisted)


def test_current_entrypoints_have_one_registered_and_navigable_row():
    from dota_items.architecture import SCRIPTS

    architecture = (ROOT / "docs/architecture.md").read_text(encoding="utf-8")
    heading = "## 6. 检查与入口"
    assert architecture.splitlines().count(heading) == 1
    section = architecture.split(heading + "\n", 1)[1].split("\n### ", 1)[0]
    rows = [line for line in section.splitlines() if line.startswith("| [")]
    names = [name for row in rows for name in re.findall(r"\]\(\.\./scripts/(\w+)\.py\)", row)]
    assert len(names) == len(set(names))
    assert set(names) <= set(SCRIPTS)
    # Public research, retrospective review and evidence readers can evolve independently.
    expected = {
        "review_study",
        "review_q17",
        "review_study_recovery",
        "diagnose_review_q17",
        "review_study_engineering",
        "b5_experiment",
        "lane_decision_review_v2",
        "outcome_viewer",
        "build_replay_fact_report",
        "build_mechanics_review",
        "build_mechanics_parameter_review",
        "verify_mechanics_review_packet",
        "verify_mechanics_followup",
        "inspect_resource_identity",
    }
    assert expected <= set(names)
    script_index = (ROOT / "scripts/README.md").read_text(encoding="utf-8")
    assert "](../docs/architecture.md#6-检查与入口)" in script_index


def test_october_archive_navigation_resolves_while_original_bytes_are_preserved():
    import hashlib
    import json

    archive = ROOT / "docs/archive/2026-10-22"
    original = (archive / "README.md").read_bytes()
    expected = json.loads((archive / "manifest.json").read_text())["README.md"]
    assert hashlib.sha256(original).hexdigest() == expected
    assert not list(broken_links(archive / "INDEX.md"))
