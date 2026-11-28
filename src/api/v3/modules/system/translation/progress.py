"""翻译进度统计：语言进度、bundle 统计、贡献者、报告与模板。"""

from __future__ import annotations
from typing import Any, Sequence
from .constants import (
    MAX_UNTRANSLATED_KEYS,
    _DONE_STATUSES,
)
from .text_utils import (
    _bundle_keys,
    _now_iso,
    entry_status,
    entry_value,
    untranslated_keys,
)




def progress_percentage(done: int, total: int) -> float:
    """完成度百分比（**纯函数**，total<=0 记 0）"""
    if total <= 0:
        return 0.0
    return round(done / total * 100, 2)




def language_progress(
    bundles: dict[str, dict[str, Any]], locale: str, source_locale: str
) -> dict[str, Any]:
    """单语言进度（**纯函数**）

    对齐 v2 ``translation_manager.get_translation_progress``：分母为源语言键数，
    分子为「已翻译 + 已校对」的目标词条数。
    """
    source = _bundle_keys(bundles.get(source_locale) or {})
    target = bundles.get(locale) or {}
    status_counts = {"translated": 0, "pending": 0, "reviewed": 0}
    update_times: list[str] = []
    for entry in target.values():
        st = entry_status(entry)
        if st in status_counts:
            status_counts[st] += 1
        if isinstance(entry, dict) and entry.get("updated_at"):
            update_times.append(str(entry["updated_at"]))
    completion = progress_percentage(
        status_counts["translated"] + status_counts["reviewed"], len(source)
    )
    missing = sorted(source - set(target.keys()))
    untrans = untranslated_keys(bundles, locale, source_locale)
    return {
        "locale": locale,
        "total_keys": len(source),
        "present_keys": len(target),
        **status_counts,
        "missing_keys": missing[:MAX_UNTRANSLATED_KEYS],
        "missing_count": len(missing),
        "untranslated_keys": untrans[:MAX_UNTRANSLATED_KEYS],
        "untranslated_count": len(untrans),
        "completion_rate": completion,
        "last_updated": max(update_times) if update_times else None,
    }




def bundle_stats(
    bundles: dict[str, dict[str, Any]],
    languages: Sequence[str],
    source_locale: str,
) -> dict[str, Any]:
    """全部语言的完成度统计（**纯函数**，对齐 v2 ``i18n_service.get_translation_stats``）"""
    source_keys = _bundle_keys(bundles.get(source_locale) or {})
    stats: dict[str, Any] = {}
    for code in languages:
        entries = bundles.get(code) or {}
        keys = set(entries.keys())
        translated = sum(1 for v in entries.values() if entry_value(v).strip())
        hit = sum(1 for k in (source_keys & keys) if entry_value(entries[k]).strip())
        stats[code] = {
            "total_keys": len(entries),
            "translated_keys": translated,
            "missing_keys": len(source_keys - keys),
            "completion_rate": progress_percentage(hit, len(source_keys)),
        }
    return {
        "source_language": source_locale,
        "source_keys": len(source_keys),
        "languages": stats,
    }




def contributors(bundles: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """从词条作者聚合翻译贡献者（**纯函数**）"""
    agg: dict[Any, dict[str, Any]] = {}
    for entries in bundles.values():
        for entry in (entries or {}).values():
            if not isinstance(entry, dict):
                continue
            translator_id = entry.get("translator_id")
            if translator_id is None or entry_status(entry) not in _DONE_STATUSES:
                continue
            item = agg.setdefault(
                translator_id,
                {"user_id": translator_id, "name": entry.get("translator_name"),
                 "translations_count": 0, "last_contribution": None},
            )
            item["translations_count"] += 1
            if entry.get("translator_name"):
                item["name"] = entry.get("translator_name")
            updated = entry.get("updated_at")
            if updated and (item["last_contribution"] is None or str(updated) > item["last_contribution"]):
                item["last_contribution"] = str(updated)
    return sorted(agg.values(), key=lambda x: -int(x["translations_count"]))




def build_progress_report(
    bundles: dict[str, dict[str, Any]],
    languages: Sequence[str],
    source_locale: str,
) -> dict[str, Any]:
    """进度报告（**纯函数**）：各语言进度 + 汇总 + 贡献者排行"""
    per_lang = [language_progress(bundles, code, source_locale) for code in languages]
    per_lang.sort(key=lambda item: item["completion_rate"], reverse=True)
    total = len(per_lang)
    completed = sum(1 for item in per_lang if item["completion_rate"] == 100)
    avg = round(sum(item["completion_rate"] for item in per_lang) / total, 2) if total else 0.0
    return {
        "summary": {
            "total_languages": total,
            "completed_languages": completed,
            "average_progress": avg,
            "generated_at": _now_iso(),
        },
        "languages": per_lang,
        "top_contributors": contributors(bundles)[:10],
    }




def generate_template(
    bundles: dict[str, dict[str, Any]], locale: str, default_language: str
) -> dict[str, str]:
    """以默认语言的键生成目标语言的空模板（纯函数）"""
    source = bundles.get(default_language) or {}
    existing = bundles.get(locale) or {}
    return {key: entry_value(existing.get(key)) for key in source}
