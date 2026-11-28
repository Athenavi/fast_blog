# -*- coding: utf-8 -*-
"""Prometheus 指标：注册表语义、文本格式、路径标签基数控制、端点鉴权。

这套指标的价值全在「格式正确」和「基数可控」两点上 —— 格式错一个字符 Prometheus 就
抓不进来，标签用了实际路径则时间序列会随文章 ID 无限膨胀。所以两边都钉死。
"""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.utils.metrics import (
    UNMATCHED_PATH,
    MetricsRegistry,
    registry as global_registry,
    route_label,
)


@pytest.fixture
def reg():
    """独立注册表，避免测试之间互相污染。"""
    r = MetricsRegistry()
    r.declare_counter("t_total", "counter", ("a",))
    r.declare_gauge("t_gauge", "gauge", ("b",))
    r.declare_histogram("t_hist", "histogram", ("c",))
    return r


class TestRegistry:
    def test_counter_accumulates(self, reg):
        reg.inc("t_total", a="x")
        reg.inc("t_total", 2, a="x")
        assert "t_total{a=\"x\"} 3" in reg.render()

    def test_gauge_set_and_add(self, reg):
        reg.gauge_set("t_gauge", 5, b="y")
        reg.gauge_add("t_gauge", 3, b="y")
        assert 't_gauge{b="y"} 8' in reg.render()
        reg.gauge_add("t_gauge", -8, b="y")
        assert 't_gauge{b="y"} 0' in reg.render()

    def test_undeclared_metric_raises(self, reg):
        with pytest.raises(KeyError, match="未声明"):
            reg.inc("nope")

    def test_unknown_label_raises(self, reg):
        with pytest.raises(KeyError, match="没有标签"):
            reg.inc("t_total", a="x", bogus="1")

    def test_missing_label_renders_empty(self, reg):
        """没给标签值不该崩，渲染为空串（Prometheus 侧就是空标签）。"""
        reg.inc("t_total")
        assert 't_total{a=""} 1' in reg.render()

    def test_reset_clears_series_but_keeps_declarations(self, reg):
        reg.inc("t_total", a="x")
        reg.reset()
        assert "t_total" not in reg.render()  # 无序列 → 整块不输出
        reg.inc("t_total", a="x")  # 声明还在，仍可写
        assert "t_total" in reg.render()


class TestHistogram:
    def test_buckets_are_cumulative(self, reg):
        for v in (0.003, 0.03, 0.3, 30.0):
            reg.observe("t_hist", v, c="z")
        out = reg.render()
        # 0.005 只吃到 0.003；0.05 吃到 0.003+0.03；+Inf 吃全部
        assert 't_hist_bucket{c="z",le="0.005"} 1' in out
        assert 't_hist_bucket{c="z",le="0.05"} 2' in out
        assert 't_hist_bucket{c="z",le="0.5"} 3' in out
        assert 't_hist_bucket{c="z",le="+Inf"} 4' in out
        assert 't_hist_count{c="z"} 4' in out

    def test_sum_reflects_values(self, reg):
        reg.observe("t_hist", 0.5, c="z")
        reg.observe("t_hist", 2.0, c="z")
        assert 't_hist_sum{c="z"} 2.5' in reg.render()

    def test_has_help_and_type(self, reg):
        reg.inc("t_total", a="x")
        out = reg.render()
        assert "# HELP t_total counter" in out
        assert "# TYPE t_total counter" in out


class TestLabelEscaping:
    def test_quotes_and_backslashes_escaped(self, reg):
        """标签值里的引号/反斜杠必须转义，否则整行被 Prometheus 判为畸形。"""
        reg.inc("t_total", a='say "hi"\\path')
        out = reg.render()
        assert '\\"hi\\"' in out
        assert "\\\\path" in out

    def test_newline_escaped(self, reg):
        reg.inc("t_total", a="line1\nline2")
        assert "line1\\nline2" in reg.render()


class TestRouteLabel:
    def test_uses_route_template_not_real_path(self):
        """核心：标签必须是模板，否则每个文章 ID 都是一条新时间序列。"""

        class Route:
            path_format = "/api/v3/content/article/{article_id}"

        class Req:
            scope = {"route": Route()}

        assert route_label(Req()) == "/api/v3/content/article/{article_id}"

    def test_falls_back_to_unmatched(self):
        class Req:
            scope = {}

        assert route_label(Req()) == UNMATCHED_PATH

    def test_object_without_scope(self):
        assert route_label(object()) == UNMATCHED_PATH


class TestEndpoint:
    @pytest.fixture
    def client(self, monkeypatch):
        from src.api.v3 import register_v3_routes

        app = FastAPI()
        register_v3_routes(app)
        return TestClient(app)

    def test_returns_exposition_text(self, client):
        r = client.get("/api/v3/system/monitor/metrics")
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/plain; version=0.0.4")
        assert "# TYPE" in r.text
        # 不能是 v3 的统一 JSON 包装
        assert not r.text.lstrip().startswith("{")

    def test_open_by_default(self, client, monkeypatch):
        monkeypatch.delenv("METRICS_TOKEN", raising=False)
        assert client.get("/api/v3/system/monitor/metrics").status_code == 200

    def test_token_required_when_configured(self, client, monkeypatch):
        monkeypatch.setenv("METRICS_TOKEN", "s3cret")
        assert client.get("/api/v3/system/monitor/metrics").status_code == 401
        ok = client.get(
            "/api/v3/system/monitor/metrics",
            headers={"Authorization": "Bearer s3cret"},
        )
        assert ok.status_code == 200

    def test_wrong_token_rejected(self, client, monkeypatch):
        monkeypatch.setenv("METRICS_TOKEN", "s3cret")
        r = client.get(
            "/api/v3/system/monitor/metrics",
            headers={"Authorization": "Bearer nope"},
        )
        assert r.status_code == 401


class TestMiddlewareInstrumentation:
    """中间件埋点：计数、延迟、in-flight 配对、异常路径不漏计数。"""

    @pytest.fixture
    def app_client(self):
        from src.middleware.performance_monitor import RequestPerformanceMiddleware

        app = FastAPI()

        @app.get("/ping/{item_id}")
        async def ping(item_id: int):
            return {"id": item_id}

        @app.get("/boom")
        async def boom():
            raise RuntimeError("boom")

        app.add_middleware(RequestPerformanceMiddleware)
        return TestClient(app, raise_server_exceptions=False)

    def test_counts_by_route_template(self, app_client):
        global_registry.reset()
        app_client.get("/ping/1")
        app_client.get("/ping/2")
        body = global_registry.render()
        # 两个不同 ID 应聚合成同一条序列
        assert 'path="/ping/{item_id}"' in body
        assert "fastblog_http_requests_total{" in body

    def test_duration_recorded(self, app_client):
        global_registry.reset()
        app_client.get("/ping/9")
        assert "fastblog_http_request_duration_seconds_count" in global_registry.render()

    def test_in_flight_returns_to_zero(self, app_client):
        global_registry.reset()
        app_client.get("/ping/1")
        assert "fastblog_http_in_flight_requests 0" in global_registry.render()

    def test_exception_path_still_counted_and_in_flight_zeroed(self, app_client):
        """处理器抛异常时也必须落一条 500 计数，且 in-flight 归零（否则永远是正数）。"""
        global_registry.reset()
        app_client.get("/boom")
        body = global_registry.render()
        assert "fastblog_http_in_flight_requests 0" in body
        assert 'status="500"' in body
