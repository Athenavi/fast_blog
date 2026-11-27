"""setting 模块的请求 / 响应模型"""

from datetime import datetime
from typing import Any, List, Optional

from pydantic import Field

from src.api.v3.core.base_schema import SchemaBase


class SettingOut(SchemaBase):
    id: int
    setting_key: str
    setting_value: str | None = None
    parsed_value: Any | None = Field(default=None, description="按 setting_type 解析后的值")
    setting_type: str | None = None
    description: str | None = None
    is_public: bool = False
    created_at: datetime | None = None
    updated_at: datetime | None = None


class SettingUpsert(SchemaBase):
    setting_key: str = Field(min_length=1, max_length=100)
    setting_value: str | None = None
    setting_type: str = Field(default="string", description="string / int / float / bool / json")
    description: str | None = None
    is_public: bool = False


class SettingValueUpdate(SchemaBase):
    setting_value: str | None = None
    setting_type: str | None = None
    description: str | None = None
    is_public: bool | None = None


class SettingBatchUpsert(SchemaBase):
    items: list[SettingUpsert] = Field(default_factory=list, description="批量写入（按 key upsert）")
