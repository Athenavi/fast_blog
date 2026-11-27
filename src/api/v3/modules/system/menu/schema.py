"""menu 模块的请求 / 响应模型"""

from datetime import datetime
from typing import List, Optional

from pydantic import Field

from src.api.v3.core.base_schema import SchemaBase


class MenuItemOut(SchemaBase):
    id: int
    menu_id: int
    parent_id: int | None = None
    title: str
    url: str | None = None
    target: str | None = None
    order_index: int = 0
    is_active: bool = True
    created_at: datetime | None = None
    children: list["MenuItemOut"] = Field(default_factory=list)


MenuItemOut.model_rebuild()


class MenuOut(SchemaBase):
    id: int
    name: str
    slug: str
    description: str | None = None
    is_active: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None
    items: list[MenuItemOut] = Field(default_factory=list)


class MenuCreate(SchemaBase):
    name: str = Field(min_length=1, max_length=100)
    slug: str = Field(min_length=1, max_length=100)
    description: str | None = None


class MenuUpdate(SchemaBase):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = None
    is_active: bool | None = None


class MenuItemCreate(SchemaBase):
    title: str = Field(min_length=1, max_length=200)
    url: str | None = Field(default=None, max_length=500)
    parent_id: int | None = None
    target: str = Field(default="_self")
    order_index: int = 0
    is_active: bool = True


class MenuItemUpdate(SchemaBase):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    url: str | None = Field(default=None, max_length=500)
    parent_id: int | None = None
    target: str | None = None
    order_index: int | None = None
    is_active: bool | None = None


class MenuItemOrder(SchemaBase):
    id: int
    order_index: int


class MenuItemOrderRequest(SchemaBase):
    items: list[MenuItemOrder] = Field(default_factory=list, description="菜单项新顺序")
