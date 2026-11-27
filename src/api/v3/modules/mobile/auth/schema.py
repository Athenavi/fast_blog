"""mobile/auth 的请求 / 响应模型"""

from typing import Optional

from pydantic import EmailStr, Field

from src.api.v3.core.base_schema import SchemaBase


class MobileLoginRequest(SchemaBase):
    username: str | None = Field(default=None, description="用户名")
    email: str | None = Field(default=None, description="邮箱")
    password: str = Field(min_length=1)
    remember_me: bool = Field(default=True, description="移动端默认签发 refresh token")


class MobileRegisterRequest(SchemaBase):
    username: str = Field(min_length=3, max_length=30, pattern=r"^[a-zA-Z0-9_]+$")
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class MobileTokenOut(SchemaBase):
    access_token: str | None = None
    refresh_token: str | None = None
    token_type: str = "bearer"
    expires_in: int | None = None
    user_id: int | None = None
    username: str | None = None
    requires_2fa: bool = False
    temp_token: str | None = None
    message: str | None = None
