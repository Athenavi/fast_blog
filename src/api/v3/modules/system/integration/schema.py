"""integration 模块的请求 / 响应模型（凭据脱敏）"""

from datetime import datetime
from typing import Optional

from pydantic import Field

from src.api.v3.core.base_schema import SchemaBase


class SSOProviderCreate(SchemaBase):
    provider_type: str = Field(
        max_length=50,
        description=(
            "oauth2/oidc/saml。**当前仅 oauth2/oidc 接入实际登录流程**；"
            "saml 只是登记配置项，断言（Assertion）校验与元数据端点均未实现，"
            "填 saml 不会产生可用的登录入口。"
        ),
    )
    name: str = Field(min_length=1, max_length=100)
    client_id: str = Field(max_length=200)
    client_secret: str = Field(max_length=255)
    authorization_url: str | None = Field(default=None, max_length=500)
    token_url: str | None = Field(default=None, max_length=500)
    userinfo_url: str | None = Field(default=None, max_length=500)
    scope: str | None = Field(default=None, max_length=200)
    redirect_uri: str | None = Field(default=None, max_length=500)
    attribute_mapping: str | None = Field(default=None, description="属性映射 JSON")
    auto_provision_users: bool = False
    default_role: str | None = Field(default=None, max_length=100)
    is_active: bool = True


class SSOProviderUpdate(SchemaBase):
    provider_type: str | None = Field(default=None, max_length=50)
    name: str | None = Field(default=None, min_length=1, max_length=100)
    client_id: str | None = Field(default=None, max_length=200)
    client_secret: str | None = Field(default=None, max_length=255, description="留空保持原值")
    authorization_url: str | None = Field(default=None, max_length=500)
    token_url: str | None = Field(default=None, max_length=500)
    userinfo_url: str | None = Field(default=None, max_length=500)
    scope: str | None = Field(default=None, max_length=200)
    redirect_uri: str | None = Field(default=None, max_length=500)
    attribute_mapping: str | None = None
    auto_provision_users: bool | None = None
    default_role: str | None = Field(default=None, max_length=100)
    is_active: bool | None = None


class SSOProviderOut(SchemaBase):
    id: int
    provider_type: str | None = None
    name: str | None = None
    client_id: str | None = None
    has_client_secret: bool = False
    authorization_url: str | None = None
    token_url: str | None = None
    userinfo_url: str | None = None
    scope: str | None = None
    redirect_uri: str | None = None
    attribute_mapping: str | None = None
    auto_provision_users: bool = False
    default_role: str | None = None
    is_active: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None


class LDAPConfigCreate(SchemaBase):
    server_url: str = Field(max_length=300)
    bind_dn: str | None = Field(default=None, max_length=300)
    bind_password: str | None = Field(default=None, max_length=300)
    base_dn: str | None = Field(default=None, max_length=300)
    user_filter: str | None = Field(default=None, max_length=300)
    username_attribute: str | None = Field(default=None, max_length=100)
    email_attribute: str | None = Field(default=None, max_length=100)
    first_name_attribute: str | None = Field(default=None, max_length=100)
    last_name_attribute: str | None = Field(default=None, max_length=100)
    use_ssl: bool = True
    verify_certificates: bool = True
    auto_sync_users: bool = False
    sync_interval: int = Field(default=3600, ge=60)
    default_role: str | None = Field(default=None, max_length=100)
    is_active: bool = True


class LDAPConfigUpdate(SchemaBase):
    server_url: str | None = Field(default=None, max_length=300)
    bind_dn: str | None = Field(default=None, max_length=300)
    bind_password: str | None = Field(default=None, max_length=300, description="留空保持原值")
    base_dn: str | None = Field(default=None, max_length=300)
    user_filter: str | None = Field(default=None, max_length=300)
    username_attribute: str | None = Field(default=None, max_length=100)
    email_attribute: str | None = Field(default=None, max_length=100)
    first_name_attribute: str | None = Field(default=None, max_length=100)
    last_name_attribute: str | None = Field(default=None, max_length=100)
    use_ssl: bool | None = None
    verify_certificates: bool | None = None
    auto_sync_users: bool | None = None
    sync_interval: int | None = Field(default=None, ge=60)
    default_role: str | None = Field(default=None, max_length=100)
    is_active: bool | None = None


class LDAPConfigOut(SchemaBase):
    id: int
    server_url: str | None = None
    bind_dn: str | None = None
    has_bind_password: bool = False
    base_dn: str | None = None
    user_filter: str | None = None
    username_attribute: str | None = None
    email_attribute: str | None = None
    use_ssl: bool = True
    verify_certificates: bool = True
    auto_sync_users: bool = False
    sync_interval: int = 3600
    default_role: str | None = None
    is_active: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None


# ---------------------------------------------------------------- SAML 2.0 (SP 侧)


class SAMLConfigCreate(SchemaBase):
    """SAML 2.0 的 SP 侧配置。

    `idp_certificate` 是**验签用的公钥证书**，按本模块惯例只写不读
    （响应里只给 `has_idp_certificate`）；`sp_private_key` 同理。
    """

    entity_id: str = Field(max_length=255, description="本 SP 的 Entity ID")
    acs_url: str = Field(
        max_length=500, description="Assertion Consumer Service URL（IdP 断言回跳到这里）"
    )
    slo_url: str | None = Field(default=None, max_length=500)
    idp_entity_id: str = Field(
        max_length=255, description="IdP 的 Entity ID，用于校验断言里的 Issuer"
    )
    idp_sso_url: str | None = Field(default=None, max_length=500)
    idp_slo_url: str | None = Field(default=None, max_length=500)
    idp_certificate: str = Field(description="IdP X.509 证书（PEM），断言签名用它验证")
    sp_private_key: str | None = Field(
        default=None, description="本 SP 私钥（PEM），仅当需要 SP 签名请求时使用"
    )
    sp_certificate: str | None = Field(default=None, description="本 SP 证书（PEM）")
    attribute_mapping: str | None = Field(
        default=None,
        description='属性映射 JSON，如 {"email": "mail", "username": "uid"}；不填则按常见属性名猜',
    )
    enable_slo: bool = False
    auto_provision_users: bool = Field(
        default=True, description="断言通过但本地无同名用户时，是否自动建号"
    )
    default_role: str | None = Field(default="subscriber", max_length=50)
    is_active: bool = False


class SAMLConfigUpdate(SchemaBase):
    entity_id: str | None = Field(default=None, max_length=255)
    acs_url: str | None = Field(default=None, max_length=500)
    slo_url: str | None = Field(default=None, max_length=500)
    idp_entity_id: str | None = Field(default=None, max_length=255)
    idp_sso_url: str | None = Field(default=None, max_length=500)
    idp_slo_url: str | None = Field(default=None, max_length=500)
    idp_certificate: str | None = Field(default=None, description="留空保持原值")
    sp_private_key: str | None = Field(default=None, description="留空保持原值")
    sp_certificate: str | None = Field(default=None, description="留空保持原值")
    attribute_mapping: str | None = None
    enable_slo: bool | None = None
    auto_provision_users: bool | None = None
    default_role: str | None = Field(default=None, max_length=50)
    is_active: bool | None = None


class SAMLConfigOut(SchemaBase):
    id: int
    entity_id: str | None = None
    acs_url: str | None = None
    slo_url: str | None = None
    idp_entity_id: str | None = None
    idp_sso_url: str | None = None
    idp_slo_url: str | None = None
    attribute_mapping: str | None = None
    enable_slo: bool = False
    auto_provision_users: bool = True
    default_role: str | None = None
    is_active: bool = False
    has_idp_certificate: bool = False
    has_sp_private_key: bool = False
    created_at: datetime | None = None
    updated_at: datetime | None = None
