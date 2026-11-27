"""theme 模块的请求 / 响应模型"""

from typing import Any, Dict, List, Optional

from pydantic import Field

from src.api.v3.core.base_schema import SchemaBase


class ThemeInfoOut(SchemaBase):
    """当前主题信息（字段随 ``ThemePlugin.get_info()`` 变化，保持宽松）"""

    slug: str | None = None
    name: str | None = None
    version: str | None = None
    description: str | None = None
    author: str | None = None
    screenshot: str | None = None
    supports: Any | None = None
    is_active: bool | None = None
    model_config = {"extra": "allow"}


class ThemeConfigOut(SchemaBase):
    slug: str | None = None
    settings: dict[str, Any] = Field(default_factory=dict)
    component_slots: dict[str, Any] = Field(default_factory=dict)
    settings_schema: Any | None = None


class ThemeConfigUpdate(SchemaBase):
    settings: dict[str, Any] = Field(default_factory=dict, description="主题设置项")
    component_slots: dict[str, Any] | None = Field(
        default=None, description="组件槽位映射（当前主题实现不支持时会被忽略并记录告警）"
    )


class ThemeCssOut(SchemaBase):
    slug: str | None = None
    css: str = ""
    length: int = 0


class ThemeContractOut(SchemaBase):
    """主题契约（供前端做主题适配）"""

    contract: dict[str, Any] = Field(default_factory=dict)


class ThemeSchemaOut(SchemaBase):
    slug: str | None = None
    settings_schema: dict[str, Any] = Field(default_factory=dict)
    slots: list[str] = Field(default_factory=list)
