#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
启动脚本 - 重要资讯版（significant）

抓取时 JSONL 保存全量，只在转换阶段生成显著分类：
- incomplete 分类：全量（含重要性列）；
- significant 分类：仅 >= 门槛（默认 3 星）。
- 不做利好公司分析（比 complete 轻）。

适用于：
- 只看重要/重大/超级资讯；
- 降低下游分析/阅读噪音；
- 盘中快速浏览。

用法:
  python run_significant.py                 # 默认保留 >=3 星
  python run_significant.py --min-importance 4
  python run_significant.py --debug

输出:
  - output/news/*.jsonl  - 本次新写入的全量记录
  - output/incomplete/*.xlsx - 全量分类（含重要性列）
  - output/significant/*.xlsx - 仅 >=门槛 的 Excel（含重要性列）
"""
import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from scheduler import SignalCollector
from utils.logger import setup_logger


def main():
    parser = argparse.ArgumentParser(
        description="股票交易信号收集系统 - 重要资讯版（>=3星）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python run_significant.py                    # 保留 3/4/5 星
  python run_significant.py --min-importance 4 # 只保留 4/5 星
  python run_significant.py --debug            # 调试模式
        """,
    )
    parser.add_argument("--config", default="config.yaml", help="配置文件路径")
    parser.add_argument("--debug", action="store_true", help="调试模式")
    parser.add_argument(
        "--min-importance",
        type=int,
        choices=(3, 4, 5),
        default=3,
        help="最低保留星级（默认 3；3 星以下丢弃）",
    )
    args = parser.parse_args()

    if args.debug:
        setup_logger(level="DEBUG")

    config_path = Path(__file__).parent / args.config
    collector = SignalCollector(config_path=str(config_path), debug=args.debug)

    # 不做利好分析，但保留重要性列
    collector.with_analysis = False
    collector.with_importance = True
    collector.read_output_dir = "./output/significant"
    collector.export_targets = [
        {"name": "incomplete", "output_dir": "./output/incomplete",
         "include_importance": True, "min_importance": 1,
         "suffix": "_incomplete"},
        {"name": "significant", "output_dir": "./output/significant",
         "include_importance": True, "min_importance": args.min_importance,
         "suffix": "_significant"},
    ]

    # JSONL 始终保存全量；门槛只作用于 significant 的 Excel 分类
    collector.importance_floor = 1

    asyncio.run(_run(collector))


async def _run(collector: SignalCollector):
    await collector.init()
    collector.setup_spiders()
    await collector.start()


if __name__ == "__main__":
    main()
