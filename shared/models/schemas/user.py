"""User schemas for FastAPI-Users"""
from datetime import datetime
from typing import Optional

from fastapi_users import schemas


# FastAPI-Users 兼容的用户模型
class UserRead(schemas.BaseUser[int]):
    username: str
    created_at: datetime | None = None
    updated_at: datetime | None = None
    profile_picture: str | None = None
    bio: str | None = None
    register_ip: str | None = None
    is_2fa_enabled: bool | None = False
    profile_private: bool | None = False
    vip_level: int | None = 0
    locale: str | None = "zh_CN"


class UserCreate(schemas.BaseUserCreate):
    username: str
    bio: str | None = None
    profile_private: bool | None = False
    locale: str | None = "zh_CN"


class UserUpdate(schemas.BaseUserUpdate):
    username: str | None = None
    bio: str | None = None
    profile_private: bool | None = None
    locale: str | None = None
