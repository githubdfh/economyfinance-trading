"""
语言过滤工具 - 判断文本是否以中文为主

用于过滤掉英文为主的资讯，只保留中文内容。
"""
import re


# 中文字符 Unicode 范围
# 基本汉字 + 扩展A + 扩展B (常用字覆盖)
_CJK_RE = re.compile(r'[一-鿿㐀-䶿]')
# 可打印的 ASCII 字母数字（英文主体）
_ALNUM_RE = re.compile(r'[a-zA-Z0-9]')


def chinese_ratio(text: str) -> float:
    """
    计算文本中的中文字符占比。

    返回 0.0 ~ 1.0 之间的比例。
    分母为"中文字符 + 英文字母数字"的总数（忽略标点、空格、符号等）。
    """
    if not text:
        return 0.0

    cjk_count = len(_CJK_RE.findall(text))
    alnum_count = len(_ALNUM_RE.findall(text))
    total = cjk_count + alnum_count

    if total == 0:
        return 0.0

    return cjk_count / total


def is_chinese_dominant(text: str, threshold: float = 0.3) -> bool:
    """
    判断文本是否以中文为主。

    参数:
        text: 待检测文本
        threshold: 中文占比阈值，默认 0.3（即 30% 以上判定为中文为主）

    返回:
        True = 中文为主，保留；False = 非中文为主，过滤
    """
    if not text:
        return False
    return chinese_ratio(text) >= threshold


def is_news_chinese(title: str, content: str, threshold: float = 0.3) -> bool:
    """
    判断一条资讯是否为中文资讯。

    综合标题和内容判断，只要标题或内容其中一个中文占比达标就算中文资讯
    （有些资讯标题是英文但内容是中文，或者反过来）。
    """
    combined = (title or "") + " " + (content or "")
    if is_chinese_dominant(combined, threshold):
        return True

    # 标题单独判断（标题短，阈值略低）
    if title and is_chinese_dominant(title, max(threshold * 0.7, 0.2)):
        return True

    return False
