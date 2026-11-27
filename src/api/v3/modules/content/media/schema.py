"""media 模块的请求 / 响应模型"""

from datetime import datetime
from typing import List, Optional

from pydantic import Field

from src.api.v3.core.base_schema import SchemaBase


class MediaOut(SchemaBase):
    """媒体条目（不含 ``file_path``，避免暴露服务器磁盘结构）"""

    id: int
    user_id: int | None = None
    filename: str | None = None
    original_filename: str | None = None
    file_url: str | None = None
    file_size: int | None = None
    mime_type: str | None = None
    file_type: str | None = None
    width: int | None = None
    height: int | None = None
    duration: int | None = None
    thumbnail_url: str | None = None
    description: str | None = None
    alt_text: str | None = None
    is_public: bool = True
    download_count: int = 0
    category: str | None = None
    tags: list[str] = Field(default_factory=list, description="逗号分隔字段解析后的列表")
    folder_id: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class MediaUpdate(SchemaBase):
    description: str | None = Field(default=None, max_length=255)
    alt_text: str | None = Field(default=None, max_length=255)
    category: str | None = Field(default=None, max_length=100)
    tags: list[str] | None = None
    folder_id: int | None = None
    is_public: bool | None = None


class MediaBatchDeleteRequest(SchemaBase):
    ids: list[int] = Field(min_length=1)


class MediaBatchUpdateRequest(SchemaBase):
    """批量更新：只提交需要改的字段；`folder_id` 显式传 null 表示移出文件夹"""

    ids: list[int] = Field(min_length=1, description="媒体 id 列表")
    is_public: bool | None = None
    folder_id: int | None = None


class MediaFolderOut(SchemaBase):
    id: int
    name: str
    parent_id: int | None = None
    user_id: int | None = None
    description: str | None = None
    sort_order: int = 0
    is_public: bool = True
    media_count: int = 0
    created_at: datetime | None = None
    updated_at: datetime | None = None
    children: list["MediaFolderOut"] = Field(default_factory=list)


MediaFolderOut.model_rebuild()


class MediaFolderCreate(SchemaBase):
    name: str = Field(min_length=1, max_length=255)
    parent_id: int | None = None
    description: str | None = Field(default=None, max_length=255)
    sort_order: int = 0
    is_public: bool = True


class MediaFolderUpdate(SchemaBase):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    parent_id: int | None = None
    description: str | None = Field(default=None, max_length=255)
    sort_order: int | None = None
    is_public: bool | None = None
