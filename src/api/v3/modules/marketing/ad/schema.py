"""ad 模块的请求 / 响应模型"""

from datetime import datetime
from typing import Optional

from pydantic import Field

from src.api.v3.core.base_schema import SchemaBase


class AdPlacementCreate(SchemaBase):
    name: str = Field(min_length=1, max_length=100)
    code: str = Field(min_length=1, max_length=50, pattern="^[a-z0-9_-]+$", description="广告位代码（唯一）")
    description: str | None = None
    position: str = Field(default="sidebar", max_length=50, description="位置 header/sidebar/footer/content")
    width: int | None = Field(default=None, ge=0)
    height: int | None = Field(default=None, ge=0)
    is_active: bool = True


class AdPlacementUpdate(SchemaBase):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    code: str | None = Field(default=None, min_length=1, max_length=50, pattern="^[a-z0-9_-]+$")
    description: str | None = None
    position: str | None = Field(default=None, max_length=50)
    width: int | None = Field(default=None, ge=0)
    height: int | None = Field(default=None, ge=0)
    is_active: bool | None = None


class AdPlacementOut(SchemaBase):
    id: int
    name: str | None = None
    code: str | None = None
    description: str | None = None
    position: str | None = None
    width: int | None = None
    height: int | None = None
    is_active: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None


class AdCreate(SchemaBase):
    title: str = Field(min_length=1, max_length=255)
    content: str | None = None
    image_url: str | None = Field(default=None, max_length=500)
    link_url: str | None = Field(default=None, max_length=500)
    alt_text: str | None = Field(default=None, max_length=255)
    ad_type: str = Field(default="image", max_length=30, description="image/text/code")
    placement_id: int | None = None
    start_date: datetime | None = None
    end_date: datetime | None = None
    budget: float | None = None
    cost_per_click: float | None = None
    cost_per_impression: float | None = None
    is_active: bool = True
    priority: int = Field(default=0, ge=0)
    target_audience: str | None = Field(default=None, max_length=100)
    device_targeting: str | None = Field(default=None, max_length=100)
    geo_targeting: str | None = Field(default=None, max_length=100)


class AdUpdate(SchemaBase):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    content: str | None = None
    image_url: str | None = Field(default=None, max_length=500)
    link_url: str | None = Field(default=None, max_length=500)
    alt_text: str | None = Field(default=None, max_length=255)
    ad_type: str | None = Field(default=None, max_length=30)
    placement_id: int | None = None
    start_date: datetime | None = None
    end_date: datetime | None = None
    budget: float | None = None
    cost_per_click: float | None = None
    cost_per_impression: float | None = None
    is_active: bool | None = None
    priority: int | None = Field(default=None, ge=0)
    target_audience: str | None = Field(default=None, max_length=100)
    device_targeting: str | None = Field(default=None, max_length=100)
    geo_targeting: str | None = Field(default=None, max_length=100)


class AdOut(SchemaBase):
    id: int
    title: str | None = None
    content: str | None = None
    image_url: str | None = None
    link_url: str | None = None
    alt_text: str | None = None
    ad_type: str | None = None
    placement_id: int | None = None
    start_date: datetime | None = None
    end_date: datetime | None = None
    click_count: int = 0
    impression_count: int = 0
    budget: float | None = None
    cost_per_click: float | None = None
    cost_per_impression: float | None = None
    is_active: bool = True
    priority: int = 0
    target_audience: str | None = None
    device_targeting: str | None = None
    geo_targeting: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class AdStatsOut(SchemaBase):
    total_ads: int = 0
    active_ads: int = 0
    total_clicks: int = 0
    total_impressions: int = 0
    total_budget: float = 0.0
