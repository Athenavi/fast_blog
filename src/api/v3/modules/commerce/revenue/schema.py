"""revenue 模块的请求 / 响应模型

金额列均为 ``Numeric(10, 2)``，出参统一按 ``float`` 暴露。

``revenue_type`` 在库中是 ``String(50)``（不是数据库枚举），合法值由
``service.REVENUE_TYPES`` 做白名单校验 —— 校验放在服务层是为了让
「分成配置」和「收益记录」共用同一份取值定义。
"""

from datetime import datetime
from typing import Optional

from pydantic import Field

from src.api.v3.core.base_schema import SchemaBase


# ---------------------------------------------------------------- 收益记录
class RevenueRecordCreate(SchemaBase):
    user_id: int = Field(description="创作者用户 ID")
    revenue_type: str = Field(min_length=1, max_length=50)
    amount: float = Field(gt=0, description="收益金额")
    description: str | None = None
    reference_id: int | None = Field(default=None, description="关联记录 ID（广告 / 订单等）")
    reference_type: str | None = Field(default=None, max_length=50)


class RevenueRecordOut(SchemaBase):
    id: int
    user_id: int | None = None
    revenue_type: str | None = None
    amount: float | None = None
    platform_fee: float | None = None
    creator_earnings: float | None = None
    description: str | None = None
    reference_id: int | None = None
    reference_type: str | None = None
    status: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


# ---------------------------------------------------------------- 提现申请
class PayoutRequestCreate(SchemaBase):
    user_id: int = Field(description="提现用户 ID（用户端接口固定为登录用户）")
    amount: float = Field(gt=0, description="提现金额")
    payment_method: str = Field(min_length=1, max_length=50, description="alipay / wechat / bank_transfer")
    payment_account: str = Field(min_length=1, max_length=200)
    account_name: str | None = Field(default=None, max_length=100)


class PayoutDecision(SchemaBase):
    """通过 / 完成 / 驳回的统一入参"""

    notes: str | None = Field(default=None, description="管理员备注")


class PayoutRequestOut(SchemaBase):
    id: int
    user_id: int | None = None
    amount: float | None = None
    payment_method: str | None = None
    payment_account: str | None = None
    account_name: str | None = None
    status: str | None = None
    admin_notes: str | None = None
    processed_by: int | None = None
    processed_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


# ---------------------------------------------------------------- 分成配置
class SharingConfigUpdate(SchemaBase):
    platform_percentage: float | None = Field(default=None, ge=0, le=100)
    creator_percentage: float | None = Field(default=None, ge=0, le=100)
    min_payout_amount: float | None = Field(default=None, ge=0)
    description: str | None = None
    is_active: bool | None = None


class SharingConfigOut(SchemaBase):
    id: int
    revenue_type: str | None = None
    platform_percentage: float | None = None
    creator_percentage: float | None = None
    min_payout_amount: float | None = None
    is_active: bool = True
    description: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


# ---------------------------------------------------------------- 用户收益统计
class UserRevenueStatsOut(SchemaBase):
    id: int
    user_id: int | None = None
    total_earnings: float | None = None
    total_paid: float | None = None
    pending_earnings: float | None = None
    available_balance: float | None = None
    last_payout_at: datetime | None = None
    updated_at: datetime | None = None
