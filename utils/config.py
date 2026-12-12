"""
配置加载工具
"""
from pathlib import Path
from typing import Any
import logging

import yaml


# 项目根目录（utils/ 的上一级）
PROJECT_ROOT = Path(__file__).resolve().parent.parent
logger = logging.getLogger(__name__)


def resolve_path(path: str | Path | None) -> str:
    """把配置里的相对路径统一按“项目根目录”解析。

    这样无论从哪个目录启动脚本（PyCharm、双击、任意 cmd），
    ./data、./logs、./output、./数据 都指向项目自己的目录，
    不会再因为移动过项目文件夹或工作目录不同而写错位置。
    空值保持原样（交给调用方使用默认逻辑）。
    """
    if path is None or str(path).strip() == "":
        return ""
    p = Path(str(path)).expanduser()
    if not p.is_absolute():
        p = PROJECT_ROOT / p
    return str(p)


def load_config(config_path: str | None = None) -> dict:
    """加载 YAML 配置文件（相对路径按项目根目录解析）"""
    if config_path is None:
        config_path = PROJECT_ROOT / "config.yaml"
    elif not Path(config_path).is_absolute():
        config_path = PROJECT_ROOT / config_path

    config_path = Path(config_path)
    if not config_path.exists():
        example = PROJECT_ROOT / "config.example.yaml"
        if example.exists() and config_path.name == "config.yaml":
            logger.warning(
                "未找到 %s，临时使用 %s；请复制一份并填入自己的 API Key",
                config_path, example,
            )
            config_path = example
        else:
            raise FileNotFoundError(
                f"配置文件不存在: {config_path}；"
                f"请先复制 config.example.yaml 为 config.yaml"
            )

    with open(config_path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    return cfg


def get_nested(cfg: dict, path: str, default: Any = None) -> Any:
    """按点分路径获取嵌套配置，如 'sources.jin10.enabled'"""
    keys = path.split(".")
    cur = cfg
    for k in keys:
        if isinstance(cur, dict) and k in cur:
            cur = cur[k]
        else:
            return default
    return cur
