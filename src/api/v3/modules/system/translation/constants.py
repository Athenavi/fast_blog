"""翻译模块的模块级常量：logger、DB key、状态集、默认语言、locale 元数据、导出格式。

集中一处，供本包内各能力模块 import —— 原先它们与 1600 行实现挤在同一个文件里。
"""

from __future__ import annotations
from typing import Any
from src.api.v3.core.logger import get_logger



logger = get_logger("system.translation")



# ================================================================== 存储键
BUNDLES_KEY = "translation.bundles"


MEMORY_KEY = "translation.memory"


LOCALES_KEY = "translation.locales"


SETTINGS_KEY = "translation.settings"



#: 模块默认设置（``translation.settings`` 缺项时的兜底）
DEFAULT_SETTINGS: dict[str, Any] = {
    "default_language": "en",
    "source_locale": "en",
    "similarity_threshold": 0.7,
}



#: 支持的导出/导入格式
SUPPORTED_FORMATS: tuple[str, ...] = ("json", "csv", "po", "xliff", "yaml")



#: 词条状态（对齐 v2 ``translation_manager`` 的 status 字段）
VALID_STATUSES: tuple[str, ...] = ("translated", "pending", "reviewed")



#: 进度里「已完成」的状态
_DONE_STATUSES = frozenset({"translated", "reviewed"})



#: 记忆库单次相似匹配最多返回条数（对齐 v2 ``MAX_SUGGESTIONS``）
MAX_MEMORY_SUGGESTIONS = 10


#: 记忆库默认相似度阈值（对齐 v2 ``DEFAULT_SIMILARITY_THRESHOLD``）
DEFAULT_SIMILARITY_THRESHOLD = 0.7


#: 进度返回的未翻译键上限（对齐 v2 ``get_language_progress`` 的 50）
MAX_UNTRANSLATED_KEYS = 50



#: 平台支持的语言（合并 v2 ``i18n_service`` 与 ``translation_manager`` 两份清单，取并集）
DEFAULT_LANGUAGES: list[dict[str, str]] = [
    {"code": "en", "name": "English", "native_name": "English", "direction": "ltr"},
    {"code": "zh-CN", "name": "Chinese (Simplified)", "native_name": "简体中文", "direction": "ltr"},
    {"code": "zh-TW", "name": "Chinese (Traditional)", "native_name": "繁體中文", "direction": "ltr"},
    {"code": "ja", "name": "Japanese", "native_name": "日本語", "direction": "ltr"},
    {"code": "ko", "name": "Korean", "native_name": "한국어", "direction": "ltr"},
    {"code": "es", "name": "Spanish", "native_name": "Español", "direction": "ltr"},
    {"code": "fr", "name": "French", "native_name": "Français", "direction": "ltr"},
    {"code": "de", "name": "German", "native_name": "Deutsch", "direction": "ltr"},
    {"code": "ru", "name": "Russian", "native_name": "Русский", "direction": "ltr"},
    {"code": "ar", "name": "Arabic", "native_name": "العربية", "direction": "rtl"},
]



#: 本地化区域信息（照搬 v2 ``localization_service`` 的常量表，13 个地区）
LOCALE_INFO: dict[str, dict[str, Any]] = {
    "zh-CN": {
        "timezone": "Asia/Shanghai", "date_format": "%Y年%m月%d日",
        "datetime_format": "%Y年%m月%d日 %H:%M", "time_format": "%H:%M:%S",
        "first_day_of_week": 1, "currency_symbol": "¥", "currency_code": "CNY",
        "currency_position": "before", "number_format": {"thousands": ",", "decimal": "."},
    },
    "zh-TW": {
        "timezone": "Asia/Taipei", "date_format": "%Y年%m月%d日",
        "datetime_format": "%Y年%m月%d日 %H:%M", "time_format": "%H:%M:%S",
        "first_day_of_week": 1, "currency_symbol": "NT$", "currency_code": "TWD",
        "currency_position": "after", "number_format": {"thousands": ",", "decimal": "."},
    },
    "en-US": {
        "timezone": "America/New_York", "date_format": "%B %d, %Y",
        "datetime_format": "%B %d, %Y %I:%M %p", "time_format": "%I:%M %p",
        "first_day_of_week": 0, "currency_symbol": "$", "currency_code": "USD",
        "currency_position": "before", "number_format": {"thousands": ",", "decimal": "."},
    },
    "en-GB": {
        "timezone": "Europe/London", "date_format": "%d %B %Y",
        "datetime_format": "%d %B %Y %H:%M", "time_format": "%H:%M",
        "first_day_of_week": 1, "currency_symbol": "£", "currency_code": "GBP",
        "currency_position": "before", "number_format": {"thousands": ",", "decimal": "."},
    },
    "ja-JP": {
        "timezone": "Asia/Tokyo", "date_format": "%Y年%m月%d日",
        "datetime_format": "%Y年%m月%d日 %H:%M", "time_format": "%H:%M",
        "first_day_of_week": 0, "currency_symbol": "¥", "currency_code": "JPY",
        "currency_position": "before", "number_format": {"thousands": ",", "decimal": "."},
    },
    "ko-KR": {
        "timezone": "Asia/Seoul", "date_format": "%Y년 %m월 %d일",
        "datetime_format": "%Y년 %m월 %d일 %H:%M", "time_format": "%H:%M",
        "first_day_of_week": 0, "currency_symbol": "₩", "currency_code": "KRW",
        "currency_position": "before", "number_format": {"thousands": ",", "decimal": "."},
    },
    "fr-FR": {
        "timezone": "Europe/Paris", "date_format": "%d %B %Y",
        "datetime_format": "%d %B %Y %H:%M", "time_format": "%H:%M",
        "first_day_of_week": 1, "currency_symbol": "€", "currency_code": "EUR",
        "currency_position": "before", "number_format": {"thousands": " ", "decimal": ","},
    },
    "de-DE": {
        "timezone": "Europe/Berlin", "date_format": "%d. %B %Y",
        "datetime_format": "%d. %B %Y %H:%M", "time_format": "%H:%M",
        "first_day_of_week": 1, "currency_symbol": "€", "currency_code": "EUR",
        "currency_position": "before", "number_format": {"thousands": ".", "decimal": ","},
    },
    "es-ES": {
        "timezone": "Europe/Madrid", "date_format": "%d de %B de %Y",
        "datetime_format": "%d de %B de %Y %H:%M", "time_format": "%H:%M",
        "first_day_of_week": 1, "currency_symbol": "€", "currency_code": "EUR",
        "currency_position": "before", "number_format": {"thousands": ".", "decimal": ","},
    },
    "pt-BR": {
        "timezone": "America/Sao_Paulo", "date_format": "%d de %B de %Y",
        "datetime_format": "%d de %B de %Y %H:%M", "time_format": "%H:%M",
        "first_day_of_week": 0, "currency_symbol": "R$", "currency_code": "BRL",
        "currency_position": "before", "number_format": {"thousands": ".", "decimal": ","},
    },
    "ru-RU": {
        "timezone": "Europe/Moscow", "date_format": "%d %B %Y г.",
        "datetime_format": "%d %B %Y г. %H:%M", "time_format": "%H:%M",
        "first_day_of_week": 1, "currency_symbol": "₽", "currency_code": "RUB",
        "currency_position": "after", "number_format": {"thousands": " ", "decimal": ","},
    },
    "ar-SA": {
        "timezone": "Asia/Riyadh", "date_format": "%d %B %Y",
        "datetime_format": "%d %B %Y %H:%M", "time_format": "%H:%M",
        "first_day_of_week": 6, "currency_symbol": "﷼", "currency_code": "SAR",
        "currency_position": "after", "number_format": {"thousands": ",", "decimal": "."},
    },
    "hi-IN": {
        "timezone": "Asia/Kolkata", "date_format": "%d %B %Y",
        "datetime_format": "%d %B %Y %H:%M", "time_format": "%H:%M",
        "first_day_of_week": 0, "currency_symbol": "₹", "currency_code": "INR",
        "currency_position": "after", "number_format": {"thousands": ",", "decimal": "."},
    },
}



#: 相对时间文案（照搬 v2，缺地区时回退 en-US）
RELATIVE_TEXTS: dict[str, dict[str, str]] = {
    "zh-CN": {
        "just_now": "刚刚", "minute": "分钟前", "hour": "小时前", "day": "天前",
        "week": "周前", "month": "个月前", "year": "年前",
    },
    "en-US": {
        "just_now": "just now", "minute": " minute ago", "hour": " hour ago",
        "day": " day ago", "week": " week ago", "month": " month ago", "year": " year ago",
    },
    "ja-JP": {
        "just_now": "たった今", "minute": "分前", "hour": "時間前", "day": "日前",
        "week": "週間前", "month": "ヶ月前", "year": "年前",
    },
}



#: 导出格式 → (media_type, 文件扩展名)
EXPORT_FORMATS: dict[str, tuple[str, str]] = {
    "json": ("application/json", "json"),
    "csv": ("text/csv; charset=utf-8", "csv"),
    "po": ("text/x-gettext-translation; charset=utf-8", "po"),
    "xliff": ("application/xliff+xml; charset=utf-8", "xliff"),
    "yaml": ("application/x-yaml; charset=utf-8", "yaml"),
}



# ================================================================== 机器翻译
#: 支持的机器翻译提供商（键 → 名称 / 密钥环境变量 / API 地址），照搬 v2 配置
MT_PROVIDERS: dict[str, dict[str, Any]] = {
    "baidu": {
        "name": "百度翻译",
        "env": ("BAIDU_TRANSLATE_APP_ID", "BAIDU_TRANSLATE_SECRET_KEY"),
        "url": "https://fanyi-api.baidu.com/api/trans/vip/translate",
    },
    "youdao": {
        "name": "有道翻译",
        "env": ("YOUDAO_TRANSLATE_APP_KEY", "YOUDAO_TRANSLATE_APP_SECRET"),
        "url": "https://openapi.youdao.com/api",
    },
    "deepl": {
        "name": "DeepL",
        "env": ("DEEPL_AUTH_KEY",),
        "url": "https://api-free.deepl.com/v2/translate",
    },
    "google": {
        "name": "Google Translate",
        "env": ("GOOGLE_TRANSLATE_API_KEY",),
        "url": "https://translation.googleapis.com/language/translate/v2",
    },
}



#: 百度翻译语言代码映射（照搬 v2）
BAIDU_LANG_MAP: dict[str, str] = {
    "en": "en", "zh-CN": "zh", "zh-TW": "cht", "ja": "jp", "ko": "kor",
    "fr": "fra", "de": "de", "es": "spa", "ru": "ru", "ar": "ara",
}
