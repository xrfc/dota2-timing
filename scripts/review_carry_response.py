"""Review a synthetic response by default. Private output is never streamed to the terminal."""

import argparse
import contextlib
import io
import logging
import sys
from pathlib import Path

from dota_items.storage import inside, json_bytes
from dota_items.workflow import carry_response
from dota_items.workflow.carry_response_report import render


def main(argv=None):
    parser = argparse.ArgumentParser(
        allow_abbrev=False, description="一号位碰兵后如何接应队友。默认使用独立构造的练习。"
    )
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--html", action="store_true", help="输出构造练习离线页")
    modes.add_argument("--check", action="store_true", help="复算构造练习及公开源码指纹")
    modes.add_argument(
        "--fixture",
        action="store_true",
        help="仅限已有许可的原工作区。核对同一份测试录像，结果只写本地。",
    )
    args = parser.parse_args(argv)
    try:
        root = carry_response.ROOT
        if Path(__file__).absolute() != inside(root, "scripts/review_carry_response.py"):
            raise ValueError("Different checkout")
        if args.fixture:
            previous = logging.root.manager.disable
            logging.disable(logging.CRITICAL)
            try:
                with (
                    contextlib.redirect_stdout(io.StringIO()),
                    contextlib.redirect_stderr(io.StringIO()),
                ):
                    carry_response.local()
            finally:
                logging.disable(previous)
            output = "工作区内核对完毕，匿名结果仅保存在本地。\n".encode()
        elif args.check:
            carry_response.verify()
            output = "构造练习、离线页、文字说明和源码指纹均一致。\n".encode()
        else:
            data = carry_response.public()
            output = render(data).encode() if args.html else json_bytes(data)
    except Exception:
        print("未通过核对，请检查公开交付、解析环境、原始登记或受限输出目录。", file=sys.stderr)
        return 1
    sys.stdout.buffer.write(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
