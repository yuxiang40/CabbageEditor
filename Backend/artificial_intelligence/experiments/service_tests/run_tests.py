#!/usr/bin/env python3
"""
测试运行脚本

提供便捷的测试运行命令，支持多种运行模式。

目录结构:
    service_tests/
    ├── fixtures/          # 可复用测试组件
    ├── image/             # 图像服务测试
    ├── video/             # 视频服务测试
    ├── music/             # 音乐服务测试
    ├── speech/            # 语音服务测试
    ├── text/              # 文本服务测试
    ├── common/            # 通用测试 (JSON结构、错误处理、业务流程)
    ├── integrated/        # 综合服务测试
    ├── stress/            # 压力测试
    ├── conftest.py        # pytest 配置
    └── run_tests.py       # 本脚本

使用方法:
    # 运行所有测试
    python run_tests.py

    # 运行快速测试（排除慢速测试）
    python run_tests.py --fast

    # 只运行并发测试
    python run_tests.py --concurrent

    # 只运行边界测试
    python run_tests.py --boundary

    # 只运行压力测试
    python run_tests.py --stress

    # 只运行图像服务测试
    python run_tests.py --image

    # 运行特定目录
    python run_tests.py common/
    python run_tests.py image/ video/

    # 生成 HTML 报告
    python run_tests.py --html

    # 生成覆盖率报告
    python run_tests.py --coverage

    # 并行运行测试（需要 pytest-xdist）
    python run_tests.py --parallel
"""

import argparse
import subprocess
import sys
from datetime import datetime
from pathlib import Path


def get_test_dir() -> Path:
    """获取测试目录"""
    return Path(__file__).parent


def check_plugin_available(plugin_name: str) -> bool:
    """检查 pytest 插件是否可用"""
    try:
        import importlib
        importlib.import_module(plugin_name.replace("-", "_"))
        return True
    except ImportError:
        return False


def run_pytest(args: list) -> int:
    """运行 pytest"""
    cmd = [sys.executable, "-m", "pytest"] + args
    print(f"执行命令: {' '.join(cmd)}")
    print("-" * 60)
    return subprocess.run(cmd, cwd=str(get_test_dir())).returncode


def main():
    parser = argparse.ArgumentParser(
        description="AI 服务测试运行器",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
    python run_tests.py                    # 运行所有测试
    python run_tests.py --fast             # 快速测试（排除慢速测试）
    python run_tests.py --concurrent       # 只运行并发测试
    python run_tests.py --image --boundary # 图像服务边界测试
    python run_tests.py --html --coverage  # 生成报告
        """,
    )

    # 测试类型选项
    type_group = parser.add_argument_group("测试类型")
    type_group.add_argument(
        "--fast",
        "-f",
        action="store_true",
        help="快速测试（排除 slow 和 stress 标记的测试）",
    )
    type_group.add_argument(
        "--concurrent", "-c", action="store_true", help="只运行并发测试"
    )
    type_group.add_argument(
        "--boundary", "-b", action="store_true", help="只运行边界测试"
    )
    type_group.add_argument(
        "--stress", "-s", action="store_true", help="只运行压力测试"
    )

    # 服务类型选项
    service_group = parser.add_argument_group("服务类型")
    service_group.add_argument(
        "--image", "-i", action="store_true", help="只运行图像服务测试"
    )
    service_group.add_argument(
        "--video", action="store_true", help="只运行视频服务测试"
    )
    service_group.add_argument(
        "--music", action="store_true", help="只运行音乐服务测试"
    )
    service_group.add_argument(
        "--speech", action="store_true", help="只运行语音服务测试"
    )
    service_group.add_argument("--text", action="store_true", help="只运行文本服务测试")

    # 报告选项
    report_group = parser.add_argument_group("报告选项")
    report_group.add_argument(
        "--html", action="store_true", help="生成 HTML 报告（需要 pytest-html）"
    )
    report_group.add_argument(
        "--coverage",
        "--cov",
        action="store_true",
        help="生成覆盖率报告（需要 pytest-cov）",
    )
    report_group.add_argument(
        "--junit", action="store_true", help="生成 JUnit XML 报告"
    )

    # 执行选项
    exec_group = parser.add_argument_group("执行选项")
    exec_group.add_argument(
        "--parallel",
        "-p",
        action="store_true",
        help="并行运行测试（需要 pytest-xdist）",
    )
    exec_group.add_argument(
        "--workers", "-w", type=int, default=4, help="并行工作进程数（默认: 4）"
    )
    exec_group.add_argument(
        "--verbose",
        "-v",
        action="count",
        default=0,
        help="增加输出详细度（可多次使用）",
    )
    exec_group.add_argument("--quiet", "-q", action="store_true", help="减少输出")
    exec_group.add_argument(
        "--failfast", "-x", action="store_true", help="第一个失败后停止"
    )
    exec_group.add_argument(
        "--last-failed", "--lf", action="store_true", help="只运行上次失败的测试"
    )

    # 其他选项
    parser.add_argument(
        "--dry-run", action="store_true", help="只显示将要运行的命令，不实际执行"
    )
    parser.add_argument("tests", nargs="*", help="指定要运行的测试文件或测试用例")

    args = parser.parse_args()

    # 构建 pytest 参数
    pytest_args = []

    # 详细度
    if args.verbose:
        pytest_args.append("-" + "v" * (args.verbose + 1))
    else:
        pytest_args.append("-v")

    if args.quiet:
        pytest_args.append("-q")

    # 测试标记过滤
    markers = []

    if args.fast:
        markers.append("not slow and not stress")

    if args.concurrent:
        markers.append("concurrent")

    if args.boundary:
        markers.append("boundary")

    if args.stress:
        markers.append("stress")

    # 服务类型过滤
    service_markers = []
    if args.image:
        service_markers.append("image")
    if args.video:
        service_markers.append("video")
    if args.music:
        service_markers.append("music")
    if args.speech:
        service_markers.append("speech")
    if args.text:
        service_markers.append("text")

    if service_markers:
        markers.append("(" + " or ".join(service_markers) + ")")

    if markers:
        pytest_args.extend(["-m", " and ".join(markers)])

    # 报告选项
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    reports_dir = get_test_dir() / "reports"

    if args.html:
        if check_plugin_available("pytest_html"):
            reports_dir.mkdir(exist_ok=True)
            pytest_args.extend(
                [f"--html={reports_dir}/report_{timestamp}.html", "--self-contained-html"]
            )
        else:
            print("⚠️  pytest-html 插件未安装，跳过 HTML 报告生成")
            print("   安装命令: pip install pytest-html")

    if args.coverage:
        if check_plugin_available("pytest_cov"):
            pytest_args.extend(
                [
                    "--cov=Backend.artificial_intelligence.service",
                    "--cov-report=html:" + str(reports_dir / f"coverage_{timestamp}"),
                    "--cov-report=term-missing",
                ]
            )
        else:
            print("⚠️  pytest-cov 插件未安装，跳过覆盖率报告生成")
            print("   安装命令: pip install pytest-cov")

    if args.junit:
        reports_dir.mkdir(exist_ok=True)
        pytest_args.extend([f"--junitxml={reports_dir}/junit_{timestamp}.xml"])

    # 执行选项
    if args.parallel:
        if check_plugin_available("xdist"):
            pytest_args.extend(["-n", str(args.workers)])
        else:
            print("⚠️  pytest-xdist 插件未安装，跳过并行执行")
            print("   安装命令: pip install pytest-xdist")

    if args.failfast:
        pytest_args.append("-x")

    if args.last_failed:
        pytest_args.append("--lf")

    # 其他通用选项
    pytest_args.extend(
        [
            "--tb=short",
            "-ra",  # 显示所有非通过测试的简短摘要
        ]
    )

    # 指定测试文件
    if args.tests:
        pytest_args.extend(args.tests)

    # Dry run
    if args.dry_run:
        print("将要执行的命令:")
        print(f"  pytest {' '.join(pytest_args)}")
        return 0

    # 执行测试
    return run_pytest(pytest_args)


if __name__ == "__main__":
    sys.exit(main())
