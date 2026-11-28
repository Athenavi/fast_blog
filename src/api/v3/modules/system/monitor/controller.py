"""monitor 模块路由（系统监控）

    GET    /api/v3/system/monitor/overview             总览聚合（服务器 + 在线）
    GET    /api/v3/system/monitor/server               服务器信息
    GET    /api/v3/system/monitor/online/stats         在线统计
    GET    /api/v3/system/monitor/online               在线会话列表（分页）
    DELETE /api/v3/system/monitor/online/{session_id}  强制下线
    # ── 批次 10：告警 / 指标 / SLA（数据由外部探针 / 脚本写入，v3 只负责管理与查询）──
    GET    /api/v3/system/monitor/alert                       告警列表
    POST   /api/v3/system/monitor/alert                       新建告警
    GET    /api/v3/system/monitor/alert/stats                 告警统计
    GET    /api/v3/system/monitor/alert/{alert_id}            告警详情
    PUT    /api/v3/system/monitor/alert/{alert_id}            更新告警
    POST   /api/v3/system/monitor/alert/{alert_id}/resolve    标记解决
    DELETE /api/v3/system/monitor/alert/{alert_id}            删除告警
    GET    /api/v3/system/monitor/metric                      指标列表
    POST   /api/v3/system/monitor/metric                      写入指标
    GET    /api/v3/system/monitor/metric/series               指标时间桶聚合
    DELETE /api/v3/system/monitor/metric/prune                按保留期清理
    DELETE /api/v3/system/monitor/metric/{metric_id}          删除指标
    GET    /api/v3/system/monitor/sla                         SLA 报表列表
    POST   /api/v3/system/monitor/sla                         登记 SLA 报表
    POST   /api/v3/system/monitor/sla/compute                 按真实告警计算并写入
    GET    /api/v3/system/monitor/sla/stats                   SLA 达标聚合
    GET    /api/v3/system/monitor/sla/{report_id}             SLA 详情
    PUT    /api/v3/system/monitor/sla/{report_id}             更新 SLA
    DELETE /api/v3/system/monitor/sla/{report_id}             删除 SLA

⚠️ 静态路径（``/online/stats``、``/alert/stats``、``/metric/series``、``/metric/prune``、
``/sla/compute``、``/sla/stats``）必须注册在各自的 ``/{id}`` 之前
（由 ``assert_no_shadowed_routes`` 在启动期强制）。

权限码：``module_system:monitor:view``（读）/ ``:kick`` / ``:manage``（告警 / 指标 / SLA 写操作）；
写操作经 ``OperationLogRoute`` 落审计日志。
"""

from datetime import datetime
import os

from fastapi import APIRouter, Query, Request
from fastapi.responses import PlainTextResponse

from src.api.v3.common import response as resp
from src.api.v3.common.response import ResponseModel
from src.api.v3.core.deps import AuthControl, CurrentUser, DBSession
from src.api.v3.core.permission import codes
from src.api.v3.core.router_class import OperationLogRoute
from src.utils.metrics import render_metrics
from src.api.v3.modules.system.monitor.alert_channel_service import alert_channel_service
from src.api.v3.modules.system.monitor.monitoring_service import (
    monitoring_alert_service,
    monitoring_metric_service,
    sla_service,
)
from src.api.v3.modules.system.monitor.performance_report import performance_report_service
from src.api.v3.modules.system.monitor.query_optimizer import query_optimizer_service
from src.api.v3.modules.system.monitor.schema import (
    AlertChannelCreate,
    AlertChannelUpdate,
    AlertCreate,
    AlertDispatchRequest,
    AlertUpdate,
    MetricCreate,
    QueryExplainRequest,
    SLAComputeRequest,
    SLACreate,
    SLAUpdate,
)
from src.api.v3.modules.system.monitor.service import monitor_service

router = APIRouter(prefix="/monitor", tags=["system-monitor"], route_class=OperationLogRoute)


# ─────────────────────────── Prometheus 指标导出 ───────────────────────────
@router.get(
    "/metrics",
    summary="Prometheus 指标（文本 exposition 格式）",
    include_in_schema=False,
    response_class=PlainTextResponse,
)
async def prometheus_metrics(request: Request) -> PlainTextResponse:
    """Prometheus 抓取端点。

    **不走 v3 统一响应包装** —— Prometheus 要求纯文本 exposition 格式，塞进
    `{code,msg,data}` 会让抓取器解析失败。所以 `include_in_schema=False`，
    并且返回 `PlainTextResponse`。

    鉴权：抓取器通常不带登录态，因此用共享密钥而不是 JWT。
    设置环境变量 ``METRICS_TOKEN`` 后必须带 ``Authorization: Bearer <token>``；
    未设置时放行（指标只含路由模板与计数，不含 ID / 用户 / 请求参数）——
    生产环境建议设置，公网暴露时尤其如此。
    """
    expected = os.getenv("METRICS_TOKEN", "").strip()
    if expected:
        provided = request.headers.get("authorization", "").strip()
        if provided != f"Bearer {expected}":
            return PlainTextResponse("invalid metrics token\n", status_code=401)

    return PlainTextResponse(
        render_metrics(),
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )


@router.get("/overview", response_model=ResponseModel, summary="系统总览聚合")
async def monitor_overview(
    db: DBSession,
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_VIEW),
) -> dict:
    """服务器信息 + 在线统计一次返回，供总览页首屏使用"""
    return resp.success(
        data={
            "server": await monitor_service.server_info(),
            "online": await monitor_service.online_stats(db),
        }
    )


@router.get("/server", response_model=ResponseModel, summary="服务器信息")
async def monitor_server(
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_VIEW),
) -> dict:
    """CPU / 内存 / 磁盘 / 进程与运行时信息（psutil 采集）"""
    return resp.success(data=await monitor_service.server_info())


@router.get("/online/stats", response_model=ResponseModel, summary="在线统计")
async def online_stats(
    db: DBSession,
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_VIEW),
) -> dict:
    """活跃会话数 / 窗口期内活跃数 / 去重用户数"""
    return resp.success(data=await monitor_service.online_stats(db))


@router.get("/online", response_model=ResponseModel, summary="在线会话列表")
async def online_list(
    db: DBSession,
    _current: CurrentUser,
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(20, ge=1, le=100, description="每页条数"),
    _perm=AuthControl(codes.MONITOR_VIEW),
) -> dict:
    """在线会话分页列表（**不返回 token**）"""
    items, total = await monitor_service.online_list(db, page=page, page_size=page_size)
    return resp.success_page(items, total, page, page_size)


@router.delete("/online/{session_id}", response_model=ResponseModel, summary="强制下线")
async def kick_online(
    session_id: int,
    db: DBSession,
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_KICK),
) -> dict:
    """把指定会话标记为下线（同时尽力清理 Redis 侧会话）"""
    if not await monitor_service.kick(db, session_id):
        return resp.fail("会话不存在", code=resp.CODE_NOT_FOUND)
    return resp.success(data={"session_id": session_id}, msg="已强制下线")


# ================================================================ 告警（批次 10）
@router.get("/alert", response_model=ResponseModel, summary="告警列表")
async def list_alerts(
    db: DBSession,
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_VIEW),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    keyword: str | None = Query(default=None),
    alert_type: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    is_resolved: bool | None = Query(default=None),
    source: str | None = Query(default=None),
) -> dict:
    items, total = await monitoring_alert_service.list_alerts(
        db,
        page=page,
        page_size=page_size,
        keyword=keyword,
        alert_type=alert_type,
        severity=severity,
        is_resolved=is_resolved,
        source=source,
    )
    return resp.success_page(items, total, page, page_size)


@router.post("/alert", response_model=ResponseModel, summary="新建告警")
async def create_alert(
    payload: AlertCreate,
    db: DBSession,
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_MANAGE),
) -> dict:
    return resp.success(await monitoring_alert_service.create_alert(db, payload), msg="已创建")


@router.get("/alert/stats", response_model=ResponseModel, summary="告警统计")
async def alert_stats(
    db: DBSession,
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_VIEW),
) -> dict:
    return resp.success(await monitoring_alert_service.stats(db))


@router.get("/alert/{alert_id}", response_model=ResponseModel, summary="告警详情")
async def get_alert(
    alert_id: int,
    db: DBSession,
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_VIEW),
) -> dict:
    return resp.success(await monitoring_alert_service.get_alert(db, alert_id))


@router.put("/alert/{alert_id}", response_model=ResponseModel, summary="更新告警")
async def update_alert(
    alert_id: int,
    payload: AlertUpdate,
    db: DBSession,
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_MANAGE),
) -> dict:
    return resp.success(
        await monitoring_alert_service.update_alert(db, alert_id, payload), msg="已保存"
    )


@router.post("/alert/{alert_id}/resolve", response_model=ResponseModel, summary="标记告警解决")
async def resolve_alert(
    alert_id: int,
    db: DBSession,
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_MANAGE),
) -> dict:
    return resp.success(await monitoring_alert_service.resolve_alert(db, alert_id), msg="已解决")


@router.delete("/alert/{alert_id}", response_model=ResponseModel, summary="删除告警")
async def delete_alert(
    alert_id: int,
    db: DBSession,
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_MANAGE),
) -> dict:
    await monitoring_alert_service.delete_alert(db, alert_id)
    return resp.success(None, msg="已删除")


# ================================================================ 指标（批次 10）
@router.get("/metric", response_model=ResponseModel, summary="指标列表")
async def list_metrics(
    db: DBSession,
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_VIEW),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    keyword: str | None = Query(default=None),
    metric_name: str | None = Query(default=None),
    metric_type: str | None = Query(default=None),
    site_id: int | None = Query(default=None),
    start: datetime | None = Query(default=None),
    end: datetime | None = Query(default=None),
) -> dict:
    items, total = await monitoring_metric_service.list_metrics(
        db,
        page=page,
        page_size=page_size,
        keyword=keyword,
        metric_name=metric_name,
        metric_type=metric_type,
        site_id=site_id,
        start=start,
        end=end,
    )
    return resp.success_page(items, total, page, page_size)


@router.post("/metric", response_model=ResponseModel, summary="写入指标")
async def create_metric(
    payload: MetricCreate,
    db: DBSession,
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_MANAGE),
) -> dict:
    return resp.success(await monitoring_metric_service.create_metric(db, payload), msg="已写入")


@router.get("/metric/series", response_model=ResponseModel, summary="指标时间桶聚合")
async def metric_series(
    db: DBSession,
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_VIEW),
    metric_name: str = Query(description="指标名称"),
    bucket: str = Query(default="hour", description="minute / hour / day"),
    start: datetime | None = Query(default=None),
    end: datetime | None = Query(default=None),
) -> dict:
    return resp.success(
        await monitoring_metric_service.series(
            db, metric_name=metric_name, bucket=bucket, start=start, end=end
        )
    )


@router.delete("/metric/prune", response_model=ResponseModel, summary="按保留期清理指标")
async def prune_metrics(
    db: DBSession,
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_MANAGE),
    retention_days: int = Query(default=30, ge=1, le=3650),
) -> dict:
    deleted = await monitoring_metric_service.prune(db, retention_days=retention_days)
    return resp.success({"deleted": deleted}, msg="已清理")


@router.delete("/metric/{metric_id}", response_model=ResponseModel, summary="删除指标")
async def delete_metric(
    metric_id: int,
    db: DBSession,
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_MANAGE),
) -> dict:
    await monitoring_metric_service.delete_metric(db, metric_id)
    return resp.success(None, msg="已删除")


# ================================================================ SLA（批次 10）
@router.get("/sla", response_model=ResponseModel, summary="SLA 报表列表")
async def list_sla_reports(
    db: DBSession,
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_VIEW),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    license_id: int | None = Query(default=None),
    is_compliant: bool | None = Query(default=None),
) -> dict:
    items, total = await sla_service.list_reports(
        db, page=page, page_size=page_size, license_id=license_id, is_compliant=is_compliant
    )
    return resp.success_page(items, total, page, page_size)


@router.post("/sla", response_model=ResponseModel, summary="登记 SLA 报表")
async def create_sla_report(
    payload: SLACreate,
    db: DBSession,
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_MANAGE),
) -> dict:
    """手工登记；``uptime_percentage`` 不传则用与 ``/sla/compute`` 相同的真实算法算出"""
    return resp.success(await sla_service.create_report(db, payload), msg="已登记")


@router.post("/sla/compute", response_model=ResponseModel, summary="按真实告警计算 SLA")
async def compute_sla(
    payload: SLAComputeRequest,
    db: DBSession,
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_MANAGE),
) -> dict:
    """宕机时长 = 周期内 ``critical`` 告警窗口**合并**后的分钟数；算出后写入一条报表"""
    return resp.success(await sla_service.compute(db, payload), msg="已计算并登记")


@router.get("/sla/stats", response_model=ResponseModel, summary="SLA 达标聚合")
async def sla_stats(
    db: DBSession,
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_VIEW),
) -> dict:
    return resp.success(await sla_service.stats(db))


@router.get("/sla/{report_id}", response_model=ResponseModel, summary="SLA 详情")
async def get_sla_report(
    report_id: int,
    db: DBSession,
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_VIEW),
) -> dict:
    return resp.success(await sla_service.get_report(db, report_id))


@router.put("/sla/{report_id}", response_model=ResponseModel, summary="更新 SLA 报表")
async def update_sla_report(
    report_id: int,
    payload: SLAUpdate,
    db: DBSession,
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_MANAGE),
) -> dict:
    return resp.success(await sla_service.update_report(db, report_id, payload), msg="已保存")


@router.delete("/sla/{report_id}", response_model=ResponseModel, summary="删除 SLA 报表")
async def delete_sla_report(
    report_id: int,
    db: DBSession,
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_MANAGE),
) -> dict:
    await sla_service.delete_report(db, report_id)
    return resp.success(None, msg="已删除")


# ─────────────────────────── 慢查询（采集自 SQLAlchemy 引擎事件）───────────────────────────
# 采集点见 src/utils/database/slow_query_hook.py：引擎初始化时挂 before/after_cursor_execute，
# 每次查询计入总量、超过阈值才记明细（进程内队列，默认保留最近 1000 条）。
@router.get("/slow-queries", response_model=ResponseModel, summary="慢查询列表与统计")
async def list_slow_queries(
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_VIEW),
    limit: int = Query(default=50, ge=1, le=500),
    hours: int = Query(default=24, ge=1, le=720),
    table: str | None = Query(default=None, description="按表名过滤"),
    query_type: str | None = Query(default=None, description="按语句类型过滤（SELECT/UPDATE…）"),
) -> dict:
    """慢查询明细 + 汇总统计 + 优化建议

    统计是**进程内**的：多 worker 部署下每个进程各记一份（全局视图需另写 Redis/表）。
    """
    from shared.services.performance.slow_query_logger import slow_query_logger

    return resp.success({
        "threshold_ms": round(slow_query_logger.threshold * 1000, 2),
        "items": slow_query_logger.get_slow_queries(
            limit=limit, hours=hours, table=table, query_type=query_type
        ),
        "statistics": slow_query_logger.get_statistics(hours=hours),
        "suggestions": slow_query_logger.get_optimization_suggestions(),
    })


@router.put("/slow-queries/threshold", response_model=ResponseModel, summary="更新慢查询阈值")
async def update_slow_query_threshold(
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_MANAGE),
    threshold_ms: float = Query(..., gt=0, le=60000, description="慢查询阈值（毫秒）"),
) -> dict:
    from shared.services.performance.slow_query_logger import slow_query_logger

    slow_query_logger.update_threshold(threshold_ms / 1000)
    return resp.success({"threshold_ms": threshold_ms}, msg="已更新")


@router.delete("/slow-queries", response_model=ResponseModel, summary="清空慢查询记录")
async def clear_slow_queries(
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_MANAGE),
) -> dict:
    from shared.services.performance.slow_query_logger import slow_query_logger

    slow_query_logger.clear_logs()
    return resp.success(None, msg="已清空")


# ─────────────────────── 查询优化（真实采集数据 + 真实计划分析）───────────────────────
@router.get(
    "/query-optimizer/analysis",
    response_model=ResponseModel,
    summary="查询优化分析（按 SQL 指纹聚合 + N+1 嫌疑）",
)
async def query_optimizer_analysis(
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_VIEW),
    hours: int = Query(default=24, ge=1, le=720, description="统计窗口（小时）"),
    limit: int = Query(default=20, ge=1, le=200, description="返回的指纹数量"),
    min_executions: int = Query(default=10, ge=2, le=1000, description="N+1 判定的最少执行次数"),
    max_avg_duration: float = Query(
        default=0.5, gt=0, le=60, description="N+1 判定的单次平均耗时上限（秒）"
    ),
) -> dict:
    """按归一化 SQL 指纹聚合的慢查询排行 + N+1 嫌疑 + 规则化建议

    数据源是引擎事件真实采集到的慢查询；单条不慢但高频的查询只有按指纹聚合才看得见。
    """
    return resp.success(
        query_optimizer_service.analysis(
            hours=hours,
            limit=limit,
            min_executions=min_executions,
            max_avg_duration=max_avg_duration,
        )
    )


@router.post(
    "/query-optimizer/explain",
    response_model=ResponseModel,
    summary="对指定 SELECT 生成查询计划分析",
)
async def query_optimizer_explain(
    payload: QueryExplainRequest,
    db: DBSession,
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_VIEW),
) -> dict:
    """真跑 ``EXPLAIN (FORMAT JSON)`` 并解析计划；**不执行**该 SQL（不带 ANALYZE）"""
    return resp.success(await query_optimizer_service.explain(db, payload.sql))


# ─────────────────────────── 性能综合报告 ───────────────────────────
@router.get(
    "/performance-report",
    response_model=ResponseModel,
    summary="性能综合报告（RUM + 慢查询 + 服务器 + 告警 / 指标 / SLA）",
)
async def performance_report(
    db: DBSession,
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_VIEW),
    hours: int = Query(default=24, ge=1, le=720, description="统计窗口（小时）"),
    top: int = Query(default=5, ge=1, le=50, description="Top N 条目数"),
) -> dict:
    """聚合真实数据源：RUM（前端上报）、慢查询（引擎采集）、服务器采样、告警 / 指标 / SLA 真表"""
    return resp.success(await performance_report_service.report(db, hours=hours, top=top))


# ─────────────────────────── 告警推送渠道（任务 9） ───────────────────────────
@router.get("/alert-channel", response_model=ResponseModel, summary="告警推送渠道列表")
async def list_alert_channels(
    db: DBSession,
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_VIEW),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    platform: str | None = Query(default=None, description="telegram/discord/slack/webhook/email"),
    is_active: bool | None = Query(default=None),
) -> dict:
    items, total = await alert_channel_service.list_channels(
        db, page=page, page_size=page_size, platform=platform, is_active=is_active
    )
    return resp.success_page(items, total, page, page_size)


@router.post("/alert-channel", response_model=ResponseModel, summary="新建告警推送渠道")
async def create_alert_channel(
    payload: AlertChannelCreate,
    db: DBSession,
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_MANAGE),
) -> dict:
    """``bot_token`` 落库前 AES-256-GCM 加密；读接口只回 ``has_token``"""
    return resp.success(
        await alert_channel_service.create_channel(db, payload.model_dump(exclude_unset=True)),
        msg="已创建",
    )


@router.put("/alert-channel/{channel_id}", response_model=ResponseModel, summary="更新告警推送渠道")
async def update_alert_channel(
    channel_id: int,
    payload: AlertChannelUpdate,
    db: DBSession,
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_MANAGE),
) -> dict:
    return resp.success(
        await alert_channel_service.update_channel(
            db, channel_id, payload.model_dump(exclude_unset=True)
        ),
        msg="已保存",
    )


@router.delete("/alert-channel/{channel_id}", response_model=ResponseModel, summary="删除告警推送渠道")
async def delete_alert_channel(
    channel_id: int,
    db: DBSession,
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_MANAGE),
) -> dict:
    await alert_channel_service.delete_channel(db, channel_id)
    return resp.success(None, msg="已删除")


@router.post(
    "/alert-channel/{channel_id}/test",
    response_model=ResponseModel,
    summary="测试推送渠道（真实发送）",
)
async def test_alert_channel(
    channel_id: int,
    db: DBSession,
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_MANAGE),
) -> dict:
    """真实发一条测试消息，返回 HTTP 状态码与响应摘要（失败也如实返回，不吞异常）"""
    result = await alert_channel_service.test_channel(db, channel_id)
    return resp.success(result, msg="已发送" if result["sent"] else "发送失败（详见 detail）")


@router.post("/alert/{alert_id}/dispatch", response_model=ResponseModel, summary="推送告警到渠道")
async def dispatch_alert(
    alert_id: int,
    payload: AlertDispatchRequest,
    db: DBSession,
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_MANAGE),
) -> dict:
    """推送到所有 ``enable_system_alert`` 的启用渠道；``force=true`` 忽略该开关（手工补发）"""
    result = await alert_channel_service.dispatch_alert(db, alert_id, force=payload.force)
    return resp.success(result, msg=f"成功 {result['sent']} / 失败 {result['failed']}")


@router.get("/alert/{alert_id}/deliveries", response_model=ResponseModel, summary="告警推送历史")
async def alert_deliveries(
    alert_id: int,
    db: DBSession,
    _current: CurrentUser,
    _perm=AuthControl(codes.MONITOR_VIEW),
) -> dict:
    return resp.success(await alert_channel_service.deliveries(db, alert_id))
