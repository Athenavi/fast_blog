"""social 模块的请求 / 响应模型"""

from datetime import datetime
from typing import Optional

from pydantic import Field

from src.api.v3.core.base_schema import SchemaBase


class OAuthAccountOut(SchemaBase):
    """令牌字段脱敏：只返回是否已取到 token"""

    id: int
    user_id: int | None = None
    provider: str | None = None
    provider_user_id: str | None = None
    has_token: bool = False
    token_expires_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class OAuthAccountQuery(SchemaBase):
    user_id: int | None = None
    provider: str | None = Field(default=None, max_length=50)
