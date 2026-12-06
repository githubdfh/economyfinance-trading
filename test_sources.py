"""
单源测试脚本 - 单独测试每个数据源是否能正常抓取
用法: python test_sources.py [source_id]
"""
import asyncio
import sys
from pathlib import Path

# 把项目根加入路径
sys.path.insert(0, str(Path(__file__).parent))

from loguru import logger

from spiders import SPIDER_MAP
from utils.logger import setup_logger
from utils.http_client import HttpClient


async def test_source(source_id: str):
    """测试单个数据源"""
    spider_cls = SPIDER_MAP.get(source_id)
    if not spider_cls:
        logger.error(f"未知数据源: {source_id}")
        logger.info(f"可用数据源: {', '.join(SPIDER_MAP.keys())}")
        return

    logger.info(f"{'='*50}")
    logger.info(f"测试数据源: {source_id}")
    logger.info(f"{'='*50}")

    http = HttpClient(timeout=15, max_retries=2)
    spider = spider_cls(config={"channels": ["telegraph", "live", "flash", "news_flash", "kuaixun"]}, http=http)

    try:
        items = await spider.fetch()
        logger.info(f"抓取成功！共获取 {len(items)} 条消息")

        if items:
            logger.info(f"\n最新 5 条:")
            for i, item in enumerate(items[:5]):
                logger.info(f"  {i+1}. [{item.importance_label}] {item.title[:60]}")
                logger.info(f"     时间: {item.publish_datetime.strftime('%Y-%m-%d %H:%M:%S') if item.publish_time else '未知'}")
                logger.info(f"     来源ID: {item.id}")
                if item.related_stocks:
                    logger.info(f"     关联股票: {item.related_stocks}")
                if item.tags:
                    logger.info(f"     标签: {item.tags}")
                logger.info(f"     链接: {item.url}")
                logger.info("")
        else:
            logger.warning("未获取到任何数据，可能的原因：")
            logger.warning("  1. 接口已变更，需要重新抓包")
            logger.warning("  2. 网络问题或被反爬拦截")
            logger.warning("  3. 需要添加 headers / cookies")

    except Exception as e:
        logger.error(f"抓取失败: {e}")
        import traceback
        traceback.print_exc()
    finally:
        await spider.stop()


async def test_all():
    """测试所有数据源"""
    for source_id in SPIDER_MAP:
        await test_source(source_id)
        print()


if __name__ == "__main__":
    setup_logger(level="INFO")

    if len(sys.argv) > 1:
        source = sys.argv[1]
        asyncio.run(test_source(source))
    else:
        print("用法: python test_sources.py <source_id>")
        print(f"可用数据源: {', '.join(SPIDER_MAP.keys())}")
        print("示例: python test_sources.py jin10")
        print()
        print("不加参数时显示此帮助。如需测试全部，请运行: python test_sources.py all")
