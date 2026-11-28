# -*- coding: utf-8 -*-
"""文章发布事件的触发条件（`article.published`）。

修的是两个互补的错：

| 路径 | 修前 | 后果 |
|---|---|---|
| `create_article(status=0)` 新建草稿 | **无条件发** `article.published` | 订阅方误触发：newsletter 给全站订阅者发邮件、积分 +10、SEO 插件生成元信息 |
| `set_published(publish=True)` 草稿→发布 | **完全不发** | 「先存草稿、过几天发布」这条最常见的路径永远不通知订阅方 |

正确语义：**只有状态真正进入"已发布"的那一刻才发**——
新建即发布要发、草稿转发布要发、重复发布不重复发、新建草稿不发。

不连数据库：crud 与事件发射全部 mock，只钉调用契约。
"""

from unittest.mock import AsyncMock, MagicMock

import pytest

from src.api.v3.modules.content.article import service as article_module
from src.api.v3.modules.content.article.schema import ArticleCreate
from src.api.v3.modules.content.article.service import article_service

STATUS_DRAFT = 0
STATUS_PUBLISHED = 1


def _fake_row(**over):
    row = MagicMock()
    row.id = 7
    row.title = "标题"
    row.slug = "title"
    row.excerpt = ""
    row.user = 3
    row.category = None
    row.tags_list = "a;b"
    row.published_at = None
    row.status = STATUS_DRAFT
    for k, v in over.items():
        setattr(row, k, v)
    return row


@pytest.fixture
def captured(monkeypatch):
    """把 create_article / set_published 的周边依赖全部替换，只记录事件发射。"""
    events: list[str] = []

    async def fake_emit(name, payload):
        events.append(name)

    async def fake_create(db, data):
        return _fake_row(status=data.get("status", STATUS_DRAFT))

    async def fake_update(db, obj, data):
        for k, v in data.items():
            setattr(obj, k, v)
        return obj

    async def fake_get_article(db, article_id):
        return {"id": article_id, "status": STATUS_PUBLISHED}

    monkeypatch.setattr(article_module, "_emit_article_event", fake_emit)
    monkeypatch.setattr(article_module, "ensure_new_content_publish_allowed", AsyncMock())
    monkeypatch.setattr(article_module, "ensure_publish_allowed", AsyncMock())
    monkeypatch.setattr(
        article_module,
        "article_crud",
        type("C", (), {
            "exists": staticmethod(AsyncMock(return_value=False)),
            "create": staticmethod(fake_create),
            "get": staticmethod(AsyncMock(return_value=_fake_row())),
            "update": staticmethod(fake_update),
        })(),
    )
    monkeypatch.setattr(article_service, "_invalidate", AsyncMock())
    monkeypatch.setattr(article_service, "_upsert_content", AsyncMock())
    monkeypatch.setattr(article_service, "get_article", fake_get_article)
    monkeypatch.setattr(article_module, "_assert_article_write", AsyncMock())
    return events


class TestCreate:
    @pytest.mark.asyncio
    async def test_draft_create_does_not_emit_published(self, captured):
        """新建草稿不该惊动 newsletter / 积分 / SEO —— 这是原先的误发路径。"""
        await article_service.create_article(
            AsyncMock(), ArticleCreate(title="草稿", content="正文", status=STATUS_DRAFT)
        )
        assert "article.published" not in captured

    @pytest.mark.asyncio
    async def test_publish_on_create_emits_published(self, captured):
        """新建即发布仍然是"进入已发布状态"，要发。"""
        await article_service.create_article(
            AsyncMock(), ArticleCreate(title="直接发", content="正文", status=STATUS_PUBLISHED)
        )
        assert captured.count("article.published") == 1


class TestSetPublished:
    @pytest.mark.asyncio
    async def test_draft_to_published_emits(self, captured):
        """先存草稿、再发布 —— 这条最常见路径原先完全不发事件。"""
        await article_service.set_published(MagicMock(), 7, True)
        assert captured.count("article.published") == 1

    @pytest.mark.asyncio
    async def test_already_published_does_not_repeat(self, captured, monkeypatch):
        """对已发布的文章再点一次发布，不应重复通知订阅者。"""
        monkeypatch.setattr(
            article_module,
            "article_crud",
            type("C", (), {
                "get": staticmethod(AsyncMock(return_value=_fake_row(status=STATUS_PUBLISHED))),
                "update": staticmethod(AsyncMock(return_value=_fake_row(status=STATUS_PUBLISHED))),
            })(),
        )
        await article_service.set_published(MagicMock(), 7, True)
        assert "article.published" not in captured

    @pytest.mark.asyncio
    async def test_unpublish_does_not_emit(self, captured):
        """撤回不是发布，不该发 published。"""
        await article_service.set_published(MagicMock(), 7, False)
        assert "article.published" not in captured
