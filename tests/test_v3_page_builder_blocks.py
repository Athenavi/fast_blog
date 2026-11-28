# -*- coding: utf-8 -*-
"""页面构建器的区块契约与公开读端点。

分两层验证：

1. **归一化**（`blocks.normalize_blocks`，纯函数）—— 这是渲染器上线后的安全底座：
   未知类型/未知字段必须丢弃，`javascript:` 之类协议必须清空，越界数值必须收敛。
   脏数据不应抛错（那会让整页 500），而是丢掉那一块继续渲染其余部分。
2. **公开读端点** —— 只放行已发布页面；未发布与不存在都返回 404（不暴露草稿存在性）。
"""

from unittest.mock import AsyncMock

import pytest

from src.api.v3.core.exceptions import NotFoundError
from src.api.v3.modules.content.page_builder import blocks as B
from src.api.v3.modules.content.page_builder.service import page_builder_service


class TestSupportedTypes:
    def test_all_declared_types_are_normalizable(self):
        """契约里声明的每种类型都必须能通过归一化 —— 否则前端组件永远收不到数据。"""
        samples = {
            "hero": {"title": "标题", "cta_url": "/x"},
            "richtext": {"markdown": "**粗体**"},
            "image": {"url": "/media/a.png", "alt": "a"},
            "gallery": {"images": [{"url": "/a.png"}, {"url": "/b.png"}]},
            "cta": {"title": "立即加入", "button_url": "/join"},
            "video": {"url": "/v.mp4"},
            "embed": {"embed_url": "https://www.youtube.com/embed/x"},
            "columns": {"children": [[{"type": "richtext", "props": {"markdown": "a"}}]]},
            "divider": {"spacing": 12},
            "spacer": {"height": 64},
        }
        for block_type in B.SUPPORTED_BLOCKS:
            assert block_type in samples, f"{block_type} 缺少样例，契约扩充后请补"
            out = B.normalize_blocks([{"type": block_type, "props": samples[block_type]}])
            assert len(out) == 1, f"{block_type} 归一化后不应被丢弃"
            assert out[0]["type"] == block_type


class TestReject:
    def test_unknown_type_dropped(self):
        assert B.normalize_blocks([{"type": "iframe-evil", "props": {"src": "x"}}]) == []

    def test_non_dict_entries_dropped(self):
        assert B.normalize_blocks(["x", 1, None, ["a"]]) == []

    def test_missing_type_dropped(self):
        assert B.normalize_blocks([{"props": {"title": "x"}}]) == []

    def test_block_without_meaningful_props_dropped(self):
        """全空的块不值得渲染：既占位又什么都没有。"""
        assert B.normalize_blocks([{"type": "image", "props": {}}]) == []
        assert B.normalize_blocks([{"type": "richtext", "props": {"markdown": "   "}}]) == []

    def test_non_list_input_returns_empty(self):
        for bad in (None, {}, "x", 42):
            assert B.normalize_blocks(bad) == []


class TestUrlSafety:
    @pytest.mark.parametrize(
        "payload",
        [
            "javascript:alert(1)",
            "JavaScript:alert(1)",
            "data:text/html;base64,PHNjcmlwdD4=",
            "vbscript:msgbox(1)",
            "file:///etc/passwd",
        ],
    )
    def test_dangerous_schemes_blanked(self, payload):
        out = B.normalize_blocks([{"type": "hero", "props": {"title": "t", "cta_url": payload}}])
        assert out[0]["props"]["cta_url"] == ""

    @pytest.mark.parametrize("ok", ["/about", "#anchor", "https://example.com/a", "http://x.cn/b"])
    def test_safe_urls_kept(self, ok):
        out = B.normalize_blocks([{"type": "hero", "props": {"title": "t", "cta_url": ok}}])
        assert out[0]["props"]["cta_url"] == ok

    @pytest.mark.parametrize(
        "bad_host",
        [
            "https://evil.example.com/x",
            "https://youtube.com.evil.example.com/x",
            "https://notyoutube.com/x",
        ],
    )
    def test_embed_outside_allowlist_dropped_entirely(self, bad_host):
        """iframe 是最高风险元素：非白名单站点整块丢弃，不给渲染器任何机会。"""
        assert B.normalize_blocks([{"type": "embed", "props": {"embed_url": bad_host}}]) == []

    @pytest.mark.parametrize(
        "ok_host",
        [
            "https://www.youtube.com/embed/abc",
            "https://player.vimeo.com/video/1",
            "https://player.bilibili.com/player.html?bvid=x",
        ],
    )
    def test_embed_allowlisted_kept(self, ok_host):
        out = B.normalize_blocks([{"type": "embed", "props": {"embed_url": ok_host}}])
        assert out[0]["props"]["embed_url"] == ok_host


class TestCoercion:
    def test_text_trimmed_and_truncated(self):
        out = B.normalize_blocks([{"type": "hero", "props": {"title": "  " + "x" * 500 + "  "}}])
        assert out[0]["props"]["title"] == "x" * 200  # MAX_TEXT=2000，hero title 限 200

    def test_enum_falls_back_to_default(self):
        out = B.normalize_blocks([{"type": "hero", "props": {"title": "t", "align": "weird"}}])
        assert out[0]["props"]["align"] == "center"

    def test_int_clamped(self):
        out = B.normalize_blocks([{"type": "spacer", "props": {"height": 99999}}])
        assert out[0]["props"]["height"] == 400
        out = B.normalize_blocks([{"type": "spacer", "props": {"height": -5}}])
        assert out[0]["props"]["height"] == 1

    def test_bool_accepts_strings(self):
        out = B.normalize_blocks([{"type": "video", "props": {"url": "/v.mp4", "autoplay": "true"}}])
        assert out[0]["props"]["autoplay"] is True
        assert out[0]["props"]["muted"] is True  # 默认静音

    def test_gallery_string_entries_become_images(self):
        out = B.normalize_blocks([{"type": "gallery", "props": {"images": ["/a.png", "javascript:x"]}}])
        assert len(out[0]["props"]["images"]) == 1
        assert out[0]["props"]["images"][0]["url"] == "/a.png"

    def test_block_count_capped(self):
        raw = [{"type": "spacer", "props": {"height": 10}}] * (B.MAX_BLOCKS + 50)
        assert len(B.normalize_blocks(raw)) == B.MAX_BLOCKS

    def test_columns_nesting_depth_limited(self):
        deep = {"type": "columns", "props": {"children": [[
            {"type": "columns", "props": {"children": [[
                {"type": "columns", "props": {"children": [[]]}},
            ]]}},
        ]]}}
        out = B.normalize_blocks([deep])
        # 第二层 columns 的 props 为空 dict → 该块被丢弃，只剩一层
        assert len(out) == 1
        assert out[0]["type"] == "columns"


class TestIdempotent:
    def test_normalize_twice_is_stable(self):
        dirty = [
            {"type": "hero", "props": {"title": " a ", "cta_url": "javascript:x"}},
            {"type": "gallery", "props": {"images": ["/i.png"], "columns": 9}},
            {"type": "unknown"},
        ]
        once = B.normalize_blocks(dirty)
        twice = B.normalize_blocks(once)
        assert once == twice

    def test_is_valid_blocks(self):
        valid = B.normalize_blocks([{"type": "richtext", "props": {"markdown": "a"}}])
        assert B.is_valid_blocks(valid) is True
        assert B.is_valid_blocks([{"type": "richtext", "props": {"markdown": "a"}}]) is False
        assert B.is_valid_blocks("x") is False


class TestPublicDetail:
    """公开读只放行已发布页面；未发布与不存在都 404。"""

    @pytest.mark.asyncio
    async def test_published_page_returned(self, monkeypatch):
        class Row:
            id = 1
            title = "关于"
            slug = "about"
            blocks_data = '[{"type": "richtext", "id": null, "props": {"markdown": "hi"}}]'
            template_name = None
            is_published = True
            created_at = None
            updated_at = None

        monkeypatch.setattr(
            "src.api.v3.modules.content.page_builder.service.page_builder_crud",
            type("C", (), {"get_by": staticmethod(AsyncMock(return_value=Row()))})(),
        )
        data = await page_builder_service.public_detail_by_slug(None, "about")
        assert data["slug"] == "about"
        assert data["blocks_data"][0]["type"] == "richtext"

    @pytest.mark.asyncio
    async def test_unpublished_raises_404(self, monkeypatch):
        class Row:
            id = 1
            title = "草稿"
            slug = "draft"
            blocks_data = "[]"
            template_name = None
            is_published = False
            created_at = None
            updated_at = None

        monkeypatch.setattr(
            "src.api.v3.modules.content.page_builder.service.page_builder_crud",
            type("C", (), {"get_by": staticmethod(AsyncMock(return_value=Row()))})(),
        )
        with pytest.raises(NotFoundError):
            await page_builder_service.public_detail_by_slug(None, "draft")

    @pytest.mark.asyncio
    async def test_missing_raises_404(self, monkeypatch):
        monkeypatch.setattr(
            "src.api.v3.modules.content.page_builder.service.page_builder_crud",
            type("C", (), {"get_by": staticmethod(AsyncMock(return_value=None))})(),
        )
        with pytest.raises(NotFoundError):
            await page_builder_service.public_detail_by_slug(None, "nope")
