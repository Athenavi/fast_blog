"""email 模块的请求 / 响应模型"""

from datetime import datetime
from typing import Optional

from pydantic import Field

from src.api.v3.core.base_schema import SchemaBase


class EmailConfigCreate(SchemaBase):
    provider: str = Field(default="smtp", max_length=30, description="smtp/sendgrid/mailgun…")
    api_key: str | None = Field(default=None, max_length=255)
    smtp_host: str | None = Field(default=None, max_length=200)
    smtp_port: int | None = Field(default=None, ge=1, le=65535)
    smtp_username: str | None = Field(default=None, max_length=200)
    smtp_password: str | None = Field(default=None, max_length=255)
    from_email: str = Field(max_length=200)
    from_name: str | None = Field(default=None, max_length=200)
    enable_batch_sending: bool = False
    batch_size: int = Field(default=50, ge=1)
    daily_limit: int = Field(default=1000, ge=1)
    is_active: bool = True


class EmailConfigUpdate(SchemaBase):
    provider: str | None = Field(default=None, max_length=30)
    api_key: str | None = Field(default=None, max_length=255)
    smtp_host: str | None = Field(default=None, max_length=200)
    smtp_port: int | None = Field(default=None, ge=1, le=65535)
    smtp_username: str | None = Field(default=None, max_length=200)
    smtp_password: str | None = Field(default=None, max_length=255)
    from_email: str | None = Field(default=None, max_length=200)
    from_name: str | None = Field(default=None, max_length=200)
    enable_batch_sending: bool | None = None
    batch_size: int | None = Field(default=None, ge=1)
    daily_limit: int | None = Field(default=None, ge=1)
    is_active: bool | None = None


class EmailConfigOut(SchemaBase):
    """凭据脱敏：api_key / smtp_password 只返回是否已设置的布尔位"""

    id: int
    provider: str | None = None
    has_api_key: bool = False
    smtp_host: str | None = None
    smtp_port: int | None = None
    smtp_username: str | None = None
    has_smtp_password: bool = False
    from_email: str | None = None
    from_name: str | None = None
    enable_batch_sending: bool = False
    batch_size: int = 50
    daily_limit: int = 1000
    is_active: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None


class EmailSubscriptionOut(SchemaBase):
    id: int
    user_id: int | None = None
    subscribed: bool = False
    created_at: datetime | None = None
