"""Check maintained relative links, indexes and project navigation bookmarks."""

import re
import subprocess
from html import unescape
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
# Local evidence and private workspaces are never distributed by Git (docs/README.md).
LOCAL_ONLY = ("data", "reports", "coach-workspace", "memory", "configs")
# Ordinary inline links, ATX headings and explicit bookmarks used by project docs.
LINK = re.compile(r"\]\(([^)\s]+)\)")
FENCE = re.compile(r"^\s*(`{3,}|~{3,})(.*)$")
INLINE_CODE = re.compile(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)")
HEADING = re.compile(r"^ {0,3}#{1,6}[ \t]+(.+)$")
BOOKMARK = re.compile(r"""<a\s+(?:[^>]*?\s)?(?:id|name)\s*=\s*(["'])(.*?)\1""", re.I)


def markdown_lines(path):
    """Hide examples without losing the physical line numbers in failure reports."""
    fence = None
    for line in path.read_text(encoding="utf-8").splitlines():
        mark = FENCE.match(line)
        if mark and not fence:
            fence = mark[1]
        elif mark and mark[1].startswith(fence) and not mark[2].strip():
            fence = None
        elif not fence:
            yield line
            continue
        yield ""


def relative_links(lines):
    for number, line in enumerate(lines, 1):
        if "](" not in line:
            continue
        for match in LINK.finditer(INLINE_CODE.sub("", line)):
            href = match[1]
            if href.startswith("//") or re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", href):
                continue
            name, _, fragment = href.partition("#")
            yield number, href, unquote(name), unquote(fragment)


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
    for _, _, target, _ in relative_links(markdown_lines(path)):
        if not target:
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


def bookmarks(lines):
    headings = set()
    explicit = set()
    for line in lines:
        visible = INLINE_CODE.sub("", line)
        explicit.update(name for _, name in BOOKMARK.findall(visible))
        match = HEADING.match(line)
        if not match:
            continue
        title = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", match[1])
        title = re.sub(r"<[^>]+>", "", title)
        title = re.sub(r"[ \t]+#+$", "", title.strip())
        base = re.sub(r"[^\w -]", "", unescape(title).lower()).replace(" ", "-")
        anchor = base
        index = 0
        while anchor in headings:
            index += 1
            anchor = f"{base}-{index}"
        headings.add(anchor)
    return headings | explicit


def broken_bookmarks(files):
    pages = {path: list(markdown_lines(path)) for path in files}
    targets = {path: bookmarks(lines) for path, lines in pages.items()}
    for path, lines in pages.items():
        for number, href, name, fragment in relative_links(lines):
            if not fragment:
                continue
            dest = (path.parent / name).resolve() if name else path
            if dest in targets and fragment not in targets[dest]:
                yield path, number, href


def test_project_navigation_bookmarks_resolve():
    entrypoints = {ROOT / "README.md", ROOT / "scripts/README.md", ROOT / "docs/README.md"}
    pages = {
        path
        for path in maintained_markdown()
        if ROOT / "docs" in path.parents or path in entrypoints
    }
    assert entrypoints <= pages
    problems = [
        f"{path.relative_to(ROOT)}:{line} -> {target}"
        for path, line, target in broken_bookmarks(sorted(pages))
    ]
    assert not problems, "\n".join(problems)


def test_bookmarks_respect_page_scope_duplicate_titles_and_examples(tmp_path):
    index = tmp_path / "index.md"
    target = tmp_path / "api.md"
    target.write_text(
        "## 1. [API](index.md) 与验证\n## 1. API 与验证\n"
        "### 1 API 与验证-1\n<a id='stable'></a>\n<a name=\"old\"></a>\n"
        "~~~md\n## Example\n~~~\n",
        "utf-8",
    )
    index.write_text(
        "# 入口\n[本页](#%E5%85%A5%E5%8F%A3) [目标](api.md#1-api-与验证)\n"
        "[重复](api.md#1-api-与验证-1) [同名](api.md#1-api-与验证-1-1)\n"
        "[固定](api.md#stable) [旧](api.md#old) [站外](https://example.com/#gone)\n"
        "[源码](x.py#L7) [归档](archive.md#gone)\n"
        "```md\n[示例](#gone)\n```\n`[代码](#gone)`\n"
        "[错误页](#stable) [围栏中](api.md#example) [改名](api.md#gone)\n",
        "utf-8",
    )
    assert list(broken_bookmarks([index, target])) == [
        (index, 10, "#stable"),
        (index, 10, "api.md#example"),
        (index, 10, "api.md#gone"),
    ]


def test_navigation_keeps_encoded_paths_and_skips_nested_examples(tmp_path):
    index = tmp_path / "index.md"
    target = tmp_path / "two words.md"
    target.write_text("## Code `API` & 更新\n", "utf-8")
    index.write_text(
        "[real](two%20words.md#code-api--更新)\n"
        "````md\n```\n[sample](absent.md#missing)\n```\n````\n"
        "`[also hidden](absent.md)` <a name='kept'></a>\n"
        "[local](#kept) [bad](two%20words.md#changed)\n",
        "utf-8",
    )
    assert not list(broken_links(index, tmp_path))
    assert linked_from(index) == {target}
    assert list(broken_bookmarks([index, target])) == [(index, 8, "two%20words.md#changed")]


def linked_from(index):
    return {
        (index.parent / name).resolve()
        for _, _, name, _ in relative_links(markdown_lines(index))
        if name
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
