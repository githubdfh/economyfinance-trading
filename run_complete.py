#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
启动脚本 - 完整版（complete）

执行完整的抓取、分析、导出流程。
适用于：
- 日常自动化运行
- 生成利好公司报表
- 交易信号捕捉

用法:
  python run_complete.py               # 完整流程：抓取+分析+导出
  python run_complete.py --debug       # 调试模式
  python run_complete.py --rules       # 强制使用规则分析（不用LLM）
  python run_complete.py --llm         # 强制使用LLM分析

输出:
  - output/news/*.jsonl  - 原始 JSONL 数据
  - output/read/*.xlsx   - 转换后的 Excel 文件
  - 数据/财经资讯_*.xlsx - 利好分析报表
"""
import asyncio
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent))

from scheduler import SignalCollector
from utils.logger import setup_logger


def main():
    parser = argparse.ArgumentParser(
        description="股票交易信号收集系统 - 完整版（抓取+分析）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python run_complete.py               # 完整流程
  python run_complete.py --debug       # 调试模式
  python run_complete.py --rules       # 使用规则分析（快速，无需API）
  python run_complete.py --llm         # 使用LLM分析（需配置API Key）
        """
    )
    parser.add_argument("--config", default="config.yaml", help="配置文件路径")
    parser.add_argument("--debug", action="store_true", help="调试模式")

    # 分析模式选择
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument("--rules", action="store_true",
                            help="强制使用规则分析模式（无需API）")
    mode_group.add_argument("--llm", action="store_true",
                            help="强制使用LLM分析模式")

    args = parser.parse_args()

    if args.debug:
        setup_logger(level="DEBUG")

    config_path = Path(__file__).parent / args.config

    collector = SignalCollector(config_path=str(config_path))

    # 完整版：执行分析
    collector.with_analysis = True

    # 命令行参数覆盖配置文件的分析模式
    if args.rules:
        collector.config["benefit_analysis"]["mode"] = "rules"
    elif args.llm:
        collector.config["benefit_analysis"]["mode"] = "llm"

    asyncio.run(_run(collector))


async def _run(collector: SignalCollector):
    await collector.init()
    collector.setup_spiders()
    await collector.start()


if __name__ == "__main__":
    main()