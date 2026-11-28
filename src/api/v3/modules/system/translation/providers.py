"""翻译提供商状态与机器翻译调用（纯函数，不碰数据库）。"""

from __future__ import annotations
import hashlib
import os
import random
import time
import uuid
from typing import Any
import httpx
from src.api.v3.core.exceptions import BadRequestError
from .constants import (
    BAIDU_LANG_MAP,
    MT_PROVIDERS,
    logger,
)




def provider_status(provider: str) -> dict[str, Any]:
    """某提供商的密钥就绪情况（**只读环境变量，不返回明文**；纯函数）"""
    key = (provider or "").strip().lower()
    spec = MT_PROVIDERS.get(key)
    if spec is None:
        raise BadRequestError(
            f"不支持的翻译提供商「{provider}」（可选：{sorted(MT_PROVIDERS)}）"
        )
    present = {name: bool(os.getenv(name)) for name in spec["env"]}
    return {
        "provider": key,
        "name": spec["name"],
        "available": all(present.values()),
        "env": present,
        "required_env": list(spec["env"]),
        "url": spec["url"],
    }




def _baidu_lang(code: str) -> str:
    return BAIDU_LANG_MAP.get(code, code)




def _truncate_text(text: str, max_length: int = 20) -> str:
    """有道签名用的文本截断（照搬 v2）"""
    if len(text) <= max_length:
        return text
    return text[:10] + str(len(text)) + text[-10:]




async def _mt_baidu(text: str, source_lang: str, target_lang: str) -> tuple[str | None, str | None]:
    app_id = os.getenv("BAIDU_TRANSLATE_APP_ID", "")
    secret = os.getenv("BAIDU_TRANSLATE_SECRET_KEY", "")
    salt = str(random.randint(32768, 65536))
    sign = hashlib.md5(f"{app_id}{text}{salt}{secret}".encode()).hexdigest()
    params = {
        "q": text,
        "from": _baidu_lang(source_lang),
        "to": _baidu_lang(target_lang),
        "appid": app_id,
        "salt": salt,
        "sign": sign,
    }
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(MT_PROVIDERS["baidu"]["url"], params=params)
    if resp.status_code != 200:
        return None, f"百度翻译请求失败：HTTP {resp.status_code}"
    data = resp.json()
    if "error_code" in data:
        return None, f"百度翻译错误：{data.get('error_msg', '未知错误')}"
    return "\n".join(item.get("dst", "") for item in data.get("trans_result", [])), None




async def _mt_youdao(text: str, source_lang: str, target_lang: str) -> tuple[str | None, str | None]:
    app_key = os.getenv("YOUDAO_TRANSLATE_APP_KEY", "")
    app_secret = os.getenv("YOUDAO_TRANSLATE_APP_SECRET", "")
    curtime = str(int(time.time()))
    salt = str(uuid.uuid1())
    sign = hashlib.sha256(
        f"{app_key}{_truncate_text(text)}{salt}{curtime}{app_secret}".encode()
    ).hexdigest()
    params = {
        "q": text, "from": source_lang, "to": target_lang, "appKey": app_key,
        "salt": salt, "sign": sign, "signType": "v3", "curtime": curtime,
    }
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(MT_PROVIDERS["youdao"]["url"], params=params)
    if resp.status_code != 200:
        return None, f"有道翻译请求失败：HTTP {resp.status_code}"
    data = resp.json()
    if data.get("errorCode") != "0":
        return None, f"有道翻译错误：{data.get('errorCode', '未知错误')}"
    return "\n".join(data.get("translation", [])), None




async def _mt_deepl(text: str, source_lang: str, target_lang: str) -> tuple[str | None, str | None]:
    auth_key = os.getenv("DEEPL_AUTH_KEY", "")
    payload: dict[str, Any] = {
        "text": [text],
        "target_lang": target_lang.upper().split("-")[0],
    }
    if source_lang and source_lang.lower() != "auto":
        payload["source_lang"] = source_lang.upper().split("-")[0]
    headers = {
        "Authorization": f"DeepL-Auth-Key {auth_key}",
        "Content-Type": "application/json",
    }
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(MT_PROVIDERS["deepl"]["url"], json=payload, headers=headers)
    if resp.status_code != 200:
        return None, f"DeepL 请求失败：HTTP {resp.status_code}"
    data = resp.json()
    try:
        return data["translations"][0]["text"], None
    except (KeyError, IndexError, TypeError):
        return None, "DeepL 返回格式错误"




async def _mt_google(text: str, source_lang: str, target_lang: str) -> tuple[str | None, str | None]:
    params: dict[str, Any] = {
        "key": os.getenv("GOOGLE_TRANSLATE_API_KEY", ""),
        "q": text,
        "target": target_lang,
        "format": "text",
    }
    if source_lang and source_lang != "auto":
        params["source"] = source_lang
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(MT_PROVIDERS["google"]["url"], json=params)
    if resp.status_code != 200:
        return None, f"Google 翻译请求失败：HTTP {resp.status_code}"
    data = resp.json()
    try:
        return data["data"]["translations"][0]["translatedText"], None
    except (KeyError, IndexError, TypeError):
        return None, "Google 翻译返回格式错误"




_MT_DISPATCH = {
    "baidu": _mt_baidu,
    "youdao": _mt_youdao,
    "deepl": _mt_deepl,
    "google": _mt_google,
}




async def machine_translate(
    text: str, source_lang: str, target_lang: str, provider: str
) -> dict[str, Any]:
    """真实调用外部机器翻译 API（**绝不返回占位译文**）

    - 未知提供商 → ``BadRequestError``
    - 未配置密钥 → ``{success: False, available: False, translated_text: None, reason: ...}``
    - 有密钥 → 真实 HTTP 调用；调用或解析失败**如实**返回错误，不透传原文
    """
    key = (provider or "").strip().lower()
    status = provider_status(key)  # 未知提供商在此抛 400
    base: dict[str, Any] = {
        "provider": key,
        "provider_name": status["name"],
        "source_lang": source_lang,
        "target_lang": target_lang,
    }
    if not status["available"]:
        return base | {
            "success": False,
            "available": False,
            "translated_text": None,
            "reason": f"未配置 {status['name']} 密钥（需环境变量：{', '.join(status['required_env'])}）",
        }

    try:
        translated, error = await _MT_DISPATCH[key](text, source_lang, target_lang)
    except httpx.HTTPError as exc:
        logger.warning("机器翻译网络错误 provider=%s：%s", key, exc)
        return base | {
            "success": False, "available": True, "translated_text": None,
            "reason": f"翻译服务调用失败：{exc}",
        }
    except Exception as exc:  # noqa: BLE001 - 外部服务不可预期
        logger.exception("机器翻译异常 provider=%s", key)
        return base | {
            "success": False, "available": True, "translated_text": None,
            "reason": f"翻译服务异常：{exc}",
        }

    if error is not None:
        return base | {"success": False, "available": True, "translated_text": None, "reason": error}
    return base | {"success": True, "available": True, "translated_text": translated, "reason": None}
