"""Read only the registered carry aggregates, with a separate opt-in local demo mode."""

import argparse
import contextlib
import io
import logging
import sys
from pathlib import Path

from dota_items.storage import inside, json_bytes
from dota_items.workflow import carry_macro


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="核对一号位发育与支援的证据范围。默认只读原开发组公开汇总。"
    )
    parser.add_argument("--fixture", action="store_true", help="仅在授权工作区核查单场测试录像")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--html", action="store_true", help="输出离线阅读页")
    modes.add_argument("--check", action="store_true", help="比对源码指纹、匿名汇总与公开页")
    args = parser.parse_args(argv)
    if args.check and args.fixture:
        parser.error("单场结果只保留在工作区，不能用公开汇总做基准。")
    try:
        root = carry_macro.ROOT
        if Path(__file__).absolute() != inside(root, "scripts/review_carry_macro.py"):
            raise ValueError("Different checkout")
        public = carry_macro.public()
        local = None
        if args.fixture:
            # Check the registered source closure before the opt-in decoder touches local bytes.
            carry_macro.verify(public)
            level = logging.root.manager.disable
            logging.disable(logging.CRITICAL)
            try:
                with (
                    contextlib.redirect_stdout(io.StringIO()),
                    contextlib.redirect_stderr(io.StringIO()),
                ):
                    local = carry_macro.local()
            finally:
                logging.disable(level)
        if args.html:
            from dota_items.workflow.carry_macro_report import render

            output = render(public, local).encode()
        elif args.check:
            carry_macro.verify(public)
            output = "已复核 6 份公开输入、源码指纹、匿名汇总与离线页。\n".encode()
        else:
            output = json_bytes(local if args.fixture else public)
    except Exception:
        # A decoder exception can carry a match ID, player name or packet content.
        print("未通过核对，请检查登记的汇总、解析环境或本地文件。", file=sys.stderr)
        return 1
    sys.stdout.buffer.write(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
