"""Read the synthetic review or, by explicit opt-in, verify the original workspace sample."""

import argparse
import contextlib
import io
import logging
import sys
from pathlib import Path

from dota_items.storage import inside, json_bytes
from dota_items.workflow import carry_pace
from dota_items.workflow.carry_pace_notes import notebook
from dota_items.workflow.carry_pace_report import render


def main(argv=None):
    parser = argparse.ArgumentParser(
        allow_abbrev=False,
        description="核对整段发育中两笔实收之间的时间去向。默认只输出独立构造练习的 JSON。",
    )
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--html", action="store_true", help="输出构造练习的离线页")
    modes.add_argument("--text", action="store_true", help="输出构造练习的文字复盘")
    modes.add_argument("--check", action="store_true", help="复算练习、页面与公开清单")
    modes.add_argument(
        "--fixture",
        action="store_true",
        help="限已获许可的原工作区重解析同一份登记样本。匿名结果只写本地。",
    )
    args = parser.parse_args(argv)
    try:
        if Path(__file__).absolute() != inside(carry_pace.ROOT, "scripts/review_carry_pace.py"):
            raise ValueError("Different checkout")
        if args.fixture:
            previous = logging.root.manager.disable
            logging.disable(logging.CRITICAL)
            try:
                with (
                    contextlib.redirect_stdout(io.StringIO()),
                    contextlib.redirect_stderr(io.StringIO()),
                ):
                    carry_pace.local()
            finally:
                logging.disable(previous)
            output = "已在工作区核对一号位的连续发育和收款间隔，匿名结果只保存在本地。\n".encode()
        elif args.check:
            carry_pace.verify()
            output = "构造输入、发育时间线与收款间隔、文字说明、离线页和源码指纹均一致。\n".encode()
        else:
            data = carry_pace.public()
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
