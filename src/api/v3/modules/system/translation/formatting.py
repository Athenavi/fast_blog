"""本地化格式化：数字、货币、相对时间、时区与 locale 视图（纯函数）。"""

from __future__ import annotations
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from src.api.v3.core.exceptions import NotFoundError
from .constants import (
    LOCALE_INFO,
    RELATIVE_TEXTS,
)




# ---------------------------------------------------------------- 本地化格式化
def format_number(number: Any, number_format: dict[str, str], decimals: int = 2) -> str:
    """按区域格式化数字（千位/小数分隔符；**纯函数**，照搬 v2 ``_format_number``）"""
    thousands = number_format.get("thousands", ",")
    decimal = number_format.get("decimal", ".")
    value = float(number)
    if decimals <= 0:
        integer_part = str(int(round(value)))
        decimal_part = ""
    else:
        integer_part, decimal_part = f"{value:.{decimals}f}".split(".")
        decimal_part = decimal + decimal_part
    sign = "-" if integer_part.startswith("-") else ""
    digits = integer_part.lstrip("-+")
    groups = [digits[::-1][i:i + 3] for i in range(0, len(digits), 3)]
    formatted_int = sign + thousands.join(groups)[::-1]
    return formatted_int + decimal_part




def format_currency(amount: Any, locale: str, currency_code: str | None = None) -> dict[str, Any]:
    """按区域格式化货币（**纯函数**），返回文本 + 代码 + 位置"""
    info = LOCALE_INFO.get(locale, LOCALE_INFO["en-US"])
    symbol = info["currency_symbol"]
    code = currency_code or info["currency_code"]
    text = format_number(amount, info["number_format"], 2)
    if info["currency_position"] == "after":
        rendered = f"{text} {symbol}"
    else:
        rendered = f"{symbol}{text}"
    return {"text": rendered, "symbol": symbol, "code": code, "position": info["currency_position"]}




def format_relative_time(dt: datetime, locale: str, now: datetime | None = None) -> str:
    """相对时间（**纯函数**，照搬 v2 ``format_relative_time`` 的分档）"""
    texts = RELATIVE_TEXTS.get(locale, RELATIVE_TEXTS["en-US"])
    reference = now or datetime.now(timezone.utc)
    seconds = int((reference - dt).total_seconds())
    if seconds < 60:
        return texts["just_now"]
    if seconds < 3600:
        return f"{seconds // 60}{texts['minute']}"
    if seconds < 86400:
        return f"{seconds // 3600}{texts['hour']}"
    if seconds < 604800:
        return f"{seconds // 86400}{texts['day']}"
    if seconds < 2592000:
        return f"{seconds // 604800}{texts['week']}"
    if seconds < 31536000:
        return f"{seconds // 2592000}{texts['month']}"
    return f"{seconds // 31536000}{texts['year']}"




def _to_timezone(dt: datetime, timezone_name: str) -> datetime:
    """把（可能无时区的）时间转到目标时区；无时区按 UTC 处理，失败回退原值（纯函数）"""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    try:
        return dt.astimezone(ZoneInfo(timezone_name))
    except (ZoneInfoNotFoundError, ValueError):
        return dt




def localize(dt: datetime, locale: str, timezone_name: str | None = None,
             now: datetime | None = None) -> dict[str, Any]:
    """按区域格式化一个时间点（**纯函数**）：日期 / 时间 / 日期时间 / 相对时间 + 区域信息"""
    info = LOCALE_INFO.get(locale, LOCALE_INFO["en-US"])
    tz_name = timezone_name or info["timezone"]
    local_dt = _to_timezone(dt, tz_name)
    reference = now or datetime.now(local_dt.tzinfo or timezone.utc)
    return {
        "locale": locale,
        "timezone": tz_name,
        "date": local_dt.strftime(info["date_format"]),
        "time": local_dt.strftime(info["time_format"]),
        "datetime": local_dt.strftime(info["datetime_format"]),
        "relative": format_relative_time(dt, locale, now=reference),
        "first_day_of_week": info["first_day_of_week"],
        "currency": {
            "symbol": info["currency_symbol"],
            "code": info["currency_code"],
            "position": info["currency_position"],
        },
        "number_format": dict(info["number_format"]),
    }




def locale_public_view(locale: str) -> dict[str, Any]:
    """区域的对外视图（含时区/货币/格式），未知区域抛 ``NotFoundError``（纯函数）"""
    info = LOCALE_INFO.get(locale)
    if info is None:
        raise NotFoundError(f"未知的区域「{locale}」")
    return {
        "locale": locale,
        "timezone": info["timezone"],
        "first_day_of_week": info["first_day_of_week"],
        "currency": {
            "symbol": info["currency_symbol"],
            "code": info["currency_code"],
            "position": info["currency_position"],
        },
        "formats": {
            "date": info["date_format"],
            "datetime": info["datetime_format"],
            "time": info["time_format"],
            "number": dict(info["number_format"]),
        },
    }
