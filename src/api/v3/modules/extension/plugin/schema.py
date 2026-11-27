"""plugin 模块的请求 / 响应模型"""

from typing import Any, Dict, List, Optional

from pydantic import Field

from src.api.v3.core.base_schema import SchemaBase


class PluginOut(SchemaBase):
    """插件信息（字段随 ``BasePlugin.get_info()`` 变化，保持宽松）"""

    slug: str | None = None
    name: str | None = None
    version: str | None = None
    description: str | None = None
    author: str | None = None
    category: str | None = None
    icon: str | None = None
    is_active: bool | None = None
    is_installed: bool | None = None
    capabilities: list[str] | None = None
    tags: list[str] | None = None
    settings: dict[str, Any] | None = None
    settings_schema: Any | None = None
    model_config = {"extra": "allow"}


class PluginSettingsUpdate(SchemaBase):
    settings: dict[str, Any] = Field(default_factory=dict, description="要写入的配置项")


class PluginActionRequest(SchemaBase):
    """插件自定义动作（自 v2 ``POST /api/v2/plugins/{slug}/action`` 平移）"""

    action: str = Field(min_length=1, description="插件方法名")
    params: dict[str, Any] = Field(default_factory=dict, description="动作参数（展开为关键字参数）")


class PluginSettingsOut(SchemaBase):
    slug: str
    settings: dict[str, Any] = Field(default_factory=dict)
    settings_schema: Any | None = None


class PluginScanOut(SchemaBase):
    new_plugins: list[str] = Field(default_factory=list)
    count: int = 0


class PluginActionOut(SchemaBase):
    slug: str
    action: str
    success: bool = True
    detail: str | None = None
