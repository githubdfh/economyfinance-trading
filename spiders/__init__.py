from .base import BaseSpider
from .jin10 import Jin10Spider
from .cls import CLSSpider
from .eastmoney import EastMoneySpider
from .gelonghui import GelonghuiSpider
from .ths import THSSpider
from .stcn import STCNSpider

__all__ = [
    "BaseSpider",
    "Jin10Spider",
    "CLSSpider",
    "EastMoneySpider",
    "GelonghuiSpider",
    "THSSpider",
    "STCNSpider",
]

SPIDER_MAP = {
    "jin10": Jin10Spider,
    "cls": CLSSpider,
    "eastmoney": EastMoneySpider,
    "gelonghui": GelonghuiSpider,
    "ths": THSSpider,
    "stcn": STCNSpider,
}
