"""
数据库查询工具 - 查看已抓取的数据

用法:
  python query_db.py                     # 查看最近24小时的重要新闻
  python query_db.py --hours 6           # 查看最近6小时
  python query_db.py --source cls        # 只看财联社
  python query_db.py --importance 3      # 重要性 >= 3
  python query_db.py --stats             # 查看统计
"""
import argparse
import asyncio
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from storage.sqlite_storage import SQLiteStorage


async def query(hours: int, source: str, min_importance: int, limit: int,
                show_reason: bool = False):
    storage = SQLiteStorage()
    # 确保旧库已补齐 importance_reason 等字段，避免 SELECT 缺列
    await storage.init_db()
    news = await storage.query_recent(
        hours=hours,
        source=source or None,
        min_importance=min_importance,
        limit=limit,
    )

    print(f"\n最近 {hours} 小时的新闻（共 {len(news)} 条，显示前 {limit} 条）:")
    print("=" * 80)

    for item in news:
        ts = datetime.fromtimestamp(item["publish_time"]).strftime("%m-%d %H:%M:%S") if item["publish_time"] else "?"
        if item.get("importance_band") == "RED":
            stars = "红旗"
        else:
            stars = "★" * item["importance"] + "☆" * (5 - item["importance"])
        mark = "[M]" if item.get("is_multi") else ""
        source_tag = f"[{item['source_name']}]{mark}"
        title = item["title"][:60] if item["title"] else item["content"][:60]
        print(f"{source_tag:<8} {ts} {stars} {title}")
        if show_reason:
            print(f"    依据: {item.get('importance_reason') or '（历史记录无）'}")

    print("=" * 80)


def show_stats():
    storage = SQLiteStorage()
    stats = storage.stats()
    print(f"\n数据库统计:")
    print(f"  总记录数: {stats['total']}")
    print(f"  各源分布:")
    for source, count in stats["by_source"].items():
        print(f"    {source}: {count} 条")
    print()


def main():
    parser = argparse.ArgumentParser(description="查询已抓取的新闻数据")
    parser.add_argument("--hours", type=int, default=24, help="查询最近N小时（默认24）")
    parser.add_argument("--source", type=str, default="", help="按来源过滤（jin10/cls/eastmoney/...）")
    parser.add_argument("--importance", type=int, default=0, help="最低重要性等级（0-5）")
    parser.add_argument("--limit", type=int, default=50, help="显示条数（默认50）")
    parser.add_argument("--reason", action="store_true", help="显示重要性判定依据")
    parser.add_argument("--stats", action="store_true", help="只显示统计信息")
    args = parser.parse_args()

    if args.stats:
        show_stats()
    else:
        asyncio.run(query(args.hours, args.source, args.importance, args.limit,
                          show_reason=args.reason))


if __name__ == "__main__":
    main()
