"""group 模块的请求 / 响应模型"""

from datetime import datetime
from typing import List, Optional

from pydantic import Field

from src.api.v3.core.base_schema import SchemaBase


class PermissionGroupOut(SchemaBase):
    id: int
    name: str | None = None
    code: str | None = None
    description: str | None = None
    parent_id: int | None = None
    sort_order: int = 0
    owner_id: int | None = None
    is_active: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None
    #: 统计字段（列表/详情时填充）
    member_count: int = 0
    children: list["PermissionGroupOut"] = Field(default_factory=list)


PermissionGroupOut.model_rebuild()


class PermissionGroupCreate(SchemaBase):
    name: str = Field(min_length=1, max_length=100)
    code: str = Field(min_length=1, max_length=100, description="组标识（唯一）")
    description: str | None = Field(default=None, max_length=255)
    parent_id: int | None = None
    sort_order: int = 0
    owner_id: int | None = Field(default=None, description="组长用户 id")
    is_active: bool = True


class PermissionGroupUpdate(SchemaBase):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    code: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=255)
    parent_id: int | None = None
    sort_order: int | None = None
    owner_id: int | None = None
    is_active: bool | None = None


class GroupMemberOut(SchemaBase):
    id: int
    username: str | None = None
    email: str | None = None
    is_active: bool = True


class GroupMemberAssign(SchemaBase):
    user_ids: list[int] = Field(default_factory=list, description="全量覆盖该组成员")


class GroupRoleOut(SchemaBase):
    id: int
    name: str | None = None
    slug: str | None = None
    data_scope: int | None = None


class GroupRoleAssign(SchemaBase):
    role_ids: list[int] = Field(
        default_factory=list, description="绑定到该组的角色（配合 roles.data_scope=5 使用）"
    )
