"""Read the synthetic review or, by explicit opt-in, verify the original workspace sample."""

import argparse
import contextlib
import io
import logging
import sys
from pathlib import Path

from dota_items.storage import inside, json_bytes
from dota_items.workflow import carry_recovery
from dota_items.workflow.carry_recovery_notes import notebook
from dota_items.workflow.carry_recovery_report import render


def main(argv=None):
    parser = argparse.ArgumentParser(
        allow_abbrev=False,
        description="核对交战后继续留场与恢复发育的条件。默认只输出独立构造练习的 JSON。",
    )
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--html", action="store_true", help="输出构造练习的离线页")
    modes.add_argument("--text", action="store_true", help="输出构造练习的文字复盘")
    modes.add_argument("--check", action="store_true", help="复算练习、页面与公开清单")
    modes.add_argument(
        "--fixture",
        action="store_true",
        help="仅限单独获准在原工作区重解析同一场。一次观察生成两份本地匿名复盘。",
    )
    args = parser.parse_args(argv)
    try:
        if Path(__file__).absolute() != inside(
            carry_recovery.ROOT, "scripts/review_carry_recovery.py"
        ):
            raise ValueError("Different checkout")
        if args.fixture:
            previous = logging.root.manager.disable
            logging.disable(logging.CRITICAL)
            try:
                with (
                    contextlib.redirect_stdout(io.StringIO()),
                    contextlib.redirect_stderr(io.StringIO()),
                ):
                    carry_recovery.local()
            finally:
                logging.disable(previous)
            output = "已在工作区核对连续发育与交战后的恢复时机，匿名结果只保存在本地。\n".encode()
        elif args.check:
            carry_recovery.verify()
            output = (
                "构造输入、交战后逐秒判断与首次出手、文字说明、离线页和源码指纹均一致。\n".encode()
            )
        else:
            data = carry_recovery.public()
            if args.html:
                output = render(data).encode()
            elif args.text:
                output = notebook(data).encode()
            else:
                output = json_bytes(data)
    except Exception:
        print("核查未通过，请检查公开清单、登记材料、前序报告或受限目录。", file=sys.stderr)
        return 1
    sys.stdout.buffer.write(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
