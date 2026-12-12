#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
启动脚本 - 仅抓取版（incomplete）

仅执行数据抓取和存储，不做利好分析；JSONL 保存全量。
适用于：
- 快速获取原始数据
- 后续手动分析
- 数据备份

用法:
  python run_incomplete.py              # 仅抓取，不做分析
  python run_incomplete.py --debug      # 调试模式

输出:
  - output/news/*.jsonl  - 原始 JSONL 数据
  - output/incomplete/*.xlsx - 全量分类（含重要性列）
  - output/significant/*.xlsx - 重要性 >=3 分类（含重要性列）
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
        description="股票交易信号收集系统 - 仅抓取版",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python run_incomplete.py              # 仅抓取当天数据
  python run_incomplete.py --debug      # 调试模式运行
        """
    )
    parser.add_argument("--config", default="config.yaml", help="配置文件路径")
    parser.add_argument("--debug", action="store_true", help="调试模式")

    args = parser.parse_args()

    if args.debug:
        setup_logger(level="DEBUG")

    config_path = Path(__file__).parent / args.config

    collector = SignalCollector(config_path=str(config_path), debug=args.debug)

    # 仅抓取模式：不做利好分析，但保留重要性分级列
    collector.with_analysis = False
    collector.with_importance = True
    collector.read_output_dir = "./output/incomplete"
    collector.export_targets = [
        {"name": "incomplete", "output_dir": "./output/incomplete",
         "include_importance": True, "min_importance": 1,
         "suffix": "_incomplete"},
        {"name": "significant", "output_dir": "./output/significant",
         "include_importance": True, "min_importance": 3,
         "suffix": "_significant"},
    ]

    asyncio.run(_run(collector))


async def _run(collector: SignalCollector):
    await collector.init()
    collector.setup_spiders()
    await collector.start()


if __name__ == "__main__":
    main()
