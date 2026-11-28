# -*- coding: utf-8 -*-
"""Prometheus 指标：进程内注册表 + 文本格式导出。

**为什么不用 `prometheus_client`**：那套的设计前提是「一个进程、一个 exporter」，而本项目的
部署形态是 `uvicorn --workers N`。用官方库要额外引入 `PROMETHEUS_MULTIPROC_DIR`、共享目录、
`MultiProcessCollector` 一整套（还得保证 workers 退出时清理 `.db` 文件），对一个只暴露十来个
指标的端点来说不划算。这里实现最小可用的 counter / gauge / histogram，行为与文本格式严格对齐。

**多 worker 的已知限制**（必须知道，否则会误读数据）：每个 worker 有独立的计数器，
Prometheus 抓到的是**当前处理该请求的那个 worker** 的视角。两种正确用法：

1. `--workers 1`（推荐给指标场景）：数字完整；
2. 多 worker 时在 Prometheus 侧配 `multiprocess` 抓取或改为从 Redis 聚合 —— 尚未实现。

为了不让人误判，导出时会带上 `fastblog_worker_info{pid=...}`，一眼能看出这是哪个进程的数。

HTTP 维度用**路由模板**（`/api/v3/content/article/{article_id}`）而不是实际路径：
实际路径会把每个文章 ID 变成独立时间序列（基数爆炸 + 泄露 ID）。
"""

from __future__ import annotations

import os
import threading
import time
from collections import defaultdict
from typing import Any

#: 默认延迟分桶（秒）。覆盖「正常 <100ms」到「明显异常 >10s」。
DEFAULT_BUCKETS: tuple[float, ...] = (
    0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0,
)


def _escape(value: Any) -> str:
    text = str(value)
    return text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def _fmt(value: float) -> str:
    """浮点输出：整数不带小数点，其余保 6 位有效。"""
    if value == int(value) and abs(value) < 1e15:
        return str(int(value))
    return f"{value:.6g}"


class MetricsRegistry:
    """最小可用的指标注册表（线程安全）。

    指标必须先 `declare_*` 再写入 —— 这样导出的 `# HELP` / `# TYPE` 与实际序列一致，
    也避免拼错名字悄悄产生新指标。
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._meta: dict[str, tuple[str, str, tuple[str, ...]]] = {}  # name -> (type, help, labels)
        self._counters: dict[str, dict[tuple, float]] = defaultdict(dict)
        self._gauges: dict[str, dict[tuple, float]] = defaultdict(dict)
        self._hist: dict[str, dict[tuple, dict[str, Any]]] = defaultdict(dict)
        self._start = time.time()

    # ---------------------------------------------------------------- 声明
    def declare_counter(self, name: str, help_text: str, labels: tuple[str, ...] = ()) -> None:
        self._meta[name] = ("counter", help_text, labels)

    def declare_gauge(self, name: str, help_text: str, labels: tuple[str, ...] = ()) -> None:
        self._meta[name] = ("gauge", help_text, labels)

    def declare_histogram(self, name: str, help_text: str, labels: tuple[str, ...] = ()) -> None:
        self._meta[name] = ("histogram", help_text, labels)

    # ---------------------------------------------------------------- 写入
    def inc(self, name: str, amount: float = 1.0, **labels: Any) -> None:
        key = self._key(name, labels)
        with self._lock:
            self._counters[name][key] = self._counters[name].get(key, 0.0) + amount

    def gauge_set(self, name: str, value: float, **labels: Any) -> None:
        key = self._key(name, labels)
        with self._lock:
            self._gauges[name][key] = float(value)

    def gauge_add(self, name: str, delta: float, **labels: Any) -> None:
        """把 gauge 当"当前值"增减（如 in-flight 请求数）。"""
        key = self._key(name, labels)
        with self._lock:
            current = self._gauges[name].get(key, 0.0)
            self._gauges[name][key] = current + float(delta)

    def observe(self, name: str, value: float, **labels: Any) -> None:
        key = self._key(name, labels)
        with self._lock:
            slot = self._hist[name].setdefault(
                key, {"buckets": [0] * len(DEFAULT_BUCKETS), "sum": 0.0, "count": 0}
            )
            for i, bound in enumerate(DEFAULT_BUCKETS):
                if value <= bound:
                    slot["buckets"][i] += 1
            slot["sum"] += value
            slot["count"] += 1

    def _key(self, name: str, labels: dict[str, Any]) -> tuple:
        meta = self._meta.get(name)
        if meta is None:
            raise KeyError(f"指标 {name} 未声明，请先 declare_*")
        declared = meta[2]
        if set(labels) - set(declared):
            raise KeyError(f"指标 {name} 没有标签 {sorted(set(labels) - set(declared))}")
        return tuple(str(labels.get(k, "")) for k in declared)

    # ---------------------------------------------------------------- 导出
    def render(self) -> str:
        """按 Prometheus 文本格式导出（`# HELP` / `# TYPE` / 序列）。"""
        with self._lock:
            counters = {k: dict(v) for k, v in self._counters.items()}
            gauges = {k: dict(v) for k, v in self._gauges.items()}
            hist = {
                name: {k: {"buckets": list(s["buckets"]), "sum": s["sum"], "count": s["count"]}
                       for k, s in series.items()}
                for name, series in self._hist.items()
            }

        out: list[str] = []
        for name in sorted(self._meta):
            mtype, help_text, labels = self._meta[name]
            series = counters.get(name) if mtype == "counter" else (
                gauges.get(name) if mtype == "gauge" else hist.get(name)
            )
            if not series:
                continue
            out.append(f"# HELP {name} {help_text}")
            out.append(f"# TYPE {name} {mtype}")
            for key, value in sorted(series.items()):
                label_str = self._labels(labels, key)
                if mtype == "histogram":
                    cumulative = 0
                    for i, bound in enumerate(DEFAULT_BUCKETS):
                        cumulative = value["buckets"][i]
                        le = _fmt(bound)
                        bucket_labels = (label_str[:-1] + f',le="{le}"}}') if label_str else f'{{le="{le}"}}'
                        out.append(f"{name}_bucket{bucket_labels} {cumulative}")
                    inf_labels = (label_str[:-1] + ',le="+Inf"}') if label_str else '{le="+Inf"}'
                    out.append(f"{name}_bucket{inf_labels} {value['count']}")
                    out.append(f"{name}_sum{label_str} {_fmt(value['sum'])}")
                    out.append(f"{name}_count{label_str} {value['count']}")
                else:
                    out.append(f"{name}{label_str} {_fmt(value)}")
        return "\n".join(out) + "\n"

    @staticmethod
    def _labels(labels: tuple[str, ...], key: tuple) -> str:
        if not labels:
            return ""
        inner = ",".join(f'{name}="{_escape(val)}"' for name, val in zip(labels, key))
        return "{" + inner + "}"

    def reset(self) -> None:
        """清空序列（测试用；生产不会调用）。"""
        with self._lock:
            self._counters.clear()
            self._gauges.clear()
            self._hist.clear()
            self._start = time.time()


# ---------------------------------------------------------------- 全局单例
registry = MetricsRegistry()

# HTTP 维度
registry.declare_counter(
    "fastblog_http_requests_total", "HTTP 请求总数（按路由模板聚合）",
    ("method", "path", "status"),
)
registry.declare_histogram(
    "fastblog_http_request_duration_seconds", "HTTP 请求耗时（秒）",
    ("method", "path"),
)
registry.declare_gauge("fastblog_http_in_flight_requests", "正在处理的请求数")

# 进程维度
registry.declare_gauge("fastblog_process_uptime_seconds", "进程运行时长（秒）")
registry.declare_gauge("fastblog_process_resident_memory_bytes", "进程常驻内存（字节）")
registry.declare_gauge("fastblog_worker_info", "当前导出指标的进程标识", ("pid", "ppid"))
registry.declare_gauge(
    "fastblog_info", "应用版本与运行模式", ("version", "environment")
)

# 依赖维度（由采集函数按需刷新）
registry.declare_gauge("fastblog_db_pool_checked_out", "数据库连接池已借出连接数", ("pool",))
registry.declare_gauge("fastblog_db_pool_size", "数据库连接池配置的连接数", ("pool",))
registry.declare_gauge(
    "fastblog_db_pool_overflow", "连接池溢出情况（负数表示尚有余量，正数表示已超出 pool_size）", ("pool",)
)
registry.declare_gauge("fastblog_cache_hit_ratio", "多级缓存命中率（0-1）", ("layer",))

#: 路径标签兜底值：匹配不到路由模板时用它（404 等），避免把原始路径灌进标签
UNMATCHED_PATH = "__unmatched__"


def route_label(request: Any) -> str:
    """取路由**模板**作为 path 标签（而不是实际路径）。

    `request.scope["route"]` 在 `call_next` 之后可用。拿不到时（404 预检、中间件短路）
    统一归到 `UNMATCHED_PATH`，否则 `/api/v3/content/article/12345` 这种会把基数打爆。
    """
    route = request.scope.get("route") if hasattr(request, "scope") else None
    path = getattr(route, "path_format", None) or getattr(route, "path", None)
    return path or UNMATCHED_PATH


def render_metrics() -> str:
    """刷新瞬时指标后导出全文（端点调用它）。"""
    refresh_process_metrics()
    refresh_dependency_metrics()
    return registry.render()


def refresh_process_metrics() -> None:
    """进程级瞬时值：uptime / RSS / worker 标识。"""
    try:
        import psutil

        proc = psutil.Process(os.getpid())
        registry.gauge_set("fastblog_process_resident_memory_bytes", float(proc.memory_info().rss))
    except Exception:  # pragma: no cover - psutil 不可用或权限受限
        pass

    registry.gauge_set("fastblog_process_uptime_seconds", time.time() - registry._start)
    registry.gauge_set(
        "fastblog_worker_info", 1.0, pid=os.getpid(), ppid=os.getppid()
    )
    try:
        from shared.utils.version_manager import version_manager

        version = str(version_manager.get_version() or "")
    except Exception:  # pragma: no cover - 读不到版本不影响指标可用
        version = ""
    environment = str(os.getenv("ENV", "") or os.getenv("ENVIRONMENT", ""))
    registry.gauge_set("fastblog_info", 1.0, version=version or "unknown", environment=environment or "unknown")


def refresh_dependency_metrics() -> None:
    """依赖健康：DB 连接池与缓存命中率。取不到就跳过（不能让 /metrics 自己 500）。"""
    try:
        from src.utils.database.unified_manager import db_manager

        engine = db_manager.async_engine
        pool = engine.pool
        if hasattr(pool, "checkedout"):
            registry.gauge_set("fastblog_db_pool_checked_out", float(pool.checkedout()), pool="default")
        if hasattr(pool, "size"):
            registry.gauge_set("fastblog_db_pool_size", float(pool.size()), pool="default")
        if hasattr(pool, "overflow"):
            registry.gauge_set("fastblog_db_pool_overflow", float(pool.overflow()), pool="default")
    except Exception:  # pragma: no cover - 未初始化连接池时正常跳过
        pass

    try:
        from shared.services.core.multi_level_cache import multi_level_cache

        stats = multi_level_cache.get_stats()
        total = stats.get("total_requests") or 0
        hits = stats.get("total_hits") or 0
        if total:
            registry.gauge_set("fastblog_cache_hit_ratio", hits / total, layer="all")
    except Exception:  # pragma: no cover
        pass
