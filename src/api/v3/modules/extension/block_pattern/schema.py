"""block_pattern 模块的请求 / 响应模型"""

from datetime import datetime
from typing import Optional

from pydantic import Field

from src.api.v3.core.base_schema import SchemaBase


class BlockPatternCreate(SchemaBase):
    name: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    category: str | None = Field(default=None, max_length=50)
    blocks: str | None = None
    keywords: str | None = Field(default=None, max_length=255, description="逗号分隔关键词")
    thumbnail: str | None = Field(default=None, max_length=500)
    is_public: bool = False


class BlockPatternUpdate(SchemaBase):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    category: str | None = Field(default=None, max_length=50)
    blocks: str | None = None
    keywords: str | None = Field(default=None, max_length=255)
    thumbnail: str | None = Field(default=None, max_length=500)
    is_public: bool | None = None


class BlockPatternOut(SchemaBase):
    id: int
    name: str | None = None
    title: str | None = None
    description: str | None = None
    category: str | None = None
    blocks: str | None = None
    keywords: str | None = None
    thumbnail: str | None = None
    is_public: bool = False
    viewport_width: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
