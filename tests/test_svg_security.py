# -*- coding: utf-8 -*-
"""SVG 解析前安全检查（``shared/utils/svg_security.py``）与两条 SVG 路径的一致性。

背景：SVG 以 ``Content-Disposition: inline`` 同源下发，等于把 SVG 当 HTML 执行。
解析层的风险（``DOCTYPE``/``ENTITY`` 实体扩展、伪装成 SVG 的其他 XML）与"白名单里
放哪些标签"无关，任何一条 SVG 路径都必须过。原先两份实现里只有上传入口那份做了
这些校验，媒体库那份直接 ``ET.fromstring``。本文件把这层收敛后的行为钉住。
"""

import pytest

from shared.utils.svg_security import (
    MAX_SVG_BYTES,
    decode_svg_bytes,
    local_name,
    parse_svg_document,
)

BASE_SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><rect/></svg>'


class TestParseGuards:
    def test_valid_svg_returns_root(self):
        root = parse_svg_document(BASE_SVG)
        assert local_name(root.tag) == "svg"

    @pytest.mark.parametrize("empty", ["", "   ", "\n\t"])
    def test_empty_content_rejected(self, empty):
        with pytest.raises(ValueError, match="为空"):
            parse_svg_document(empty)

    def test_oversized_document_rejected(self):
        # 用一个合法但超限的文档，确认是大小检查而不是解析失败
        padding = " " * (MAX_SVG_BYTES + 1)
        with pytest.raises(ValueError, match="大小超过限制"):
            parse_svg_document(BASE_SVG + padding)

    @pytest.mark.parametrize(
        "payload",
        [
            '<!DOCTYPE svg [<!ENTITY x SYSTEM "file:///etc/passwd">]><svg>&x;</svg>',
            '<!doctype svg><svg xmlns="http://www.w3.org/2000/svg"/>',
            '<svg xmlns="http://www.w3.org/2000/svg"><!-- <!ENTITY a "b"> --></svg>',
        ],
    )
    def test_doctype_and_entity_rejected(self, payload):
        with pytest.raises(ValueError, match="DOCTYPE/ENTITY"):
            parse_svg_document(payload)

    @pytest.mark.parametrize(
        "payload",
        [
            "<html><body>hello</body></html>",
            '<foobar xmlns="http://www.w3.org/2000/svg"/>',
            '<math xmlns="http://www.w3.org/1998/Math/MathML"/>',
        ],
    )
    def test_non_svg_root_rejected(self, payload):
        with pytest.raises(ValueError, match="根元素不是"):
            parse_svg_document(payload)

    def test_malformed_xml_rejected(self):
        with pytest.raises(ValueError, match="格式无效"):
            parse_svg_document("<svg><rect></svg>")

    def test_namespaced_prefixed_root_is_accepted(self):
        root = parse_svg_document('<s:svg xmlns:s="http://www.w3.org/2000/svg"><s:rect/></s:svg>')
        assert local_name(root.tag) == "svg"


class TestDecode:
    def test_utf8_roundtrip(self):
        assert decode_svg_bytes(BASE_SVG.encode("utf-8")) == BASE_SVG

    def test_non_utf8_rejected(self):
        with pytest.raises(ValueError, match="不是合法 UTF-8"):
            decode_svg_bytes('<svg><title>中文</title></svg>'.encode("gbk"))


class TestLocalName:
    @pytest.mark.parametrize(
        ("tag", "expected"),
        [
            ("{http://www.w3.org/2000/svg}svg", "svg"),
            ("{http://www.w3.org/2000/svg}foreignObject", "foreignobject"),
            ("rect", "rect"),
            (42, ""),
            (None, ""),
        ],
    )
    def test_normalizes(self, tag, expected):
        assert local_name(tag) == expected


class TestTwoPathsAgreeOnRejection:
    """上传入口（bytes）与媒体库服务（str）必须对同一批恶意输入给出同样的拒绝。"""

    @pytest.mark.parametrize(
        "payload",
        [
            '<!DOCTYPE svg [<!ENTITY a "b">]><svg xmlns="http://www.w3.org/2000/svg">&a;</svg>',
            "<html><body>x</body></html>",
            "<svg><rect></svg>",
            "",
        ],
    )
    def test_both_reject(self, payload):
        from shared.utils.svg_sanitizer import sanitize_svg
        from src.utils.upload.svg_sanitizer import sanitize_svg_bytes

        with pytest.raises(ValueError):
            sanitize_svg(payload)
        with pytest.raises(ValueError):
            sanitize_svg_bytes(payload.encode("utf-8"))

    @pytest.mark.parametrize(
        "payload",
        [
            BASE_SVG,
            '<svg xmlns="http://www.w3.org/2000/svg"><g><circle r="5"/></g></svg>',
        ],
    )
    def test_both_accept_valid(self, payload):
        from shared.utils.svg_sanitizer import sanitize_svg
        from src.utils.upload.svg_sanitizer import sanitize_svg_bytes

        assert "<svg" in sanitize_svg(payload)
        assert b"<svg" in sanitize_svg_bytes(payload.encode("utf-8"))

    def test_script_stripped_on_both_paths(self):
        from shared.utils.svg_sanitizer import sanitize_svg
        from src.utils.upload.svg_sanitizer import sanitize_svg_bytes

        payload = (
            '<svg xmlns="http://www.w3.org/2000/svg">'
            '<script>alert(1)</script><rect onclick="alert(2)"/></svg>'
        )
        assert "script" not in sanitize_svg(payload).lower()
        cleaned = sanitize_svg_bytes(payload.encode("utf-8")).decode("utf-8").lower()
        assert "script" not in cleaned and "onclick" not in cleaned
