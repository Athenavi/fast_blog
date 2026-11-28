"""翻译导入导出格式：PO / XML / JSON 的渲染与解析。"""

from __future__ import annotations
import io
import json
from typing import Any
from src.api.v3.core.exceptions import BadRequestError
from .constants import (
    DEFAULT_SETTINGS,
    EXPORT_FORMATS,
    SUPPORTED_FORMATS,
)
from .text_utils import (
    _now_iso,
    entry_value,
)




# ---------------------------------------------------------------- 导入导出
def _escape_po(text: str) -> str:
    s = str(text)
    s = s.replace("\\", "\\\\").replace('"', '\\"')
    s = s.replace("\n", "\\n").replace("\t", "\\t")
    return s




def _unescape_po(text: str) -> str:
    s = str(text)
    s = s.replace("\\n", "\n").replace("\\t", "\t")
    s = s.replace('\\"', '"').replace("\\\\", "\\")
    return s




def _xml_local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]




def render_export(locale: str, translations: dict[str, str], fmt: str,
                  project_name: str = "FastBlog") -> tuple[bytes, str]:
    """把 ``{key: 译文}`` 渲染成指定格式的字节内容（**纯函数**）

    返回 ``(content_bytes, media_type)``；格式非法抛 ``BadRequestError``。
    """
    kind = (fmt or "json").strip().lower()
    if kind not in SUPPORTED_FORMATS:
        raise BadRequestError(f"不支持的导出格式「{fmt}」（可选：{list(SUPPORTED_FORMATS)}）")
    data = {str(k): ("" if v is None else str(v)) for k, v in translations.items()}

    if kind == "json":
        payload = {
            "language": locale,
            "exported_at": _now_iso(),
            "total_strings": len(data),
            "translations": data,
        }
        return json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"), EXPORT_FORMATS["json"][0]

    if kind == "csv":
        import csv

        buffer = io.StringIO(newline="")
        writer = csv.writer(buffer)
        writer.writerow(["键", "译文"])
        for key in sorted(data):
            writer.writerow([key, data[key]])
        text = "\ufeff" + buffer.getvalue()  # 带 UTF-8 BOM，Excel 正确识别中文
        return text.encode("utf-8"), EXPORT_FORMATS["csv"][0]

    if kind == "po":
        lines = [
            "# FastBlog Translation File",
            f"# Language: {locale}",
            f"# Generated at: {_now_iso()}",
            "",
            'msgid ""',
            'msgstr ""',
            f'"Project-Id-Version: {project_name} 1.0\\n"',
            f'"Language: {locale}\\n"',
            '"Content-Type: text/plain; charset=UTF-8\\n"',
            '"Content-Transfer-Encoding: 8bit\\n"',
            "",
        ]
        for key in sorted(data):
            lines.append(f'msgid "{_escape_po(key)}"')
            lines.append(f'msgstr "{_escape_po(data[key])}"')
            lines.append("")
        return "\n".join(lines).encode("utf-8"), EXPORT_FORMATS["po"][0]

    if kind == "xliff":
        import xml.etree.ElementTree as ET

        root = ET.Element("xliff", {"version": "1.2", "xmlns": "urn:oasis:names:tc:xliff:document:1.2"})
        file_el = ET.SubElement(
            root,
            "file",
            {"source-language": DEFAULT_SETTINGS["source_locale"], "target-language": locale,
             "datatype": "plaintext", "original": "messages"},
        )
        body = ET.SubElement(file_el, "body")
        for key in sorted(data):
            unit = ET.SubElement(body, "trans-unit", {"id": key})
            ET.SubElement(unit, "source").text = key
            ET.SubElement(unit, "target").text = data[key]
        ET.indent(root)
        return ET.tostring(root, encoding="utf-8", xml_declaration=True), EXPORT_FORMATS["xliff"][0]

    # yaml（若未安装 PyYAML 则如实报错）
    try:
        import yaml
    except ImportError as exc:  # pragma: no cover - 依赖环境
        raise BadRequestError("未安装 PyYAML，暂不支持 yaml 导出") from exc
    payload = {
        "language": locale,
        "exported_at": _now_iso(),
        "total_strings": len(data),
        "translations": data,
    }
    return yaml.dump(payload, allow_unicode=True, default_flow_style=False).encode("utf-8"), EXPORT_FORMATS["yaml"][0]




def parse_import(content: str, fmt: str) -> dict[str, Any]:
    """解析导入内容为 ``{language?, translations}``（**纯函数**）

    支持 json / csv / po / xliff / yaml；解析失败抛 ``BadRequestError``（不静默吞错）。
    """
    kind = (fmt or "json").strip().lower()
    if kind not in SUPPORTED_FORMATS:
        raise BadRequestError(f"不支持的导入格式「{fmt}」（可选：{list(SUPPORTED_FORMATS)}）")
    text = content or ""

    if kind == "json":
        try:
            data = json.loads(text)
        except (ValueError, json.JSONDecodeError) as exc:
            raise BadRequestError(f"JSON 解析失败：{exc}") from exc
        if not isinstance(data, dict):
            raise BadRequestError("JSON 内容必须是对象")
        translations = data.get("translations", data)
        if not isinstance(translations, dict):
            raise BadRequestError("translations 必须是对象")
        return {"language": data.get("language"),
                "translations": {str(k): entry_value(v) for k, v in translations.items()}}

    if kind == "csv":
        import csv

        reader = csv.reader(io.StringIO(text.lstrip("\ufeff")))
        translations: dict[str, str] = {}
        for index, row in enumerate(reader):
            if not row:
                continue
            if index == 0 and str(row[0]).strip() in {"键", "key", "Key", "msgid"}:
                continue
            key = str(row[0]).strip()
            if not key:
                continue
            translations[key] = str(row[1]) if len(row) > 1 else ""
        if not translations:
            raise BadRequestError("CSV 未解析到任何词条")
        return {"language": None, "translations": translations}

    if kind == "po":
        translations = {}
        current_msgid: str | None = None
        for line in text.split("\n"):
            stripped = line.strip()
            if stripped.startswith('msgid "'):
                current_msgid = _unescape_po(stripped[7:-1])
            elif stripped.startswith('msgstr "') and current_msgid is not None:
                # 空 msgid 是 PO 文件头（元数据），不是词条，必须跳过
                if current_msgid:
                    translations[current_msgid] = _unescape_po(stripped[8:-1])
                current_msgid = None
        if not translations:
            raise BadRequestError("PO 未解析到任何词条")
        return {"language": None, "translations": translations}

    if kind == "xliff":
        import xml.etree.ElementTree as ET

        try:
            root = ET.fromstring(text)
        except ET.ParseError as exc:
            raise BadRequestError(f"XLIFF 解析失败：{exc}") from exc
        translations = {}
        for unit in root.iter():
            if _xml_local_tag(unit.tag) != "trans-unit":
                continue
            unit_id = unit.get("id")
            target = ""
            for child in unit:
                if _xml_local_tag(child.tag) == "target":
                    target = child.text or ""
                    break
            if unit_id is not None:
                translations[str(unit_id)] = target
        if not translations:
            raise BadRequestError("XLIFF 未解析到任何 trans-unit")
        return {"language": None, "translations": translations}

    # yaml
    try:
        import yaml
    except ImportError as exc:  # pragma: no cover
        raise BadRequestError("未安装 PyYAML，暂不支持 yaml 导入") from exc
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise BadRequestError(f"YAML 解析失败：{exc}") from exc
    if not isinstance(data, dict):
        raise BadRequestError("YAML 内容必须是映射")
    translations = data.get("translations", data)
    if not isinstance(translations, dict):
        raise BadRequestError("translations 必须是映射")
    return {"language": data.get("language"), "translations": {str(k): entry_value(v) for k, v in translations.items()}}




def normalize_entry(
    value: str,
    status: str | None = None,
    translator_id: int | None = None,
    translator_name: str | None = None,
) -> dict[str, Any]:
    """规范化词条结构（**纯函数**）"""
    text = "" if value is None else str(value)
    if status is None:
        status = "translated" if text.strip() else "pending"
    return {
        "value": text,
        "status": status,
        "translator_id": translator_id,
        "translator_name": translator_name,
        "updated_at": _now_iso(),
    }
