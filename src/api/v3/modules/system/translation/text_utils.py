"""翻译文本工具：语言协商、bundle 扁平化、键比对、模糊匹配（纯函数）。"""

from __future__ import annotations
from datetime import datetime
from typing import Any, Sequence
from .constants import (
    DEFAULT_SIMILARITY_THRESHOLD,
    MAX_MEMORY_SUGGESTIONS,
    VALID_STATUSES,
)




# ================================================================== 纯函数
def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")




def entry_value(entry: Any) -> str:
    """从词条取译文文本（兼容 ``{value: ...}`` 字典与裸字符串）"""
    if entry is None:
        return ""
    if isinstance(entry, dict):
        value = entry.get("value")
        return "" if value is None else str(value)
    return str(entry)




def entry_status(entry: Any) -> str:
    """从词条取状态；缺省时按是否有译文本推断（有→translated，无→pending）"""
    if isinstance(entry, dict) and entry.get("status") in VALID_STATUSES:
        return str(entry["status"])
    return "translated" if entry_value(entry).strip() else "pending"




def parse_accept_language(header: str | None) -> list[tuple[str, float]]:
    """解析 ``Accept-Language``（含 q 权重），按权重降序返回 ``[(tag, q)]``（纯函数）"""
    items: list[tuple[str, float]] = []
    for part in (header or "").split(","):
        part = part.strip()
        if not part:
            continue
        segments = part.split(";")
        tag = segments[0].strip()
        q = 1.0
        for param in segments[1:]:
            param = param.strip()
            if param.startswith("q="):
                try:
                    q = float(param[2:])
                except ValueError:
                    q = 0.0
        if tag:
            items.append((tag, q))
    # 稳定排序：权重降序，权重相同保持出现顺序
    return sorted(items, key=lambda item: -item[1])




def detect_language(
    accept_language: str | None,
    supported: Sequence[str],
    default_language: str = "en",
) -> str:
    """语言识别回退链（**纯函数**）

    顺序：``Accept-Language`` 按 q 降序 → 精确匹配 → 主语言匹配（``zh-CN`` → ``zh``，
    再匹配任一 ``zh*`` 受支持语言）→ 全部落空则返回 ``default_language``。
    """
    if not accept_language:
        return default_language
    codes = list(supported)
    lower_map = {code.lower(): code for code in codes}
    for tag, q in parse_accept_language(accept_language):
        if q <= 0:
            continue
        low = tag.lower()
        if low in lower_map:
            return lower_map[low]
        main = low.split("-")[0]
        if main in lower_map:
            return lower_map[main]
        for code in codes:
            if code.lower().split("-")[0] == main:
                return code
    return default_language




def resolve_translation(
    bundles: dict[str, dict[str, Any]],
    key: str,
    language: str,
    default_language: str,
    default: str | None = None,
) -> dict[str, Any]:
    """词条回退链（**纯函数**）：指定语言 → 默认语言 → ``default``/键本身

    返回 ``{"value", "source"}``，``source`` ∈ ``{language, default_language, "default"}``。
    """
    lang_bundle = bundles.get(language) or {}
    if key in lang_bundle and entry_value(lang_bundle[key]).strip():
        return {"value": entry_value(lang_bundle[key]), "source": language}
    if language != default_language:
        fallback = bundles.get(default_language) or {}
        if key in fallback and entry_value(fallback[key]).strip():
            return {"value": entry_value(fallback[key]), "source": default_language}
    return {"value": default if default is not None else key, "source": "default"}




def flatten_keys(data: Any, parent_key: str = "", sep: str = ".") -> list[str]:
    """把嵌套字典展平成 ``a.b.c`` 键列表（纯函数）"""
    keys: list[str] = []
    for key, value in (data or {}).items():
        new_key = f"{parent_key}{sep}{key}" if parent_key else str(key)
        if isinstance(value, dict):
            keys.extend(flatten_keys(value, new_key, sep=sep))
        else:
            keys.append(new_key)
    return keys




def _bundle_keys(bundle: dict[str, Any]) -> set:
    return set(bundle.keys()) if isinstance(bundle, dict) else set()




def missing_keys(bundles: dict[str, dict[str, Any]], locale: str, source_locale: str) -> list[str]:
    """相对源语言缺失的词条键（**纯函数**，排序后返回）"""
    source = _bundle_keys(bundles.get(source_locale) or {})
    target = _bundle_keys(bundles.get(locale) or {})
    return sorted(source - target)




def untranslated_keys(bundles: dict[str, dict[str, Any]], locale: str, source_locale: str) -> list[str]:
    """源语言有、但目标语言未翻译（缺失或值为空）的词条键（**纯函数**）"""
    source = _bundle_keys(bundles.get(source_locale) or {})
    target = bundles.get(locale) or {}
    result = []
    for key in sorted(source):
        if key not in target or not entry_value(target[key]).strip():
            result.append(key)
    return result




# ---------------------------------------------------------------- 记忆库打分
def levenshtein_distance(s1: str, s2: str) -> int:
    """Levenshtein 编辑距离（**纯函数**，照搬 v2 实现）"""
    if len(s1) < len(s2):
        return levenshtein_distance(s2, s1)
    if len(s2) == 0:
        return len(s1)
    previous_row = list(range(len(s2) + 1))
    for i, c1 in enumerate(s1):
        current_row = [i + 1]
        for j, c2 in enumerate(s2):
            insertions = previous_row[j + 1] + 1
            deletions = current_row[j] + 1
            substitutions = previous_row[j] + (c1 != c2)
            current_row.append(min(insertions, deletions, substitutions))
        previous_row = current_row
    return previous_row[-1]




def similarity(text1: str, text2: str) -> float:
    """归一化相似度 ``1 - 距离/最大长度``（**纯函数**）"""
    if not text1 or not text2:
        return 0.0
    if text1 == text2:
        return 1.0
    distance = levenshtein_distance(text1, text2)
    max_len = max(len(text1), len(text2))
    return max(0.0, 1 - (distance / max_len)) if max_len > 0 else 1.0




def match_memory(
    entries: Sequence[dict[str, Any]],
    source_text: str,
    *,
    threshold: float = DEFAULT_SIMILARITY_THRESHOLD,
    limit: int = MAX_MEMORY_SUGGESTIONS,
) -> list[dict[str, Any]]:
    """翻译记忆的精确 / 模糊匹配打分（**纯函数**）

    - **精确匹配**（``source`` 与查询完全相同）→ ``similarity=1.0``、``match_type="exact"``；
    - **模糊匹配** → ``similarity = 1 - Levenshtein/最大长度``、``match_type="fuzzy"``；
    - 仅保留 ``similarity >= threshold`` 的条目，按相似度降序、``source`` 升序打破并列。
    """
    results: list[dict[str, Any]] = []
    for entry in entries or []:
        source = str(entry.get("source") or "")
        if not source:
            continue
        if source == source_text:
            score, match_type = 1.0, "exact"
        else:
            score, match_type = similarity(source_text, source), "fuzzy"
        if score >= threshold:
            results.append(
                {
                    "source": source,
                    "target": str(entry.get("target") or ""),
                    "similarity": round(score, 4),
                    "match_type": match_type,
                    "context": str(entry.get("context") or ""),
                    "usage_count": int(entry.get("usage_count") or 0),
                }
            )
    results.sort(key=lambda item: (-item["similarity"], item["source"]))
    return results[:limit] if limit and limit > 0 else results




def summarize_memory(memory: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """记忆库统计（**纯函数**，对齐 v2 ``get_translation_stats``）"""
    total = sum(len(entries) for entries in (memory or {}).values())
    pairs = []
    for key, entries in (memory or {}).items():
        source_lang, _, target_lang = str(key).partition("_")
        pairs.append(
            {"pair": key, "source_lang": source_lang, "target_lang": target_lang,
             "entry_count": len(entries)}
        )
    pairs.sort(key=lambda item: -item["entry_count"])
    return {"total_entries": total, "language_pairs": len(memory or {}), "pairs_detail": pairs}




def _pair_key(source_lang: str, target_lang: str) -> str:
    return f"{source_lang}_{target_lang}"
