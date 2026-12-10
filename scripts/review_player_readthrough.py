"""Prepare or host the frozen single-participant reading on this checkout."""

import argparse
import hashlib
import json
import os
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile

from dota_items.workflow.review_player_scoring import blank_sheet, score_summary
from dota_items.workflow.review_player_selection import REPORT_ROOT, freeze_selection
from dota_items.workflow.review_player_server import make_player_server, original_server
from dota_items.workflow.review_player_session import ReadingSession

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / "reports/review-player-readthrough-20261210"
PACK = LOCAL / "pack"
RULES = ROOT / "configs/acceptance/review-player-readthrough.json"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_once(path, payload):
    """Atomically publish new bytes. Accept an identical interrupted preparation."""
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        temporary = Path(tmp.name)
        try:
            tmp.write(payload)
            tmp.flush()
            os.fsync(tmp.fileno())
            try:
                os.link(temporary, path)
            except FileExistsError:
                if path.read_bytes() != payload:
                    raise ValueError(f"已有文件内容不同：{path.name}") from None
        finally:
            temporary.unlink(missing_ok=True)


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def prepare():
    PACK.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not (PACK / "freeze.json").exists():
        freeze_selection(PACK)
        write_once(PACK / "rubric.json", RULES.read_bytes())
        write_once(
            PACK / "freeze.json",
            encoded({name: digest(PACK / name) for name in ("selection.json", "rubric.json")}),
        )
    state_files(LOCAL / "participant")


def state_files(directory):
    freeze = json.loads((PACK / "freeze.json").read_bytes())
    expected = {name: digest(PACK / name) for name in ("selection.json", "rubric.json")}
    if expected != freeze or expected["rubric.json"] != digest(RULES):
        raise ValueError("试读包或评分规则与冻结值不一致")
    identity = digest(PACK / "freeze.json")
    rules = json.loads((PACK / "rubric.json").read_bytes())
    cases = json.loads((PACK / "selection.json").read_bytes())["cases"]
    session = ReadingSession(directory, identity, [c["clip_id"] for c in cases])
    sheet = directory / "scorecard.json"
    if not sheet.exists():
        write_once(sheet, encoded(blank_sheet(identity, len(cases), rules)))
    return session, rules, identity, sheet


@contextmanager
def serve(directory, port):
    session, _, _, _ = state_files(directory)
    # Check the registered source identities again before starting a resumed reading.
    report = json.loads(
        (ROOT / "docs/acceptance/review-study-development-20261203.json").read_bytes()
    )
    for name in ("public", "export_manifest"):
        entry = report["report"][name]
        if digest(ROOT / entry["path"]) != entry["sha256"]:
            raise ValueError("原开发报告与登记摘要不一致")
    with original_server(REPORT_ROOT) as upstream:
        with make_player_server(port, session, upstream) as server:
            yield server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["prepare", "serve", "summary", "transcript"])
    parser.add_argument("--port", type=int, default=18764)
    parser.add_argument("--rehearsal", help="separate browser-check session name")
    args = parser.parse_args()
    directory = LOCAL / "participant"
    if args.rehearsal:
        if not args.rehearsal.isascii() or not args.rehearsal.isalnum():
            parser.error("演练名称使用 ASCII 字母或数字")
        directory = LOCAL / "browser-check" / args.rehearsal
    if args.command == "prepare":
        prepare()
    elif args.command == "serve":
        with serve(directory, args.port) as server:
            print(f"http://127.0.0.1:{server.server_port}/", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
    else:
        session, rules, identity, sheet = state_files(directory)
        records = session.transcript()
        if args.command == "summary":
            print(
                encoded(
                    score_summary(json.loads(sheet.read_bytes()), records, rules, identity)
                ).decode()
            )
        else:
            # Each snapshot is new. The transcript and the editable scorecard stay separate.
            snapshot = encoded(records)
            suffix = hashlib.sha256(snapshot).hexdigest()[:16]
            path = directory / f"transcript-{suffix}.json"
            write_once(path, snapshot)
            print(path.relative_to(ROOT))


if __name__ == "__main__":
    main()
