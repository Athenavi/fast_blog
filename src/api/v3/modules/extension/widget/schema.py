"""widget 模块的请求 / 响应模型"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import Field

from src.api.v3.common.json_field import dump_json_field, parse_json_field
from src.api.v3.core.base_schema import SchemaBase

__all__ = [
    "WidgetOut",
    "WidgetCreate",
    "WidgetUpdate",
    "WidgetToggleRequest",
    "WidgetReorderItem",
    "WidgetReorderRequest",
    "WidgetTypeOut",
    "WidgetAreaOut",
    "parse_json_field",
    "dump_json_field",
]


class WidgetOut(SchemaBase):
    id: int
    widget_type: str
    area: str
    title: str | None = None
    config: Any | None = None
    order_index: int = 0
    is_active: bool = True
    conditions: Any | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class WidgetCreate(SchemaBase):
    widget_type: str = Field(min_length=1, max_length=50)
    area: str = Field(min_length=1, max_length=50)
    title: str | None = Field(default=None, max_length=255)
    config: dict[str, Any] | None = None
    order_index: int = 0
    is_active: bool = True
    conditions: dict[str, Any] | None = None


class WidgetUpdate(SchemaBase):
    title: str | None = Field(default=None, max_length=255)
    config: dict[str, Any] | None = None
    order_index: int | None = None
    is_active: bool | None = None
    conditions: dict[str, Any] | None = None


class WidgetToggleRequest(SchemaBase):
    is_active: bool


class WidgetReorderItem(SchemaBase):
    id: int
    order_index: int


class WidgetReorderRequest(SchemaBase):
    items: list[WidgetReorderItem] = Field(default_factory=list)


class WidgetTypeOut(SchemaBase):
    type: str | None = None
    name: str | None = None
    description: str | None = None
    category: str | None = None
    config_schema: Any | None = None
    model_config = {"extra": "allow"}


class WidgetAreaOut(SchemaBase):
    id: str | None = None
    name: str | None = None
    description: str | None = None
    model_config = {"extra": "allow"}
