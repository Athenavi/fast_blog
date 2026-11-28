"""系统翻译服务：数据编排层。

纯函数按能力拆到同包：``providers`` / ``text_utils`` / ``progress`` / ``formatting`` / ``io_formats``，
共享常量在 ``constants``。本模块只保留 :class:`TranslationService`（唯一碰数据库的一层），
并把上述符号再导出 —— ``controller.py`` 与历史调用方仍可 ``from ...translation.service import X``。
"""


from __future__ import annotations
import json
from typing import Any, Sequence
from sqlalchemy.ext.asyncio import AsyncSession
from src.api.v3.core.exceptions import BadRequestError
from src.api.v3.modules.system.setting.service import setting_service


from .constants import (
    BUNDLES_KEY,
    DEFAULT_LANGUAGES,
    DEFAULT_SETTINGS,
    DEFAULT_SIMILARITY_THRESHOLD,
    EXPORT_FORMATS,
    LOCALES_KEY,
    LOCALE_INFO,
    MEMORY_KEY,
    MT_PROVIDERS,
    SETTINGS_KEY,
    VALID_STATUSES,
    logger,
)




# ================================================================== 服务
class TranslationService:
    """翻译：i18n 词条 / 本地化 / 导入导出 / 进度 / 记忆库 / 机器翻译（system 域，复用 ``system_settings``）"""

    # ------------------------------------------------------------ 存储
    async def _load_json(self, db: AsyncSession, key: str, default: Any) -> Any:
        try:
            setting = await setting_service.get_setting(db, key)
        except Exception:  # noqa: BLE001 - 键不存在时用默认值
            return default
        value = setting.get("parsed_value")
        return default if value is None else value

    async def _save_json(self, db: AsyncSession, key: str, value: Any, description: str) -> None:
        await setting_service.upsert(
            db,
            key,
            value=json.dumps(value, ensure_ascii=False),
            setting_type="json",
            description=description,
            is_public=False,
        )

    async def settings(self, db: AsyncSession) -> dict[str, Any]:
        stored = await self._load_json(db, SETTINGS_KEY, {})
        merged = dict(DEFAULT_SETTINGS)
        if isinstance(stored, dict):
            merged.update(stored)
        return merged

    async def _load_bundles(self, db: AsyncSession) -> dict[str, dict[str, Any]]:
        value = await self._load_json(db, BUNDLES_KEY, {})
        return value if isinstance(value, dict) else {}

    async def _load_memory(self, db: AsyncSession) -> dict[str, list[dict[str, Any]]]:
        value = await self._load_json(db, MEMORY_KEY, {})
        return value if isinstance(value, dict) else {}

    # ------------------------------------------------------------ 语言 / 区域
    async def languages(self, db: AsyncSession) -> list[dict[str, Any]]:
        """内置语言 + 自定义语言（自定义同 ``code`` 覆盖内置）"""
        custom = await self._load_json(db, LOCALES_KEY, [])
        merged: dict[str, dict[str, Any]] = {item["code"]: dict(item) for item in DEFAULT_LANGUAGES}
        order = [item["code"] for item in DEFAULT_LANGUAGES]
        for raw in custom if isinstance(custom, list) else []:
            if not isinstance(raw, dict):
                continue
            code = str(raw.get("code") or "").strip()
            if not code:
                continue
            if code not in merged:
                order.append(code)
            merged[code] = {
                "code": code,
                "name": str(raw.get("name") or code),
                "native_name": str(raw.get("native_name") or raw.get("name") or code),
                "direction": "rtl" if str(raw.get("direction")) == "rtl" else "ltr",
            }
        default = (await self.settings(db))["default_language"]
        return [merged[code] | {"is_default": code == default} for code in order]

    async def upsert_language(self, db: AsyncSession, payload: Any, *, user_id: int | None = None) -> dict[str, Any]:
        """新增 / 覆盖一个自定义语言（未知字段直接 400）"""
        if not isinstance(payload, dict) or not payload:
            raise BadRequestError("请求体不能为空")
        allowed = ("code", "name", "native_name", "direction")
        unknown = [k for k in payload if k not in allowed]
        if unknown:
            raise BadRequestError(f"未知字段：{unknown}（可选：{list(allowed)}）")
        code = str(payload.get("code") or "").strip()
        if not code:
            raise BadRequestError("code 不能为空")
        direction = str(payload.get("direction") or "ltr")
        if direction not in ("ltr", "rtl"):
            raise BadRequestError("direction 只能是 ltr / rtl")

        item = {
            "code": code,
            "name": str(payload.get("name") or code),
            "native_name": str(payload.get("native_name") or payload.get("name") or code),
            "direction": direction,
        }
        custom = await self._load_json(db, LOCALES_KEY, [])
        custom = custom if isinstance(custom, list) else []
        replaced = False
        for index, existing in enumerate(custom):
            if isinstance(existing, dict) and str(existing.get("code")) == code:
                custom[index] = item
                replaced = True
                break
        if not replaced:
            custom.append(item)
        await self._save_json(db, LOCALES_KEY, custom, "自定义语言区域（system/translation）")
        logger.info("语言区域已保存 code=%s user=%s", code, user_id)
        is_builtin = any(item_["code"] == code for item_ in DEFAULT_LANGUAGES)
        return {"code": code, "action": "updated" if replaced else "created", "overrides_builtin": is_builtin}

    async def detect(self, db: AsyncSession, accept_language: str | None) -> dict[str, Any]:
        codes = [item["code"] for item in await self.languages(db)]
        default = (await self.settings(db))["default_language"]
        detected = detect_language(accept_language, codes, default)
        return {"accept_language": accept_language or "", "language": detected, "default_language": default}

    def locales(self) -> list[dict[str, Any]]:
        return [locale_public_view(code) for code in LOCALE_INFO]

    # ------------------------------------------------------------ 词条 / 语言包
    async def get_entry(self, db: AsyncSession, key: str, locale: str | None, default: str | None) -> dict[
        str, Any]:
        bundles = await self._load_bundles(db)
        settings = await self.settings(db)
        language = locale or settings["default_language"]
        resolved = resolve_translation(bundles, key, language, settings["default_language"], default)
        return {"key": key, "locale": language, **resolved}

    async def get_bundle(self, db: AsyncSession, locale: str) -> dict[str, Any]:
        bundles = await self._load_bundles(db)
        entries = bundles.get(locale) or {}
        status_counts: dict[str, int] = {}
        for entry in entries.values():
            st = entry_status(entry)
            status_counts[st] = status_counts.get(st, 0) + 1
        return {
            "locale": locale,
            "count": len(entries),
            "status_counts": status_counts,
            "entries": {key: entry_value(value) for key, value in sorted(entries.items())},
        }

    async def set_entry(self, db: AsyncSession, payload: Any, *, user_id: int | None = None) -> dict[str, Any]:
        """写入单个词条（未知字段直接 400，不是静默丢弃）"""
        if not isinstance(payload, dict) or not payload:
            raise BadRequestError("请求体不能为空")
        allowed = ("locale", "key", "value", "status", "translator_id", "translator_name")
        unknown = [k for k in payload if k not in allowed]
        if unknown:
            raise BadRequestError(f"未知字段：{unknown}（可选：{list(allowed)}）")
        locale = str(payload.get("locale") or "").strip()
        key = str(payload.get("key") or "").strip()
        if not locale:
            raise BadRequestError("locale 不能为空")
        if not key:
            raise BadRequestError("key 不能为空")
        status = payload.get("status")
        if status is not None and status not in VALID_STATUSES:
            raise BadRequestError(f"status 只能是 {list(VALID_STATUSES)}")

        bundles = await self._load_bundles(db)
        bucket = bundles.setdefault(locale, {})
        if not isinstance(bucket, dict):
            bucket = {}
            bundles[locale] = bucket
        bucket[key] = normalize_entry(
            payload.get("value", ""),
            status=status,
            translator_id=payload.get("translator_id"),
            translator_name=payload.get("translator_name"),
        )
        await self._save_json(db, BUNDLES_KEY, bundles, "翻译语言包（system/translation）")
        logger.info("词条已保存 locale=%s key=%s user=%s", locale, key, user_id)
        return {"locale": locale, "key": key, "entry": bucket[key]}

    async def replace_bundle(self, db: AsyncSession, locale: str, payload: Any, *, user_id: int | None = None) -> \
    dict[str, Any]:
        """整体覆盖 / 合并一个语言包（未知字段直接 400）"""
        if not isinstance(payload, dict) or not payload:
            raise BadRequestError("请求体不能为空")
        allowed = ("data", "merge", "status")
        unknown = [k for k in payload if k not in allowed]
        if unknown:
            raise BadRequestError(f"未知字段：{unknown}（可选：{list(allowed)}）")
        data = payload.get("data")
        if not isinstance(data, dict):
            raise BadRequestError("data 必须是 JSON 对象")
        merge = bool(payload.get("merge", True))
        status = payload.get("status")
        if status is not None and status not in VALID_STATUSES:
            raise BadRequestError(f"status 只能是 {list(VALID_STATUSES)}")

        bundles = await self._load_bundles(db)
        bucket = bundles.get(locale) if merge else {}
        if not isinstance(bucket, dict):
            bucket = {}
        for key, value in data.items():
            bucket[str(key)] = normalize_entry(
                value, status=status, translator_id=user_id, translator_name=None
            )
        bundles[locale] = bucket
        await self._save_json(db, BUNDLES_KEY, bundles, "翻译语言包（system/translation）")
        logger.info("语言包已写入 locale=%s merge=%s count=%d user=%s", locale, merge, len(data), user_id)
        return {"locale": locale, "merge": merge, "written": len(data), "total": len(bucket)}

    # ------------------------------------------------------------ 统计 / 缺失 / 模板
    async def stats(self, db: AsyncSession) -> dict[str, Any]:
        bundles = await self._load_bundles(db)
        settings = await self.settings(db)
        codes = [item["code"] for item in await self.languages(db)]
        return bundle_stats(bundles, codes, settings["source_locale"])

    async def missing(self, db: AsyncSession, locale: str, limit: int) -> dict[str, Any]:
        bundles = await self._load_bundles(db)
        settings = await self.settings(db)
        missing = missing_keys(bundles, locale, settings["source_locale"])
        untrans = untranslated_keys(bundles, locale, settings["source_locale"])
        cap = max(1, limit)
        return {
            "locale": locale,
            "source_locale": settings["source_locale"],
            "missing_count": len(missing),
            "untranslated_count": len(untrans),
            "missing_keys": missing[:cap],
            "untranslated_keys": untrans[:cap],
        }

    async def template(self, db: AsyncSession, locale: str) -> dict[str, Any]:
        bundles = await self._load_bundles(db)
        settings = await self.settings(db)
        data = generate_template(bundles, locale, settings["default_language"])
        return {"locale": locale, "default_language": settings["default_language"], "count": len(data),
                "template": data}

    # ------------------------------------------------------------ 导入导出
    async def export(self, db: AsyncSession, locale: str, fmt: str) -> tuple[bytes, str, str]:
        """导出某语言的词条为真实文件内容，返回 ``(bytes, media_type, filename)``"""
        bundles = await self._load_bundles(db)
        entries = bundles.get(locale) or {}
        translations = {key: entry_value(value) for key, value in sorted(entries.items())}
        content, media_type = render_export(locale, translations, fmt)
        _, ext = EXPORT_FORMATS.get((fmt or "json").strip().lower(), ("", "json"))
        return content, media_type, f"translation-{locale}.{ext}"

    async def import_bundle(self, db: AsyncSession, payload: Any, *, user_id: int | None = None) -> dict[str, Any]:
        """解析导入内容并真实落库（未知字段直接 400）"""
        if not isinstance(payload, dict) or not payload:
            raise BadRequestError("请求体不能为空")
        allowed = ("locale", "format", "content", "merge", "status")
        unknown = [k for k in payload if k not in allowed]
        if unknown:
            raise BadRequestError(f"未知字段：{unknown}（可选：{list(allowed)}）")
        content = payload.get("content")
        if not isinstance(content, str) or not content.strip():
            raise BadRequestError("content 不能为空")
        fmt = str(payload.get("format") or "json")
        parsed = parse_import(content, fmt)

        locale = str(payload.get("locale") or parsed.get("language") or "").strip()
        if not locale:
            raise BadRequestError("未提供 locale，且导入内容中也没有 language 字段")
        merge = bool(payload.get("merge", True))
        status = payload.get("status")
        if status is not None and status not in VALID_STATUSES:
            raise BadRequestError(f"status 只能是 {list(VALID_STATUSES)}")

        bundles = await self._load_bundles(db)
        bucket = bundles.get(locale) if merge else {}
        if not isinstance(bucket, dict):
            bucket = {}
        for key, value in parsed["translations"].items():
            bucket[str(key)] = normalize_entry(value, status=status, translator_id=user_id)
        bundles[locale] = bucket
        await self._save_json(db, BUNDLES_KEY, bundles, "翻译语言包（system/translation）")
        logger.info("导入词条 locale=%s format=%s count=%d user=%s", locale, fmt, len(parsed["translations"]), user_id)
        return {
            "locale": locale,
            "format": fmt,
            "merge": merge,
            "imported": len(parsed["translations"]),
            "total": len(bucket),
        }

    # ------------------------------------------------------------ 进度
    async def progress(self, db: AsyncSession) -> dict[str, Any]:
        bundles = await self._load_bundles(db)
        settings = await self.settings(db)
        codes = [item["code"] for item in await self.languages(db)]
        items = [language_progress(bundles, code, settings["source_locale"]) for code in codes]
        items.sort(key=lambda x: x["completion_rate"], reverse=True)
        return {"source_locale": settings["source_locale"], "languages": items}

    async def progress_one(self, db: AsyncSession, locale: str) -> dict[str, Any]:
        bundles = await self._load_bundles(db)
        settings = await self.settings(db)
        return language_progress(bundles, locale, settings["source_locale"])

    async def report(self, db: AsyncSession) -> dict[str, Any]:
        bundles = await self._load_bundles(db)
        settings = await self.settings(db)
        codes = [item["code"] for item in await self.languages(db)]
        return build_progress_report(bundles, codes, settings["source_locale"])

    async def register_progress(self, db: AsyncSession, locale: str, payload: Any, *, user_id: int | None = None) -> \
    dict[str, Any]:
        """登记 / 更新一条词条的翻译状态（未知字段直接 400）"""
        if not isinstance(payload, dict) or not payload:
            raise BadRequestError("请求体不能为空")
        allowed = ("key", "value", "status", "is_translated", "translator_id", "translator_name")
        unknown = [k for k in payload if k not in allowed]
        if unknown:
            raise BadRequestError(f"未知字段：{unknown}（可选：{list(allowed)}）")
        key = str(payload.get("key") or "").strip()
        if not key:
            raise BadRequestError("key 不能为空")

        status = payload.get("status")
        if status is not None and status not in VALID_STATUSES:
            raise BadRequestError(f"status 只能是 {list(VALID_STATUSES)}")
        is_translated = payload.get("is_translated")
        if status is None and is_translated is not None:
            status = "translated" if bool(is_translated) else "pending"

        bundles = await self._load_bundles(db)
        bucket = bundles.setdefault(locale, {})
        if not isinstance(bucket, dict):
            bucket = {}
            bundles[locale] = bucket
        existing = bucket.get(key)
        value = payload.get("value")
        if value is None:
            value = entry_value(existing)
        translator_id = payload.get("translator_id", user_id)
        translator_name = payload.get("translator_name")
        bucket[key] = normalize_entry(
            value, status=status, translator_id=translator_id, translator_name=translator_name
        )
        await self._save_json(db, BUNDLES_KEY, bundles, "翻译语言包（system/translation）")
        return {"locale": locale, "key": key, "entry": bucket[key]}

    # ------------------------------------------------------------ 记忆库
    async def memory_stats(self, db: AsyncSession) -> dict[str, Any]:
        return summarize_memory(await self._load_memory(db))

    async def memory_suggest(
        self, db: AsyncSession, source_text: str, source_lang: str, target_lang: str,
        threshold: float | None, limit: int,
    ) -> dict[str, Any]:
        memory = await self._load_memory(db)
        pair = _pair_key(source_lang, target_lang)
        effective = DEFAULT_SIMILARITY_THRESHOLD if threshold is None else float(threshold)
        entries = memory.get(pair)
        if not isinstance(entries, list):
            entries = []
        matches = match_memory(entries, source_text, threshold=effective, limit=limit)
        return {
            "pair": pair,
            "source_text": source_text,
            "threshold": effective,
            "total_entries": len(entries),
            "matches": matches,
        }

    async def memory_add(self, db: AsyncSession, payload: Any, *, user_id: int | None = None) -> dict[str, Any]:
        """新增 / 更新一条翻译记忆（未知字段直接 400）"""
        if not isinstance(payload, dict) or not payload:
            raise BadRequestError("请求体不能为空")
        allowed = ("source_text", "target_text", "source_lang", "target_lang", "context")
        unknown = [k for k in payload if k not in allowed]
        if unknown:
            raise BadRequestError(f"未知字段：{unknown}（可选：{list(allowed)}）")
        source_text = str(payload.get("source_text") or "").strip()
        target_text = str(payload.get("target_text") or "")
        source_lang = str(payload.get("source_lang") or "").strip()
        target_lang = str(payload.get("target_lang") or "").strip()
        context = str(payload.get("context") or "")
        if not source_text:
            raise BadRequestError("source_text 不能为空")
        if not source_lang or not target_lang:
            raise BadRequestError("source_lang / target_lang 不能为空")

        memory = await self._load_memory(db)
        pair = _pair_key(source_lang, target_lang)
        bucket = memory.get(pair)
        if not isinstance(bucket, list):
            bucket = []
            memory[pair] = bucket
        now = _now_iso()
        for entry in bucket:
            if entry.get("source") == source_text and str(entry.get("context") or "") == context:
                entry["target"] = target_text
                entry["updated_at"] = now
                await self._save_json(db, MEMORY_KEY, memory, "翻译记忆库（system/translation）")
                return {"pair": pair, "action": "updated", "entry": entry}
        entry = {
            "source": source_text, "target": target_text, "context": context,
            "created_at": now, "updated_at": now, "usage_count": 0,
        }
        bucket.append(entry)
        await self._save_json(db, MEMORY_KEY, memory, "翻译记忆库（system/translation）")
        logger.info("记忆条目已新增 pair=%s user=%s", pair, user_id)
        return {"pair": pair, "action": "created", "entry": entry}

    async def memory_clear(self, db: AsyncSession, language_pair: str | None) -> dict[str, Any]:
        memory = await self._load_memory(db)
        if language_pair:
            removed = memory.pop(language_pair, None)
            await self._save_json(db, MEMORY_KEY, memory, "翻译记忆库（system/translation）")
            return {"cleared": True, "pair": language_pair, "removed": len(removed or [])}
        count = len(memory)
        await self._save_json(db, MEMORY_KEY, {}, "翻译记忆库（system/translation）")
        return {"cleared": True, "pairs_removed": count}

    async def memory_export(self, db: AsyncSession) -> tuple[bytes, str]:
        memory = await self._load_memory(db)
        content = json.dumps(memory, ensure_ascii=False, indent=2).encode("utf-8")
        return content, "translation-memory.json"

    async def memory_import(self, db: AsyncSession, payload: Any, *, user_id: int | None = None) -> dict[str, Any]:
        """导入记忆 JSON（未知字段直接 400；``merge=True`` 时按 ``(source, context)`` 去重）"""
        if not isinstance(payload, dict) or not payload:
            raise BadRequestError("请求体不能为空")
        allowed = ("content", "merge")
        unknown = [k for k in payload if k not in allowed]
        if unknown:
            raise BadRequestError(f"未知字段：{unknown}（可选：{list(allowed)}）")
        raw = payload.get("content")
        if isinstance(raw, dict):
            imported = raw
        else:
            if not isinstance(raw, str) or not raw.strip():
                raise BadRequestError("content 不能为空（JSON 字符串或对象）")
            try:
                imported = json.loads(raw)
            except (ValueError, json.JSONDecodeError) as exc:
                raise BadRequestError(f"JSON 解析失败：{exc}") from exc
        if not isinstance(imported, dict):
            raise BadRequestError("导入内容必须是 {语言对: [条目]} 形式的对象")

        merge = bool(payload.get("merge", True))
        memory = await self._load_memory(db)
        if not merge:
            memory = imported
        else:
            for pair, entries in imported.items():
                if not isinstance(entries, list):
                    continue
                bucket = memory.get(pair)
                if not isinstance(bucket, list):
                    bucket = []
                    memory[pair] = bucket
                existing = {(e_["source"], str(e_.get("context") or "")) for e_ in bucket}
                for entry in entries:
                    if not isinstance(entry, dict) or "source" not in entry:
                        continue
                    marker = (entry["source"], str(entry.get("context") or ""))
                    if marker not in existing:
                        bucket.append(entry)
                        existing.add(marker)
        await self._save_json(db, MEMORY_KEY, memory, "翻译记忆库（system/translation）")
        total = sum(len(v) for v in memory.values() if isinstance(v, list))
        return {"merge": merge, "total_entries": total}

    # ------------------------------------------------------------ 机器翻译
    def mt_providers(self) -> list[dict[str, Any]]:
        return [provider_status(key) for key in MT_PROVIDERS]

    async def mt_translate(self, text: str, source_lang: str, target_lang: str, provider: str) -> dict[str, Any]:
        if not str(text or "").strip():
            raise BadRequestError("text 不能为空")
        return await machine_translate(text, source_lang, target_lang, provider)

    async def mt_batch(
        self, texts: Sequence[str], source_lang: str, target_lang: str, provider: str,
        delay: float = 0.2,
    ) -> dict[str, Any]:
        """批量翻译（逐条真实调用；未配置密钥时整批如实返回 available=false）"""
        status = provider_status(provider)
        if not status["available"]:
            return {
                "provider": status["provider"],
                "provider_name": status["name"],
                "available": False,
                "success": False,
                "total": len(texts),
                "success_count": 0,
                "failed_count": len(texts),
                "reason": f"未配置 {status['name']} 密钥（需环境变量：{', '.join(status['required_env'])}）",
                "results": [],
            }
        results = []
        success = failed = 0
        for index, text in enumerate(texts):
            if index > 0 and delay > 0:
                import asyncio

                await asyncio.sleep(delay)
            item = await machine_translate(text, source_lang, target_lang, status["provider"])
            results.append(
                {
                    "original": text,
                    "translated": item.get("translated_text"),
                    "success": item["success"],
                    "reason": item.get("reason"),
                }
            )
            if item["success"]:
                success += 1
            else:
                failed += 1
        return {
            "provider": status["provider"],
            "provider_name": status["name"],
            "available": True,
            "success": failed == 0,
            "total": len(texts),
            "success_count": success,
            "failed_count": failed,
            "reason": None,
            "results": results,
        }


translation_service = TranslationService()



# ---- 再导出（保持旧 import 路径可用）----
from .providers import (  # noqa: F401
    _baidu_lang,
    _mt_baidu,
    _mt_deepl,
    _mt_google,
    _mt_youdao,
    _truncate_text,
    machine_translate,
    provider_status,
)
from .text_utils import (  # noqa: F401
    _bundle_keys,
    _now_iso,
    _pair_key,
    detect_language,
    entry_status,
    entry_value,
    flatten_keys,
    levenshtein_distance,
    match_memory,
    missing_keys,
    parse_accept_language,
    resolve_translation,
    similarity,
    summarize_memory,
    untranslated_keys,
)
from .progress import (  # noqa: F401
    build_progress_report,
    bundle_stats,
    contributors,
    generate_template,
    language_progress,
    progress_percentage,
)
from .formatting import (  # noqa: F401
    _to_timezone,
    format_currency,
    format_number,
    format_relative_time,
    locale_public_view,
    localize,
)
from .io_formats import (  # noqa: F401
    _escape_po,
    _unescape_po,
    _xml_local_tag,
    normalize_entry,
    parse_import,
    render_export,
)
from .constants import (  # noqa: F401
    BAIDU_LANG_MAP,
    BUNDLES_KEY,
    DEFAULT_LANGUAGES,
    DEFAULT_SETTINGS,
    DEFAULT_SIMILARITY_THRESHOLD,
    EXPORT_FORMATS,
    LOCALES_KEY,
    LOCALE_INFO,
    MAX_MEMORY_SUGGESTIONS,
    MAX_UNTRANSLATED_KEYS,
    MEMORY_KEY,
    MT_PROVIDERS,
    RELATIVE_TEXTS,
    SETTINGS_KEY,
    SUPPORTED_FORMATS,
    VALID_STATUSES,
    _DONE_STATUSES,
    logger,
)
