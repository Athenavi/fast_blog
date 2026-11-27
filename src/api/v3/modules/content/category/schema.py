"""category 模块的请求 / 响应模型"""

from datetime import datetime
from typing import List, Optional

from pydantic import Field

from src.api.v3.core.base_schema import SchemaBase


class CategoryOut(SchemaBase):
    id: int
    name: str
    slug: str | None = None
    description: str | None = None
    parent_id: int | None = None
    sort_order: int = 0
    icon: str | None = None
    color: str | None = None
    is_visible: bool = True
    articles_count: int = 0
    created_at: datetime | None = None
    updated_at: datetime | None = None
    children: list["CategoryOut"] = Field(default_factory=list)


CategoryOut.model_rebuild()


class CategoryCreate(SchemaBase):
    name: str = Field(min_length=1, max_length=100)
    slug: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None, max_length=255)
    parent_id: int | None = None
    sort_order: int = 0
    icon: str | None = Field(default=None, max_length=255)
    color: str | None = Field(default=None, max_length=255)
    is_visible: bool = True


class CategoryUpdate(SchemaBase):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    slug: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None, max_length=255)
    parent_id: int | None = None
    sort_order: int | None = None
    icon: str | None = None
    color: str | None = None
    is_visible: bool | None = None


class CategoryMergeRequest(SchemaBase):
    """合并：把当前分类并入 `target_id`（其子分类与文章会一并迁移）"""

    target_id: int = Field(description="目标分类 id")
