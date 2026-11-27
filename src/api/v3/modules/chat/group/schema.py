"""chat.group 模块的请求 / 响应模型"""

from datetime import datetime
from typing import Optional

from pydantic import Field

from src.api.v3.core.base_schema import SchemaBase


class ChatGroupCreate(SchemaBase):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=255)
    avatar: str | None = Field(default=None, max_length=255)
    creator: int = Field(description="创建者用户 ID")
    is_active: bool = True


class ChatGroupUpdate(SchemaBase):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=255)
    avatar: str | None = Field(default=None, max_length=255)
    is_active: bool | None = None


class ChatGroupOut(SchemaBase):
    id: int
    name: str | None = None
    description: str | None = None
    avatar: str | None = None
    creator: int | None = None
    member_count: int = 0
    last_message_at: datetime | None = None
    is_active: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None


class GroupMemberAdd(SchemaBase):
    user_id: int = Field(description="被加入的用户 ID")
    role: str = Field(default="member", description="owner/admin/member")


class GroupMemberUpdate(SchemaBase):
    role: str | None = Field(default=None, description="owner/admin/member")
    is_muted: bool | None = None


class GroupMemberOut(SchemaBase):
    id: int
    group: int
    user: int
    role: str | None = None
    joined_at: datetime | None = None
    last_read_at: datetime | None = None
    is_muted: bool = False
