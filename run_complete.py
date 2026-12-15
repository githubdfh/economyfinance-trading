#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
启动脚本 - 完整版（complete）

执行完整的抓取、LLM 分析、导出流程。
适用于：
- 日常自动化运行
- 生成利好公司报表
- 交易信号捕捉

用法:
  python run_complete.py               # 完整流程：抓取+LLM分析+导出
  python run_complete.py --debug       # 调试模式
  python run_complete.py --reanalyze-hours 96  # 回填最近 96 小时

输出:
  - output/news/*.jsonl  - 原始 JSONL 数据
  - output/incomplete/*.xlsx - 全量分类（含重要性列）
  - output/significant/*.xlsx - 重要性 >=3 分类（含重要性列）
  - output/complete/raw/news_YYYYMMDD_raw.xlsx - LLM 未处理结果
  - output/complete/processed/news_YYYYMMDD_processed.xlsx - LLM 过滤后结果
"""
import asyncio
import argparse
from pathlib import Path
import sys

from loguru import logger

sys.path.insert(0, str(Path(__file__).parent))

from models import NewsItem
from scheduler import SignalCollector
from utils.logger import setup_logger


def main():
    parser = argparse.ArgumentParser(
        description="股票交易信号收集系统 - 完整版（抓取+LLM分析）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python run_complete.py               # 完整流程
  python run_complete.py --debug       # 调试模式
        """
    )
    parser.add_argument("--config", default="config.yaml", help="配置文件路径")
    parser.add_argument("--debug", action="store_true", help="调试模式")
    parser.add_argument(
        "--reanalyze-hours",
        type=float,
        default=0,
        help="不回抓，直接回填分析最近 N 小时的数据库资讯（例如 96）",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="回填分析最多读取多少条（0=不限制）",
    )

    args = parser.parse_args()

    if args.debug:
        setup_logger(level="DEBUG")

    config_path = Path(__file__).parent / args.config

    collector = SignalCollector(config_path=str(config_path), debug=args.debug)

    # 完整版：执行 LLM 分析，不输出/不依赖重要性分级
    collector.with_analysis = True
    collector.with_importance = False
    collector.allow_rules_fallback = False
    collector.read_output_dir = "./output/incomplete"
    collector.export_targets = [
        {"name": "incomplete", "output_dir": "./output/incomplete",
         "include_importance": True, "min_importance": 1,
         "suffix": "_incomplete"},
        {"name": "significant", "output_dir": "./output/significant",
         "include_importance": True, "min_importance": 3,
         "suffix": "_significant"},
    ]
    collector.config.setdefault("benefit_analysis", {})["mode"] = "llm"

    if args.reanalyze_hours > 0:
        asyncio.run(_reanalyze(collector, args.reanalyze_hours, args.limit))
    else:
        asyncio.run(_run(collector))


async def _run(collector: SignalCollector):
    await collector.init()
    collector.setup_spiders()
    await collector.start()


async def _reanalyze(collector: SignalCollector, hours: float, limit: int):
    """从数据库读取最近 N 小时资讯，重新跑 LLM 分析并导出报表。"""
    await collector.init()
    if collector.db_storage is None:
        logger.error("[回填分析] 未启用数据库存储，无法回填")
        return

    rows = await collector.db_storage.query_recent(
        hours=hours, limit=limit if limit > 0 else 100000, min_importance=0
    )
    logger.info(f"[回填分析] 读取最近 {hours:g} 小时数据库资讯: {len(rows)} 条")
    if not rows:
        logger.warning("[回填分析] 没有可分析的资讯")
        return

    items = []
    for r in rows:
        items.append(NewsItem(
            id=r["source_id"],
            source=r["source"],
            source_name=r["source_name"],
            title=r["title"] or "",
            content=r["content"] or "",
            url=r["url"] or "",
            publish_time=float(r["publish_time"] or 0),
            fetch_time=float(r["fetch_time"] or 0),
            category=r["category"] or "",
            channel=r["channel"] or "",
            importance=(int(r["importance"]) if r.get("importance") is not None else 2),
            importance_reason=r["importance_reason"] or "",
            importance_band=r.get("importance_band") or "",
            info_weight=float(r.get("info_weight") or 0),
            info_weight_band=r.get("info_weight_band") or "",
            info_weight_reason=r.get("info_weight_reason") or "",
            related_stocks=r["related_stocks"] or [],
            tags=r["tags"] or [],
            folded_sources=r.get("folded_sources") or [],
            folded_count=int(r.get("folded_count") or 0),
            is_multi_source=bool(r.get("is_multi")),
            is_breaking=bool(r.get("is_breaking")),
            content_hash=r.get("content_hash") or "",
        ))

    collector.collected_items = items
    # 显式 --limit 才截断；默认沿用配置（0=不限制）
    if limit > 0:
        collector.config.setdefault("llm", {})["max_analyze"] = limit
    ok = await collector._analyze_benefits()
    if not ok:
        logger.error("[回填分析] 利好分析失败，跳过报表导出，避免覆盖已有完整报表")
        return

    excel_cfg = dict(collector.config.get("output", {}).get("excel", {}) or {})
    if excel_cfg.get("enabled", True):
        collector._export_excel(excel_cfg)
    collector._cleanup_artifacts()


if __name__ == "__main__":
    main()
