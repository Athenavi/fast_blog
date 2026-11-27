"""payment 模块的请求 / 响应模型

四类资源：支付网关（gateway）、支付交易（transaction）、加密货币支付（crypto）、税务配置（tax）。

约定：
  - ``PaymentGateway.config_data`` 是库里的 JSON 字符串列，**只入不出** —— 出参只给
    ``has_config_data`` 布尔位（与 ``ops/email``、``ai/config`` 的凭据约定一致），
    更新时不传该字段即保持原值；
  - ``PaymentTransaction.extra_metadata`` 同样是 JSON 字符串列（ORM 属性 ``extra_metadata``，
    库列名 ``metadata``）：入参 ``dict``、落库 ``json.dumps``、出参用
    ``field_validator(mode="before")`` 解析回对象（同模式见 ``marketing/vip`` 的 ``features``）；
  - 金额列是 ``Numeric(10, 2)``，出参统一按 ``float`` 暴露。
"""

import json
from datetime import datetime
from typing import Optional

from pydantic import Field, field_validator

from src.api.v3.core.base_schema import SchemaBase


def _loads_or_none(value: object) -> object:
    """JSON 字符串 → 对象；脏数据回退 None，避免列表接口 500"""
    if value is None or isinstance(value, (dict, list)):
        return value
    if isinstance(value, str) and value:
        try:
            parsed = json.loads(value)
        except ValueError:
            return None
        return parsed if isinstance(parsed, (dict, list)) else None
    return None


# ---------------------------------------------------------------- 支付网关
class PaymentGatewayCreate(SchemaBase):
    name: str = Field(min_length=1, max_length=100)
    provider: str = Field(min_length=1, max_length=50, description="stripe / paypal / alipay / wechat / crypto")
    config_data: dict | None = Field(default=None, description="网关配置（只入不出）")
    is_active: bool = False
    supported_currencies: str = Field(default="USD,CNY", max_length=255)


class PaymentGatewayUpdate(SchemaBase):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    provider: str | None = Field(default=None, min_length=1, max_length=50)
    config_data: dict | None = None
    is_active: bool | None = None
    supported_currencies: str | None = Field(default=None, max_length=255)


class PaymentGatewayOut(SchemaBase):
    id: int
    name: str | None = None
    provider: str | None = None
    is_active: bool = False
    supported_currencies: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


# ---------------------------------------------------------------- 支付交易
class PaymentTransactionCreate(SchemaBase):
    user: int = Field(description="用户 ID")
    amount: float = Field(gt=0, description="金额")
    gateway: int | None = Field(default=None, description="支付网关 ID")
    order_id: str | None = Field(default=None, max_length=100)
    currency: str = Field(default="USD", max_length=3)
    status: str = Field(default="pending", max_length=20)
    transaction_id: str | None = Field(default=None, max_length=100)
    payment_method: str | None = Field(default=None, max_length=50)
    extra_metadata: dict | None = Field(default=None, description="附加元数据（JSON 对象）")


class PaymentTransactionUpdate(SchemaBase):
    amount: float | None = Field(default=None, gt=0)
    gateway: int | None = None
    order_id: str | None = Field(default=None, max_length=100)
    currency: str | None = Field(default=None, max_length=3)
    status: str | None = Field(default=None, max_length=20)
    transaction_id: str | None = Field(default=None, max_length=100)
    payment_method: str | None = Field(default=None, max_length=50)
    extra_metadata: dict | None = None


class PaymentTransactionOut(SchemaBase):
    id: int
    user: int | None = None
    order_id: str | None = None
    gateway: int | None = None
    amount: float | None = None
    currency: str | None = None
    status: str | None = None
    transaction_id: str | None = None
    payment_method: str | None = None
    extra_metadata: dict | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @field_validator("extra_metadata", mode="before")
    @classmethod
    def _parse_extra_metadata(cls, value: object) -> object:
        return _loads_or_none(value)


# ---------------------------------------------------------------- 加密货币支付
class CryptoPaymentCreate(SchemaBase):
    transaction: int = Field(description="关联的支付交易 ID")
    wallet_address: str = Field(min_length=1, max_length=255)
    blockchain: str = Field(min_length=1, max_length=50, description="ethereum / bitcoin ...")
    token_symbol: str = Field(min_length=1, max_length=10, description="ETH / BTC / USDT ...")
    tx_hash: str | None = Field(default=None, max_length=255)
    confirmations: int = Field(default=0, ge=0)
    required_confirmations: int = Field(default=6, ge=0)
    exchange_rate: float | None = None
    crypto_amount: float | None = None
    status: str = Field(default="waiting_payment", max_length=20)
    expires_at: datetime | None = None


class CryptoPaymentUpdate(SchemaBase):
    wallet_address: str | None = Field(default=None, min_length=1, max_length=255)
    blockchain: str | None = Field(default=None, min_length=1, max_length=50)
    token_symbol: str | None = Field(default=None, min_length=1, max_length=10)
    tx_hash: str | None = Field(default=None, max_length=255)
    confirmations: int | None = Field(default=None, ge=0)
    required_confirmations: int | None = Field(default=None, ge=0)
    exchange_rate: float | None = None
    crypto_amount: float | None = None
    status: str | None = Field(default=None, max_length=20)
    expires_at: datetime | None = None


class CryptoPaymentOut(SchemaBase):
    id: int
    transaction: int | None = None
    wallet_address: str | None = None
    blockchain: str | None = None
    token_symbol: str | None = None
    tx_hash: str | None = None
    confirmations: int = 0
    required_confirmations: int = 6
    exchange_rate: float | None = None
    crypto_amount: float | None = None
    status: str | None = None
    expires_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


# ---------------------------------------------------------------- 税务配置
class TaxConfigCreate(SchemaBase):
    country: str = Field(min_length=2, max_length=2, description="ISO 3166-1 alpha-2 国家代码")
    tax_type: str = Field(min_length=1, max_length=50, description="VAT / GST / Sales Tax ...")
    rate: float = Field(ge=0, description="税率（百分比）")
    region: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None, max_length=255)
    is_active: bool = True
    effective_from: datetime | None = None
    effective_to: datetime | None = None


class TaxConfigUpdate(SchemaBase):
    country: str | None = Field(default=None, min_length=2, max_length=2)
    tax_type: str | None = Field(default=None, min_length=1, max_length=50)
    rate: float | None = Field(default=None, ge=0)
    region: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None, max_length=255)
    is_active: bool | None = None
    effective_from: datetime | None = None
    effective_to: datetime | None = None


class TaxConfigOut(SchemaBase):
    id: int
    country: str | None = None
    region: str | None = None
    tax_type: str | None = None
    rate: float | None = None
    description: str | None = None
    is_active: bool = True
    effective_from: datetime | None = None
    effective_to: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


# ---------------------------------------------------------------- 发起支付 / 回调
class PaymentInitiateRequest(SchemaBase):
    """发起支付（委托给具支付能力的插件，与 v2 ``POST /shop/admin/create`` 同语义）"""

    order_id: str = Field(min_length=1, max_length=100)
    amount: float = Field(gt=0)
    subject: str = Field(default="", max_length=255)
    gateway: int | None = Field(default=None, description="指定支付网关，缺省用当前激活网关")
    return_url: str | None = Field(default=None, max_length=500)
    cancel_url: str | None = Field(default=None, max_length=500)
    notify_url: str | None = Field(default=None, max_length=500)


# ---------------------------------------------------------------- 税务试算
class TaxCalculateRequest(SchemaBase):
    """税务试算（税率来自 ``tax_configs`` 真表）"""

    amount: float = Field(gt=0, le=1_000_000_000, description="金额；inclusive=False 时为净额")
    country: str = Field(min_length=2, max_length=2, description="ISO 3166-1 alpha-2 国家码")
    region: str | None = Field(default=None, max_length=100, description="地区/州/省")
    tax_type: str | None = Field(default=None, max_length=50, description="税种，如 VAT / GST")
    inclusive: bool = Field(default=False, description="amount 是否已含税")
    vat_number: str | None = Field(
        default=None, max_length=32, description="EU VAT 号；合法则按免税处理"
    )
