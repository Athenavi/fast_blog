# -*- coding: utf-8 -*-
"""页面构建器的区块契约与归一化。

**为什么需要这个模块**：`blocks_data` 原先的类型是 `list[dict]`，后端注释写着"块对象结构由前端
定义，后端只透传"。结果是任何人（含旧版编辑器、手工请求、被篡改的存档）都能往库里写任意结构，
而前台渲染器一旦上线就要消费这些脏数据 —— 轻则渲染裂开，重则 XSS（`javascript:` 链接、
不受控的 `iframe`）。

所以在这里集中做两件事：

1. **契约**：`SUPPORTED_BLOCKS` 定义每种区块允许的字段与取值约束，前端渲染器与后台表单
   共用同一份口径；
2. **归一化**：`normalize_blocks()` 把任意输入洗成合法结构 —— 未知类型丢弃、未知字段丢弃、
   URL 只放行 http/https/站内相对路径、超长字符串截断。**不抛错**：脏数据不该让整页 500，
   丢掉那个字段继续渲染其余部分。

渲染端不允许直接使用 `props` 里的字符串做 HTML 拼接：`richtext` 存 Markdown（前端走
`renderMarkdown()` 的 marked + 白名单清洗），其余字段按纯文本插值。
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

#: 单个页面最多区块数（防止一次提交塞几万个块把渲染拖死）
MAX_BLOCKS = 200

#: 列区块的嵌套深度上限
MAX_DEPTH = 2

#: 文本字段长度上限
MAX_TEXT = 2000

#: 富文本（Markdown）长度上限
MAX_MARKDOWN = 20000

#: 图片/链接集合上限
MAX_ITEMS = 24

#: `embed` 只允许这些站点（iframe 是最高风险元素，必须白名单）
EMBED_HOSTS = frozenset({
    "youtube.com", "www.youtube.com", "youtube-nocookie.com", "www.youtube-nocookie.com",
    "youtu.be", "player.vimeo.com", "vimeo.com",
    "player.bilibili.com", "www.bilibili.com",
})

#: 列宽取值
ALIGN_VALUES = frozenset({"left", "center", "right"})
BUTTON_STYLES = frozenset({"primary", "secondary", "ghost"})

#: `columns` 区块的列数取值
COLUMN_COUNTS = frozenset({2, 3, 4})


def _text(value: Any, *, limit: int = MAX_TEXT) -> str:
    """任意值 → 去首尾空白的字符串（截断到 limit）。非字符串返回空串。"""
    if not isinstance(value, str):
        return ""
    return value.strip()[:limit]


def _bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    if isinstance(value, (int, float)):
        return bool(value)
    return default


def _int(value: Any, *, default: int, low: int, high: int) -> int:
    try:
        n = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, n))


def _url(value: Any, *, allow_relative: bool = True) -> str:
    """只放行 http/https 与站内相对路径。

    `javascript:` / `data:` / `vbscript:` 一律丢弃 —— 这些是 XSS 的经典载荷。
    """
    raw = _text(value, limit=2000)
    if not raw:
        return ""
    if allow_relative and (raw.startswith("/") or raw.startswith("#")):
        return raw
    parsed = urlparse(raw)
    if parsed.scheme in ("http", "https"):
        return raw
    return ""


def _enum(value: Any, allowed: frozenset[str], default: str) -> str:
    raw = _text(value, limit=32).lower()
    return raw if raw in allowed else default


def _image(value: Any) -> dict | None:
    if isinstance(value, str):
        url = _url(value)
        return {"url": url, "alt": "", "caption": ""} if url else None
    if not isinstance(value, dict):
        return None
    url = _url(value.get("url"))
    if not url:
        return None
    return {
        "url": url,
        "alt": _text(value.get("alt"), limit=200),
        "caption": _text(value.get("caption"), limit=300),
    }


def _images(value: Any) -> list[dict]:
    if not isinstance(value, list):
        return []
    out = [img for img in (_image(v) for v in value[:MAX_ITEMS]) if img]
    return out


def _normalize_props(block_type: str, props: Any, depth: int) -> dict:
    """按区块类型白名单裁剪 props。未知类型返回空 dict（调用方据此丢弃整块）。"""
    if not isinstance(props, dict):
        return {}

    if block_type == "hero":
        return {
            "title": _text(props.get("title"), limit=200),
            "subtitle": _text(props.get("subtitle"), limit=400),
            "background_image": _url(props.get("background_image")),
            "align": _enum(props.get("align"), ALIGN_VALUES, "center"),
            "cta_text": _text(props.get("cta_text"), limit=60),
            "cta_url": _url(props.get("cta_url")),
        }

    if block_type == "richtext":
        # 存 Markdown 源码；渲染走前端 renderMarkdown()（marked + 白名单清洗）
        return {"markdown": _text(props.get("markdown"), limit=MAX_MARKDOWN)}

    if block_type == "image":
        img = _image(props)
        return {
            "url": img["url"] if img else "",
            "alt": img["alt"] if img else "",
            "caption": img["caption"] if img else "",
            "align": _enum(props.get("align"), ALIGN_VALUES, "center"),
            "width": _int(props.get("width"), default=0, low=0, high=100),
        }

    if block_type == "gallery":
        return {
            "images": _images(props.get("images")),
            "columns": _int(props.get("columns"), default=3, low=1, high=4),
        }

    if block_type == "cta":
        return {
            "title": _text(props.get("title"), limit=200),
            "text": _text(props.get("text"), limit=400),
            "button_text": _text(props.get("button_text"), limit=60),
            "button_url": _url(props.get("button_url")),
            "style": _enum(props.get("style"), BUTTON_STYLES, "primary"),
        }

    if block_type == "video":
        return {
            "url": _url(props.get("url")),
            "poster": _url(props.get("poster")),
            "autoplay": _bool(props.get("autoplay")),
            "loop": _bool(props.get("loop")),
            "muted": _bool(props.get("muted"), default=True),
        }

    if block_type == "embed":
        url = _url(props.get("embed_url") or props.get("url"))
        if not url:
            return {}
        host = (urlparse(url).hostname or "").lower()
        if host not in EMBED_HOSTS:
            return {}  # 非白名单站点：整块丢弃，不给 iframe
        return {
            "embed_url": url,
            "title": _text(props.get("title"), limit=200),
            "aspect": _enum(props.get("aspect"), frozenset({"16/9", "4/3", "1/1"}), "16/9"),
        }

    if block_type == "columns":
        if depth >= MAX_DEPTH:
            return {}
        raw_cols = props.get("children")
        children: list[list[dict]] = []
        if isinstance(raw_cols, list):
            for col in raw_cols[:4]:
                if isinstance(col, list):
                    children.append(normalize_blocks(col, depth=depth + 1))
                else:
                    children.append([])
        return {
            "count": _int(props.get("count"), default=len(children) or 2, low=2, high=4),
            "children": children,
        }

    if block_type == "divider":
        return {"spacing": _int(props.get("spacing"), default=24, low=0, high=200)}

    if block_type == "spacer":
        return {"height": _int(props.get("height"), default=48, low=1, high=400)}

    return {}


#: 每种区块的英文名 → 前端组件名（前端按此约定命名，避免两边各写一份映射表）
SUPPORTED_BLOCKS: tuple[str, ...] = (
    "hero", "richtext", "image", "gallery", "cta",
    "video", "embed", "columns", "divider", "spacer",
)

#: 必须至少要有一个非空字段才值得渲染的类型（全空的块直接丢）
_REQUIRED_ANY: dict[str, tuple[str, ...]] = {
    "hero": ("title", "subtitle", "background_image", "cta_text"),
    "richtext": ("markdown",),
    "image": ("url",),
    "gallery": ("images",),
    "cta": ("title", "text", "button_text"),
    "video": ("url",),
    "embed": ("embed_url",),
    "columns": ("children",),
}


def normalize_block(raw: Any, *, depth: int = 0) -> dict | None:
    """单块归一化。返回 `None` 表示该块应被丢弃。"""
    if not isinstance(raw, dict):
        return None

    block_type = _text(raw.get("type"), limit=32).lower()
    if block_type not in SUPPORTED_BLOCKS:
        return None

    props = _normalize_props(block_type, raw.get("props"), depth)
    if not props:
        return None

    keys = _REQUIRED_ANY.get(block_type)
    if keys and not any(props.get(k) for k in keys):
        return None

    block_id = _text(raw.get("id"), limit=64)
    return {"type": block_type, "id": block_id or None, "props": props}


def normalize_blocks(raw: Any, *, depth: int = 0) -> list[dict]:
    """任意输入 → 合法块数组。丢弃无法识别的块，保留其余（不抛错）。"""
    if not isinstance(raw, list):
        return []
    out: list[dict] = []
    for item in raw[:MAX_BLOCKS]:
        block = normalize_block(item, depth=depth)
        if block is not None:
            out.append(block)
    return out


def is_valid_blocks(raw: Any) -> bool:
    """校验用：输入已经是合法块数组（归一化前后一致）。"""
    if not isinstance(raw, list):
        return False
    return normalize_blocks(raw) == raw
