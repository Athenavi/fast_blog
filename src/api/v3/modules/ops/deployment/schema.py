"""deployment 模块的请求 / 响应模型

``parameters`` 在模型层是 Text（JSON 字符串列），本模块约定：

  - 入参为 ``dict | list | null``（对象 / 数组 / 不传）
  - 落库前由 service 层 ``json.dumps(..., ensure_ascii=False)`` 序列化
  - 出参通过 ``field_validator(mode="before")`` 把 JSON 字符串解析回对象
"""

import json
from datetime import datetime
from typing import Optional, Union

from pydantic import Field, field_validator

from src.api.v3.core.base_schema import SchemaBase


class DeploymentScriptCreate(SchemaBase):
    content: str = Field(min_length=1, description="脚本内容")
    name: str | None = Field(default=None, max_length=255)
    script_type: str | None = Field(default=None, max_length=50)
    version: str | None = Field(default=None, max_length=20)
    description: str | None = Field(default=None)
    parameters: Union[dict, list] | None = Field(default=None, description="参数定义（对象/数组）")
    is_active: bool = True


class DeploymentScriptUpdate(SchemaBase):
    name: str | None = Field(default=None, max_length=255)
    script_type: str | None = Field(default=None, max_length=50)
    content: str | None = Field(default=None, min_length=1)
    version: str | None = Field(default=None, max_length=20)
    description: str | None = Field(default=None)
    parameters: Union[dict, list] | None = None
    is_active: bool | None = None


class DeploymentScriptOut(SchemaBase):
    id: int
    name: str | None = None
    script_type: str | None = None
    content: str
    version: str | None = None
    description: str | None = None
    parameters: Union[dict, list] | None = None
    is_active: bool = True
    created_by: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @field_validator("parameters", mode="before")
    @classmethod
    def _parse_parameters(cls, value):
        """落库的 JSON 字符串 → dict/list；无法解析的脏数据回退 None，避免列表接口 500"""
        if value is None or isinstance(value, (dict, list)):
            return value
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
            except ValueError:
                return None
            return parsed if isinstance(parsed, (dict, list)) else None
        return None


class DeploymentLogOut(SchemaBase):
    id: int
    script_id: int | None = None
    user_id: int | None = None
    status: str | None = None
    output: str | None = None
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime | None = None
