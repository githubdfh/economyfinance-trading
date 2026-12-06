"""
日志配置 - 使用 loguru
"""
import sys
from pathlib import Path

from loguru import logger


def setup_logger(level: str = "INFO", log_file: str | None = None,
                 rotation: str = "10 MB", retention: str = "30 days"):
    """配置全局日志"""
    # 移除默认处理器
    logger.remove()

    # 控制台输出
    logger.add(
        sys.stderr,
        level=level,
        # 控制台也带完整日期：批量窗口会跨多个自然日，只有 HH:mm:ss 无法判断
        # 某条资讯到底属于周五、周六还是周日。
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level:<7}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan> - <level>{message}</level>",
        enqueue=False,
    )

    # 文件输出
    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        logger.add(
            str(log_path),
            level=level,
            rotation=rotation,
            retention=retention,
            format="{time:YYYY-MM-DD HH:mm:ss} | {level:<7} | {name}:{function} - {message}",
            enqueue=False,
            encoding="utf-8",
        )

    return logger
