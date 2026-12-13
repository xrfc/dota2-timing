"""Check launch evidence or run the separate synthetic-credit example without archives."""

import argparse
import sys

from dota_items.storage import json_bytes
from dota_items.workflow import carry_motion


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "mode",
        choices=("public", "pairing", "endpoints", "preflight", "development", "synthetic-credit"),
    )
    args = parser.parse_args()
    if args.mode == "synthetic-credit":
        from dota_items.workflow.attack_credit import examples

        sys.stdout.buffer.write(json_bytes(examples()))
        return
    try:
        if args.mode == "preflight":
            from dota_items.workflow.carry_motion_readiness import preflight

            report = preflight()
        elif args.mode == "pairing":
            report = carry_motion.pairing()
        elif args.mode == "endpoints":
            report = carry_motion.endpoints()
        else:
            report = carry_motion.public() if args.mode == "public" else carry_motion.development()
    except ImportError:
        parser.error("原逐包档案需要本项目的 zstandard 解压依赖。")
    except (OSError, ValueError, LookupError, TypeError, ArithmeticError, AttributeError):
        if args.mode == "endpoints":
            parser.error("请核对 003 到 006 的公开报告和两份 007 覆盖及竞争报告。")
        if args.mode == "pairing":
            parser.error("请核对 004、005、006 三份公开报告及其来源。")
        if args.mode == "public":
            parser.error("请核对 006 公开报告及其来源。")
        parser.error("未能核对原始资料。请用 preflight 查看各组缺档或校验状态。")
    sys.stdout.buffer.write(json_bytes(report))
    if args.mode == "preflight" and not report["ready"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
