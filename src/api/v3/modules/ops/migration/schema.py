"""migration 模块的请求 / 响应模型"""

import json
from datetime import datetime
from typing import Optional

from pydantic import Field, field_validator

from src.api.v3.core.base_schema import SchemaBase


class MigrationTaskCreate(SchemaBase):
    task_name: str = Field(min_length=1, max_length=200)
    source_platform: str = Field(max_length=50, description="来源平台（wordpress/jekyll/hexo…）")
    config: dict | None = Field(default=None, description="任务配置（JSON，由导入器解释）")
    total_items: int = Field(default=0, ge=0)


class MigrationTaskUpdate(SchemaBase):
    task_name: str | None = Field(default=None, min_length=1, max_length=200)
    config: dict | None = None
    total_items: int | None = Field(default=None, ge=0)


class MigrationTaskOut(SchemaBase):
    id: int
    task_name: str | None = None
    source_platform: str | None = None
    status: str | None = None
    config: dict | None = None
    progress: int = 0
    total_items: int = 0
    migrated_items: int = 0
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_by: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @field_validator("config", mode="before")
    @classmethod
    def _parse_config(cls, v: object) -> object:
        """DB 列是 JSON 字符串，序列化时转字典"""
        if isinstance(v, str) and v:
            try:
                return json.loads(v)
            except json.JSONDecodeError:
                return {"raw": v}
        return v


class MigrationLogOut(SchemaBase):
    id: int
    task_id: int
    log_level: str | None = None
    message: str | None = None
    item_type: str | None = None
    item_id: int | None = None
    created_at: datetime | None = None
