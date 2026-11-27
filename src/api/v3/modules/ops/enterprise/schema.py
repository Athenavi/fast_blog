"""enterprise 模块的请求 / 响应模型

企业许可证（license）与数据保留策略（data retention policy）。
``features`` 列在库中是 JSON 字符串：入参为 ``list[str]``、落库 ``json.dumps``、
出参经 ``field_validator(mode="before")`` 解析回列表（样板见 vip schema）。
"""

import json
from datetime import datetime
from typing import Optional

from pydantic import Field, field_validator

from src.api.v3.core.base_schema import SchemaBase


# ---------------------------------------------------------------- 企业许可证
class EnterpriseLicenseCreate(SchemaBase):
    license_key: str = Field(min_length=1, max_length=255)
    license_type: str = Field(default="professional", max_length=50)
    company_name: str | None = Field(default=None, max_length=255)
    contact_email: str | None = Field(default=None, max_length=255)
    max_sites: int = Field(default=-1, ge=-1, description="最大站点数（-1 表示无限）")
    features: list[str] | None = Field(default=None, description="功能列表（JSON 列表）")
    valid_from: datetime | None = None
    valid_until: datetime | None = None
    is_active: bool = True
    support_level: str = Field(default="standard", max_length=50)
    sla_enabled: bool = False
    sla_uptime_guarantee: float | None = Field(
        default=None, ge=0, le=100, description="SLA 可用性保证（如 99.9）"
    )


class EnterpriseLicenseUpdate(SchemaBase):
    license_key: str | None = Field(default=None, min_length=1, max_length=255)
    license_type: str | None = Field(default=None, max_length=50)
    company_name: str | None = Field(default=None, max_length=255)
    contact_email: str | None = Field(default=None, max_length=255)
    max_sites: int | None = Field(default=None, ge=-1)
    features: list[str] | None = None
    valid_from: datetime | None = None
    valid_until: datetime | None = None
    is_active: bool | None = None
    support_level: str | None = Field(default=None, max_length=50)
    sla_enabled: bool | None = None
    sla_uptime_guarantee: float | None = Field(default=None, ge=0, le=100)


class EnterpriseLicenseOut(SchemaBase):
    id: int
    license_key: str | None = None
    license_type: str = "professional"
    company_name: str | None = None
    contact_email: str | None = None
    max_sites: int = -1
    features: list[str] | None = None
    valid_from: datetime | None = None
    valid_until: datetime | None = None
    is_active: bool = True
    support_level: str = "standard"
    sla_enabled: bool = False
    sla_uptime_guarantee: float | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @field_validator("features", mode="before")
    @classmethod
    def _parse_features(cls, v: object) -> object:
        """DB 列是 JSON 字符串，序列化时转列表"""
        if isinstance(v, str) and v:
            try:
                return json.loads(v)
            except json.JSONDecodeError:
                return [v]
        return v


# ---------------------------------------------------------------- 数据保留策略
class DataRetentionPolicyCreate(SchemaBase):
    data_category: str = Field(
        min_length=1, max_length=50, description="数据类别（如 audit_log/notification/analytics）"
    )
    retention_days: int = Field(ge=1, description="保留天数")
    action: str = Field(default="delete", max_length=50, description="到期动作（delete/archive）")
    is_active: bool = True


class DataRetentionPolicyUpdate(SchemaBase):
    data_category: str | None = Field(default=None, min_length=1, max_length=50)
    retention_days: int | None = Field(default=None, ge=1)
    action: str | None = Field(default=None, max_length=50)
    is_active: bool | None = None


class DataRetentionPolicyOut(SchemaBase):
    id: int
    data_category: str
    retention_days: int
    action: str = "delete"
    is_active: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None
