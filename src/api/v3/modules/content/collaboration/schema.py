"""collaboration 模块的请求 / 响应模型

五块：工作区（workspace）/ 成员（member）/ 任务（task）/ 团队评论（comment）/ 邀请（invite）。

``role`` / ``status`` / ``priority`` / ``target_type`` 的合法值在这里集中声明，
由 ``service`` 做白名单校验（与 v2 的 ``TeamRole`` 层级一致：
``viewer < editor < admin < owner``）。
"""

from datetime import datetime
from typing import Optional

from pydantic import Field

from src.api.v3.core.base_schema import SchemaBase

#: 邀请目标类型（泛化：文章协作编辑 / 工作区邀请）
TARGET_TYPES: tuple[str, ...] = ("article", "workspace")
#: 邀请授予的权限
INVITE_PERMISSIONS: tuple[str, ...] = ("view", "edit")

#: 工作区成员角色与层级（层级用于权限判定）
MEMBER_ROLES: tuple[str, ...] = ("viewer", "editor", "admin", "owner")
ROLE_LEVELS: dict[str, int] = {"viewer": 1, "editor": 2, "admin": 3, "owner": 4}

#: 任务状态 / 优先级
TASK_STATUSES: tuple[str, ...] = ("pending", "in_progress", "completed", "cancelled")
TASK_PRIORITIES: tuple[str, ...] = ("low", "medium", "high", "urgent")


# ---------------------------------------------------------------- 工作区
class WorkspaceCreate(SchemaBase):
    name: str = Field(min_length=1, max_length=255)
    slug: str | None = Field(default=None, max_length=255, description="留空则按 name 生成")
    description: str | None = None


class WorkspaceUpdate(SchemaBase):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    is_active: bool | None = None


class WorkspaceOut(SchemaBase):
    id: int
    name: str | None = None
    slug: str | None = None
    description: str | None = None
    owner_id: int | None = None
    is_active: bool = True
    member_count: int = 0
    created_at: datetime | None = None
    updated_at: datetime | None = None


# ---------------------------------------------------------------- 成员
class MemberAdd(SchemaBase):
    user_id: int
    role: str = Field(default="viewer", max_length=20)


class MemberRoleUpdate(SchemaBase):
    role: str = Field(max_length=20)


class MemberOut(SchemaBase):
    id: int
    workspace_id: int | None = None
    user_id: int | None = None
    role: str | None = None
    joined_at: datetime | None = None
    is_active: bool = True
    username: str | None = None
    email: str | None = None


# ---------------------------------------------------------------- 任务
class TaskCreate(SchemaBase):
    title: str = Field(min_length=1, max_length=255)
    description: str | None = None
    assigned_to: int | None = None
    priority: str = Field(default="medium", max_length=20)
    due_date: datetime | None = None


class TaskUpdate(SchemaBase):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    status: str | None = Field(default=None, max_length=20)
    priority: str | None = Field(default=None, max_length=20)
    assigned_to: int | None = None
    due_date: datetime | None = None


class TaskOut(SchemaBase):
    id: int
    workspace_id: int | None = None
    title: str | None = None
    description: str | None = None
    status: str | None = None
    priority: str | None = None
    assigned_to: int | None = None
    created_by: int | None = None
    due_date: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


# ---------------------------------------------------------------- 团队评论
class CommentCreate(SchemaBase):
    content_type: str = Field(min_length=1, max_length=50, description="如 article / page")
    content_id: int
    text: str = Field(min_length=1, description="评论正文（入库前 HTML 转义）")
    parent_id: int | None = Field(default=None, description="父评论 ID（支持嵌套回复）")
    mentions: list[int] | None = Field(default=None, description="@ 到的用户 ID 列表")


class CommentUpdate(SchemaBase):
    text: str = Field(min_length=1)


class CommentOut(SchemaBase):
    id: int
    content_type: str | None = None
    content_id: int | None = None
    author_id: int | None = None
    author_name: str | None = None
    parent_id: int | None = None
    text: str | None = None
    mentions: list[int] | None = None
    is_resolved: bool = False
    resolved_by: int | None = None
    resolved_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


# ---------------------------------------------------------------- 邀请
class InviteCreate(SchemaBase):
    target_type: str = Field(min_length=1, max_length=50, description="article / workspace")
    target_id: int
    permission: str = Field(default="edit", max_length=20)
    expire_hours: int = Field(default=24, ge=1, le=24 * 30, description="有效小时数")
    max_uses: int = Field(default=0, ge=0, description="最大使用次数，0 = 不限")


class InviteOut(SchemaBase):
    id: int
    invite_code: str | None = None
    target_type: str | None = None
    target_id: int | None = None
    permission: str | None = None
    creator_id: int | None = None
    expires_at: datetime | None = None
    max_uses: int = 0
    use_count: int = 0
    is_active: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None


class InviteAcceptRequest(SchemaBase):
    invite_code: str = Field(min_length=1, max_length=64)


# ---------------------------------------------------------------- 协同文档
class DocumentSaveRequest(SchemaBase):
    """把前端上报的 HTML 快照落库（CRDT 二进制状态走 Redis，见 yjs_service）"""

    html: str = Field(min_length=1, description="富文本正文的 HTML 快照")
    change_summary: str | None = Field(default=None, max_length=255)
