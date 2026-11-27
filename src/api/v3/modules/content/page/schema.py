"""page 模块的请求 / 响应模型"""

from datetime import datetime
from typing import List, Optional

from pydantic import Field

from src.api.v3.core.base_schema import SchemaBase

STATUS_DRAFT = 0
STATUS_PUBLISHED = 1


class PageOut(SchemaBase):
    """列表用：不含正文"""

    id: int
    title: str | None = None
    slug: str | None = None
    excerpt: str | None = None
    template: str | None = None
    status: int | None = None
    author_id: int | None = None
    parent_id: int | None = None
    order_index: int = 0
    meta_title: str | None = None
    meta_description: str | None = None
    meta_keywords: str | None = None
    published_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class PageDetailOut(PageOut):
    content: str | None = None


class PageCreate(SchemaBase):
    title: str = Field(min_length=1, max_length=255)
    slug: str | None = Field(default=None, max_length=255)
    content: str | None = None
    excerpt: str | None = Field(default=None, max_length=255)
    template: str | None = Field(default=None, max_length=255)
    status: int = Field(default=STATUS_DRAFT, description="0 草稿 / 1 已发布")
    parent_id: int | None = None
    order_index: int = 0
    meta_title: str | None = Field(default=None, max_length=255)
    meta_description: str | None = Field(default=None, max_length=255)
    meta_keywords: str | None = Field(default=None, max_length=255)


class PageUpdate(SchemaBase):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    slug: str | None = Field(default=None, max_length=255)
    content: str | None = None
    excerpt: str | None = Field(default=None, max_length=255)
    template: str | None = Field(default=None, max_length=255)
    status: int | None = None
    parent_id: int | None = None
    order_index: int | None = None
    meta_title: str | None = None
    meta_description: str | None = None
    meta_keywords: str | None = None


class PagePublishRequest(SchemaBase):
    publish: bool = Field(default=True, description="true=发布，false=转草稿")


class PageBatchDeleteRequest(SchemaBase):
    ids: list[int] = Field(min_length=1)
