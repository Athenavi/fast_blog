"""log 模块的请求 / 响应模型"""

from typing import Any, Dict, List, Optional

from pydantic import Field

from src.api.v3.core.base_schema import SchemaBase


class AuditLogOut(SchemaBase):
    id: int | None = None
    user_id: int | None = None
    user_name: str | None = None
    action: str | None = None
    level: str | None = None
    resource_type: str | None = None
    resource_id: str | None = None
    description: str | None = None
    ip_address: str | None = None
    created_at: Any | None = None


class AuditCleanupRequest(SchemaBase):
    days: int = Field(default=90, ge=1, le=3650, description="保留最近 N 天，更早的删除")


class AuditExportResult(SchemaBase):
    format: str
    content: str
    count: int = 0


class LockedUserOut(SchemaBase):
    username: str | None = None
    failed_attempts: int | None = None
    locked_until: str | None = None
    last_attempt: str | None = None


class LoginHistoryOut(SchemaBase):
    username: str
    history: list[dict[str, Any]] = Field(default_factory=list)
    count: int = 0


class SecurityStatsOut(SchemaBase):
    username: str
    stats: dict[str, Any] = Field(default_factory=dict)
