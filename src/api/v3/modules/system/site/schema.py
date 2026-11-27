"""site 模块的请求 / 响应模型"""

import json
from datetime import datetime
from typing import Optional

from pydantic import Field, field_validator

from src.api.v3.core.base_schema import SchemaBase


def _loads_json(value):  # noqa: ANN001, ANN202 - pydantic validator
    """JSON 字符串列容错解析：非法/空值原样返回 None（列里存的是 JSON 字符串）"""
    if value is None or isinstance(value, (list, dict)):
        return value
    try:
        return json.loads(value)
    except (ValueError, TypeError):
        return None


class SiteCreate(SchemaBase):
    name: str = Field(min_length=1, max_length=255)
    slug: str = Field(min_length=1, max_length=100, description="站点标识，创建后锁定")
    domain: str = Field(min_length=1, max_length=255, description="主域名")
    additional_domains: list[str] | None = Field(default=None, description="附加域名列表")
    description: str | None = None
    logo_url: str | None = Field(default=None, max_length=500)
    favicon_url: str | None = Field(default=None, max_length=500)
    theme: str = Field(default="default", max_length=100)
    language: str = Field(default="en", max_length=10)
    timezone: str = Field(default="UTC", max_length=50)
    settings: dict | None = Field(default=None, description="站点设置（JSON）")
    is_active: bool = True
    is_default: bool = False


class SiteUpdate(SchemaBase):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    domain: str | None = Field(default=None, min_length=1, max_length=255)
    additional_domains: list[str] | None = None
    description: str | None = None
    logo_url: str | None = Field(default=None, max_length=500)
    favicon_url: str | None = Field(default=None, max_length=500)
    theme: str | None = Field(default=None, max_length=100)
    language: str | None = Field(default=None, max_length=10)
    timezone: str | None = Field(default=None, max_length=50)
    settings: dict | None = None
    is_active: bool | None = None
    is_default: bool | None = None


class SiteDomainsUpdate(SchemaBase):
    """站点域名配置（``additional_domains`` 存 JSON 数组，与既有约定一致）"""

    domain: str | None = Field(default=None, max_length=255, description="主域名")
    additional_domains: list[str] | None = Field(
        default=None, max_length=50, description="附加域名（按 Host 解析时一并匹配）"
    )


class SiteMemberCreate(SchemaBase):
    """站点成员加入 / 更新"""

    user_id: int = Field(ge=1)
    role: str = Field(default="member", max_length=50, description="站点内角色：owner / admin / member")
    is_active: bool = True


class SiteOut(SchemaBase):
    id: int
    name: str | None = None
    slug: str | None = None
    domain: str | None = None
    additional_domains: list[str] | None = None
    description: str | None = None
    logo_url: str | None = None
    favicon_url: str | None = None
    theme: str | None = None
    language: str | None = None
    timezone: str | None = None
    settings: dict | None = None
    is_active: bool = True
    is_default: bool = False
    created_at: datetime | None = None
    updated_at: datetime | None = None

    # JSON 字符串列：from_attributes 直灌 str 会 ValidationError，先解析
    @field_validator("additional_domains", "settings", mode="before")
    @classmethod
    def _parse_json_columns(cls, value):  # noqa: ANN001, ANN202
        return _loads_json(value)
