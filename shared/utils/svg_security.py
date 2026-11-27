# -*- coding: utf-8 -*-
"""SVG 解析前的统一安全检查（上传入口与媒体库服务共用一份）。

为什么单独抽出来：SVG 以 ``Content-Disposition: inline`` 同源下发，等于把 SVG 当 HTML
执行。它有两类不同层面的风险：

1. **解析层**（本模块）：``DOCTYPE`` / ``ENTITY`` 声明会被用于实体扩展（billion laughs、
   XXE），必须在解析**之前**直接拒绝；根元素不是 ``<svg>`` 说明这是一份伪装成 SVG 的
   其他 XML。这些问题与"白名单里放哪些标签"无关，属于任何一条 SVG 路径都必须过的关卡。
2. **内容层**（各自的白名单清洗）：保留哪些元素/属性、``href`` 允许什么协议。

原先这两层散在两份实现里（``src/utils/upload/svg_sanitizer.py`` 与
``shared/utils/svg_sanitizer.py``），只有前者做了第 1 层的 DOCTYPE / 根元素校验，
后者直接 ``ET.fromstring`` —— 同一个公网入口的能力缺一半。现在解析层收敛到本模块。
"""

from __future__ import annotations

import xml.etree.ElementTree as ET

#: 单个 SVG 允许的字节上限（1 MiB）。超过的文档解析开销与内存放大都不值得。
MAX_SVG_BYTES = 1024 * 1024

#: 解析前必须拒绝的声明（小写比较）。DTD 是实体扩展/XXE 的载体，正常 SVG 不需要。
FORBIDDEN_DECLARATIONS = ("<!doctype", "<!entity")

SVG_NS = "http://www.w3.org/2000/svg"


def local_name(tag: object) -> str:
    """取标签的本地名并小写（``{http://www.w3.org/2000/svg}svg`` → ``svg``）。"""
    if not isinstance(tag, str):
        return ""
    return tag.rsplit("}", 1)[-1].lower()


def parse_svg_document(text: str) -> ET.Element:
    """解析 SVG 文本并返回根元素；不安全或不合法时抛 ``ValueError``。

    检查顺序（全部在真正解析之前/之后立即进行，不给实体扩展留机会）：
    非空 → 字节上限 → DOCTYPE/ENTITY 声明 → XML 合法性 → 根元素必须是 ``<svg>``。
    """
    if not text or not text.strip():
        raise ValueError("SVG 内容为空")

    encoded = text.encode("utf-8")
    if len(encoded) > MAX_SVG_BYTES:
        raise ValueError(f"SVG 文件大小超过限制（{MAX_SVG_BYTES // 1024} KB）")

    lowered = text.lower()
    for marker in FORBIDDEN_DECLARATIONS:
        if marker in lowered:
            raise ValueError("SVG 含 DOCTYPE/ENTITY 声明，已拒绝")

    try:
        root = ET.fromstring(encoded)
    except ET.ParseError as exc:
        raise ValueError(f"SVG 格式无效：{exc}") from exc

    if local_name(root.tag) != "svg":
        raise ValueError("根元素不是 <svg>")

    return root


def decode_svg_bytes(data: bytes) -> str:
    """把上传的字节解码成文本；非 UTF-8 直接拒绝（不做编码嗅探，避免歧义）。"""
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"SVG 不是合法 UTF-8：{exc}") from exc
