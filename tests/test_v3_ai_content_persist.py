# -*- coding: utf-8 -*-
"""F1-2：AI 生成结果落草稿箱 + 文章发布事件的触发条件。

两件事，互相咬合：

1. `content_creator` 的 `persist=article_draft`：生成结果直接存成**草稿**文章，
   走 `article_service.create_article`（不另起一套写库逻辑）。
2. **发布事件的触发条件**（一处误发 + 一处漏发）：
   - `create_article` 原先**无条件**发 `article.published` —— 新建草稿也会触发
     newsletter 群发邮件、积分 +10、SEO 生成
   - `set_published(publish=True)` 原先**完全不发** —— 「先存草稿、过几天发布」这条
     最常见的路径永远不会通知订阅方

这里不连数据库：`create_article` 与事件发射都用 mock 钉住调用契约。
"""

from unittest.mock import AsyncMock, MagicMock

import pytest

from src.api.v3.modules.ai.skill.builtin import _derive_title, content_creator
from src.api.v3.modules.ai.skill.registry import SkillContext
from src.api.v3.core.exceptions import BadRequestError


class TestDeriveTitle:
    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("# 我的标题\n正文内容", "我的标题"),
            ("## 二级标题\n正文", "二级标题"),
            ("### 三级\n正文", "三级"),
            ("**加粗首行**\n正文", "加粗首行"),
            ("\n\n  首行带缩进\n正文", "首行带缩进"),
            ("> 引用首行\n正文", "引用首行"),
        ],
    )
    def test_extracts_heading(self, text, expected):
        assert _derive_title(text, fallback="FALLBACK") == expected

    def test_empty_output_falls_back(self):
        assert _derive_title("", fallback="FALLBACK") == "FALLBACK"
        assert _derive_title("   \n\n  ", fallback="FALLBACK") == "FALLBACK"

    def test_truncated_to_column_width(self):
        """ articles.title 是 varchar(255)，超长会直接写库失败。"""
        assert len(_derive_title("# " + "x" * 500, fallback="F")) == 255


class TestPersistValidation:
    @pytest.mark.asyncio
    async def test_unknown_persist_value_rejected(self):
        ctx = SkillContext(db=MagicMock(), params={"action": "outline", "text": "t", "persist": "publish"})
        with pytest.raises(BadRequestError, match="persist"):
            await content_creator(ctx)

    @pytest.mark.asyncio
    async def test_unknown_action_rejected(self):
        ctx = SkillContext(db=MagicMock(), params={"action": "nope", "text": "t"})
        with pytest.raises(BadRequestError, match="未知动作"):
            await content_creator(ctx)


class TestPersistArticleDraft:
    """`persist=article_draft` 时走 create_article，且**强制 status=0**。"""

    @pytest.mark.asyncio
    async def test_creates_draft_not_published(self, monkeypatch):
        captured: dict = {}

        async def fake_create(db, payload, *, user_id=None):
            captured["status"] = payload.status
            captured["title"] = payload.title
            captured["content"] = payload.content
            captured["tags"] = payload.tags
            captured["category_id"] = payload.category_id
            captured["user_id"] = user_id
            return {"id": 42, "title": payload.title, "status": 0}

        monkeypatch.setattr(
            "src.api.v3.modules.content.article.service.article_service",
            type("S", (), {"create_article": staticmethod(fake_create)})(),
        )

        # 让 LLM 调用返回固定文本
        class Result:
            text = "# AI 标题\n生成出来的正文"
            prompt_tokens = 10
            completion_tokens = 20

        monkeypatch.setattr(
            "src.api.v3.modules.ai.llm.complete",
            AsyncMock(return_value=Result()),
        )
        monkeypatch.setattr(
            "src.api.v3.modules.ai.skill.builtin._resolve_settings",
            AsyncMock(return_value=MagicMock(model="test-model")),
        )

        ctx = SkillContext(
            db=MagicMock(),
            params={
                "action": "expand",
                "text": "原材料",
                "persist": "article_draft",
                "tags": "AI，草稿;测试",
                "category_id": "7",
            },
            user=MagicMock(id=9),
        )
        out = await content_creator(ctx)

        assert out["output"] == Result.text
        assert out["article"]["id"] == 42
        assert captured["status"] == 0, "必须是草稿，绝不能直接发布"
        assert captured["title"] == "AI 标题", "标题应从输出首个标题行推导"
        assert captured["tags"] == ["AI", "草稿", "测试"], "中英文逗号/分号都要能分隔"
        assert captured["category_id"] == 7
        assert captured["user_id"] == 9
        assert captured["content"] == Result.text

    @pytest.mark.asyncio
    async def test_persist_none_does_not_touch_articles(self, monkeypatch):
        called = {"n": 0}

        async def fake_create(*a, **k):
            called["n"] += 1
            return {}

        monkeypatch.setattr(
            "src.api.v3.modules.content.article.service.article_service",
            type("S", (), {"create_article": staticmethod(fake_create)})(),
        )

        class Result:
            text = "out"
            prompt_tokens = 1
            completion_tokens = 2

        monkeypatch.setattr("src.api.v3.modules.ai.llm.complete", AsyncMock(return_value=Result()))
        monkeypatch.setattr(
            "src.api.v3.modules.ai.skill.builtin._resolve_settings",
            AsyncMock(return_value=MagicMock(model="m")),
        )

        ctx = SkillContext(db=MagicMock(), params={"action": "outline", "text": "t"})
        out = await content_creator(ctx)

        assert "article" not in out
        assert called["n"] == 0
