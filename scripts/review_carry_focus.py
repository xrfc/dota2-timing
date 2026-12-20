"""Which decisions deserve a second look? Public exercises by default."""

import argparse
import contextlib
import io
import logging
import sys
from pathlib import Path

from dota_items.storage import inside, json_bytes
from dota_items.workflow import carry_focus as focus


def main(argv=None):
    parser = argparse.ArgumentParser(
        allow_abbrev=False, description="一号位每局短复盘，默认只输出独立构造练习。"
    )
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--check", action="store_true", help="复算公开练习、页面和输入清单")
    modes.add_argument("--html", action="store_true", help="输出公开离线页")
    modes.add_argument("--text", action="store_true", help="输出公开文字复盘")
    modes.add_argument(
        "--local",
        action="store_true",
        help="仅限授权的原工作区，从两份既有匿名报告生成短复盘，不读录像",
    )
    args = parser.parse_args(argv)
    try:
        if Path(__file__).absolute() != inside(focus.ROOT, "scripts/review_carry_focus.py"):
            raise ValueError("Different checkout")
        if args.local:
            previous = logging.root.manager.disable
            logging.disable(logging.CRITICAL)
            try:
                with (
                    contextlib.redirect_stdout(io.StringIO()),
                    contextlib.redirect_stderr(io.StringIO()),
                ):
                    focus.local()
            finally:
                logging.disable(previous)
            out = "已核对两份匿名报告，短复盘只保存在原工作区。\n".encode()
        elif args.check:
            focus.verify()
            out = "两组构造练习、逐秒对照、选题、文字、离线页和来源指纹一致。\n".encode()
        else:
            data = focus.public()
            if args.html:
                out = focus.render(data).encode()
            elif args.text:
                out = focus.notebook(data).encode()
            else:
                out = json_bytes(data)
    except Exception:
        print("复核失败。请检查公开清单、原工作区的匿名报告与受限目录。", file=sys.stderr)
        return 1
    sys.stdout.buffer.write(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
