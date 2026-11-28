# -*- coding: utf-8 -*-
"""缺 `xmlsec` 时 SAML 的降级行为。

背景（线上踩到）：`integration` 是 `DOMAIN_MODULES` 里登记的正规模块，`saml.py` 原先在
**模块顶层** `import xmlsec`。于是任何一个没装 xmlsec 的部署，启动时都会：

    RouteRegistrationError: ...system.integration.controller 导入失败（ModuleNotFoundError: xmlsec）
    → register_v3_routes(fail_fast=True) 中止整个应用 → 全站起不来

代价与收益完全不对等：SAML 只是登录方式之一。正确的降级是「应用照常启动，
SAML 能力不可用时明确拒绝」—— 而不是跳过签名校验（那等于把断言校验关掉）。

本文件不依赖真 xmlsec，用 monkeypatch 直接把开关打掉来验证这两条。
"""

from unittest.mock import MagicMock

import pytest

from src.api.v3.modules.system.integration import saml


def test_module_is_importable():
    """模块能导入，且暴露可用性开关（顶层 ImportError 是本次要防住的形态）。"""
    assert hasattr(saml, "XMLSEC_AVAILABLE")
    assert isinstance(saml.XMLSEC_AVAILABLE, bool)


def test_graceful_failure_without_xmlsec(monkeypatch):
    """缺库时验签必须**拒绝**，且给出可操作的提示，而不是静默放行。"""
    monkeypatch.setattr(saml, "XMLSEC_AVAILABLE", False)

    with pytest.raises(saml.SamlValidationError) as exc:
        saml.verify_assertion_signature(MagicMock(), "-----BEGIN CERTIFICATE-----")

    assert "xmlsec" in str(exc.value)


def test_check_happens_before_touching_the_assertion(monkeypatch):
    """降级判定要在解析断言之前 —— 否则传入畸形断言会先抛别的异常，掩盖真实原因。"""
    monkeypatch.setattr(saml, "XMLSEC_AVAILABLE", False)

    class Exploding:
        def __iter__(self):
            raise AssertionError("不应该迭代断言：缺库时应先拒绝")

    with pytest.raises(saml.SamlValidationError, match="未安装 xmlsec"):
        saml.verify_assertion_signature(Exploding(), "cert")


def test_integration_module_still_registers_without_xmlsec(monkeypatch):
    """缺 xmlsec 时 `integration` 仍要能正常注册 —— 否则又回到"全站起不来"。"""
    from fastapi import FastAPI

    from src.api.v3 import register_v3_routes

    monkeypatch.setattr(saml, "XMLSEC_AVAILABLE", False)

    app = FastAPI()
    summary = register_v3_routes(app)

    assert "integration" in summary["domains"]["/system"]
    assert any(
        getattr(route, "path", "").startswith("/api/v3/system/integration")
        for route in app.routes
    )


def test_other_functions_do_not_need_xmlsec(monkeypatch):
    """只有验签需要 xmlsec：SP 元数据生成与 Response 解码应照常可用。"""
    monkeypatch.setattr(saml, "XMLSEC_AVAILABLE", False)

    metadata = saml.build_sp_metadata(
        entity_id="https://sp.example.com/metadata", acs_url="https://sp.example.com/acs"
    )
    assert b"EntityDescriptor" in metadata
