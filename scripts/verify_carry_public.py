"""Verify published carry summaries, registered metrics or anonymous resource evidence."""

import argparse
import sys
from hashlib import sha256
from pathlib import Path

from dota_items.data.lane_forecast_bounds import audit
from dota_items.data.source_io import parse_source_json, read_source_bytes
from dota_items.storage import inside, json_bytes

SCOPE = "只核对开局、补刀与交汇的五份公开汇总，不读取逐例档案或重新训练。"
OPENING = "原 140 场开局开发组"
CLOUD = "云端 30 场开发组"
REPORTS = (
    "lane-forecast-001.json",
    "carry-calibration-004.json",
    "carry-attribution-005.json",
    "carry-clock-006.json",
    "carry-motion-coverage-007.json",
    "carry-competition-007.json",
    "lane-forecast-pilot-001.json",
    "wave-state-ablation-001.json",
    "wave-pilot-bounds-003.json",
    "wave-metrics-003.json",
)


def _checks():
    from dota_items.workflow import carry_motion, lane_forecast_study, wave_geometry

    script = Path(__file__).absolute()
    root = script.parent.parent
    if not (
        root == lane_forecast_study.ROOT == wave_geometry.ROOT == carry_motion.cohort.REPO
        and script == inside(root, "scripts/verify_carry_public.py")
        and script.is_file()
    ):
        raise ValueError("Different script and workflow checkouts")
    # Validate every location before reading the first report. Each existing
    # public reader still performs its own source and content checks.
    inputs = ["configs/replay/lane-forecast-001.json", *(f"docs/acceptance/{n}" for n in REPORTS)]
    if not all(inside(root, name).is_file() for name in inputs):
        raise ValueError("Expected regular public inputs")

    def opening():
        # Keep the original report shape, but hash and parse the same snapshot.
        protocol = read_source_bytes(root / inputs[0])
        if sha256(protocol).hexdigest() != lane_forecast_study.PLAN:
            raise ValueError("Lane forecast protocol changed")
        return {
            "protocol": lane_forecast_study.PLAN,
            "basis": "published counts only",
            **audit(parse_source_json(protocol)),
        }

    def compare(load, name):
        result = load()
        expected = root / "docs/acceptance" / name
        if json_bytes(result) != read_source_bytes(expected):
            raise ValueError("Public report differs")

    return (
        (
            OPENING,
            "八秒判断和整波交汇的准确率与界限",
            "公开计数复算",
            lambda: compare(opening, "lane-forecast-001.json"),
        ),
        (
            CLOUD,
            "远程普攻发射的可计分率",
            "公开计数复算",
            lambda: compare(carry_motion.public, "carry-motion-coverage-007.json"),
        ),
        (
            CLOUD,
            "发射窗和伤害窗的竞争数量界限",
            "公开计数复算",
            lambda: compare(carry_motion.pairing, "carry-competition-007.json"),
        ),
        (
            CLOUD,
            "交汇回收漏判的数量界限",
            "公开计数复算",
            lambda: wave_geometry.verify("public", wave_geometry.public()),
        ),
        (
            CLOUD,
            "交汇准确率和校准误差",
            "公开分箱复算与指标对账",
            lambda: wave_geometry.verify("metrics", wave_geometry.metrics()),
        ),
    )


def main():
    parser = argparse.ArgumentParser(description="默认核对五份公开汇总。其他选项各自独立运行。")
    options = parser.add_mutually_exclusive_group()
    options.add_argument(
        "--metrics", action="store_true", help="另行核对已登记的开发指标、来源和文档表格。"
    )
    options.add_argument(
        "--resources", action="store_true", help="仅核对过渡期匿名槽位和资源证据汇总。"
    )
    args = parser.parse_args()
    if args.resources:
        from dota_items.workflow import transition_resources

        try:
            raw = json_bytes(transition_resources.public_resources(__file__))
        except (OSError, ValueError, LookupError, TypeError, AttributeError, RuntimeError):
            parser.error("公开资源核对失败。请核对同一份仓库的原始匿名回执和摘要。")
        sys.stdout.buffer.write(raw)
        return
    if args.metrics:
        from dota_items.workflow import carry_public_metrics

        try:
            raw = json_bytes(carry_public_metrics.report(__file__))
        except carry_public_metrics.PublicMismatch as exc:
            parser.error(f"公开指标核对失败。{exc}")
        except (
            OSError,
            ValueError,
            LookupError,
            TypeError,
            ArithmeticError,
            AttributeError,
            RuntimeError,
        ):
            parser.error("公开指标核对失败。请核实原始回执、来源摘要和对应文档表格。")
        sys.stdout.buffer.write(raw)
        return
    try:
        checks = _checks()
    except ImportError:
        parser.error("请在 Linux 或 WSL 中使用已安装项目基础依赖的环境。")
    except (OSError, ValueError, RuntimeError):
        parser.error("未能核对目录。请在同一份仓库中使用原脚本、源码和完整的公开文件。")

    stages = []
    for cohort, name, category, check in checks:
        try:
            check()
        except (OSError, ValueError, LookupError, TypeError, ArithmeticError, AttributeError):
            parser.error(f"未能核对「{name}」，请检查对应的公开来源和已发布报告。")
        stages.append({"cohort": cohort, "name": name, "category": category})

    report = {"stage_count": len(stages), "stages": stages, "scope": SCOPE}
    sys.stdout.buffer.write(json_bytes(report))


if __name__ == "__main__":
    main()
