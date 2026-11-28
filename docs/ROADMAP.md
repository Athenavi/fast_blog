# FastBlog 开发路线图

> 基线：`1.261127.01`（2026-11-28，main = tag `de7762ab`）
> 本文只列**有实证依据**的任务：每条都标注了当前实测数据与验收标准，不写"优化性能""提升体验"这类无法验收的条目。
> 优先级按「阻塞发布 → 收益可量化 → 需要外部条件」排列。

## 0. 当前基线

| 维度 | 实测 |
|---|---|
| API | 11 域 / 97 模块 / **925 路由** |
| 测试 | **1849 passed, 8 skipped**，全量 **~483s** |
| 代码规模 | tracked 1,701 文件；后端 Python 约 17 万行、前端 9.2 万行 |
| 门禁 | `ruff check .` 0 error（CI 规则集）；前端 `type-check` / `build` 通过 |
| 前端产物 | `.output` **15.05 MB** / 2469 文件；首屏预算 200 KB、全量 1600 KB（`check-bundle-budget`） |
| 未清基线 | W293 行尾空白 1377、I001 import 排序 346、E501 行宽 186、UP017 `datetime.UTC` 94 |
| 依赖待更新 | dependabot 开着的 9 个分支 |

---

## P0 · 收尾与稳定性（1–2 人日）

### P0-1 CI 复绿确认
- **现状**：上一次失败是 `pywebpush 2.5.0` 与 `cryptography==44.0.0` 冲突，已钉回 2.3.0；SAML 缺 xmlsec 拖垮启动也已修。**但 `http-ece`（pywebpush 的 C 扩展）要在 ubuntu runner 现编译，本地无法验证。**
- **动作**：看 Actions 结果。若 `http-ece` 编译失败 → 把 `pywebpush` 移入 `[project.optional-dependencies].webpush`，主 `requirements.txt` 变成零编译依赖。
- **验收**：`ci.yml` 全绿（lint / test-quick / test-full / test-frontend / test-backend / security / docker）。

### P0-2 发布包可用性回归 ⏳ 文档已完成，待干净机器实测
- **现状**：`release/` 里的 zip 是遗留项修复前构建的；上一轮暴露出「解压即跑」会缺依赖且启动失败的体验问题。
- **已完成**：`docs/DEPLOYMENT.md` 新增 §3.1「不使用 Docker：从发布包直接运行」——写明发布包不含
  Python 依赖、给出五步流程、列出四条实际踩到的启动失败与处理（缺 xmlsec/typer、Windows 上
  `http-ece` 编译失败、`DB_NAME` 提示、`alembic` 不在 PATH）；§11 补了包内布局与「不含什么」。
  本地按最新代码重建并核对包内容（3,425 条目 / 14.86 MB）。
- **待做**：在没有 venv 的干净机器上照文档逐条敲一遍，确认 15 分钟内能起服务并登录。
- **验收**：文档步骤与实际一致（逐条执行无偏差）。

### P0-3 清掉最后两块确认死代码 ✅ 已完成（2026-11-28，`-3,116` 行）
| 文件 | 行数 | 证据 |
|---|---|---|
| `scripts/config_repair.py` | 882 | 全仓 0 引用 |
| `scripts/generate_routes.py` | 1,298 | 输入 `config/routes.yaml` **不存在**（用户确认整个删除，不保留 `generate-model` 路径） |
| `scripts/jinja_filters.py` | 176 | 只被 `generate_routes.py` 使用 |
| `scripts/templates/*.jinja2` | 497 | 4 个模板只被 `generate_routes.py` 渲染 |
| `tests/test_generate_routes_model.py` | 263 | 只测被删的生成器 |
- **同时修正的文档**：`docs/DEVELOPMENT.md` 的目录树、数据模型流程（原写"models.yaml 是唯一权威，
  用 generate_routes 生成骨架"）、命令清单、迁移数量（原写 7 个、实际 10 个）、两处指向已删
  `frontend/web/README.md` 的引用；`tests/README.md` 的工具链行。
- `config/models.yaml` **保留**：它不是死文件，`scripts/apply_tenant_scope.py` 仍以它为输入。
  文档已改说明为「模型登记表，不再驱动代码生成」。

---

## P1 · 技术债：巨型文件拆分（6–8 人日）

现状 Top 文件（行数）与建议拆法。拆分**只做结构，不改行为**，每个文件拆完必须 `type-check`/全量测试通过。

| 文件 | 行数 | 建议 |
|---|---|---|
| `frontend/web/src/pages/analytics/seo.vue` | **1804** | 12 个 tab 各成 `components/admin/seo/*.vue`，页面只剩 tab 编排 + 共享筛选；顺带把 `seo` 的 12 个 API 调用收敛到 `api/modules/seo.ts` |
| `src/api/v3/modules/system/translation/service.py` | **1584** | ✅ **已完成**：拆为 `constants`(240) + `providers`(212) + `text_utils`(267) + `progress`(167) + `formatting`(143) + `io_formats`(257)，`service.py` 只留 `TranslationService` 编排层（630 = 实现 568 + 再导出 62）。保留再导出是因为 controller 与测试直接 `from ...service import X` 已是既有契约 |
| `shared/services/system/backup_service.py` | **1253** | 拆 `full` / `incremental` / `cloud`（S3·OSS 上传与 SigV4 已独立在 `ops/backup/cloud.py`）/ `restore` |
| `src/utils/upload/public_upload.py` | **1219** | 拆 `processors/{image,video,audio}.py` + `upload_flow.py`；`FileProcessor` 现在一个类扛了四种媒体 |
| `frontend/web/src/api/index.ts` | **1069** | 113 条 re-export + 89 个类型块；按域拆成 `api/index.ts`（只 re-export）+ `api/types/*.ts`，并修掉与 `api/modules/adminMenu.ts` 重复定义的 `MENU_TYPE_*` |
| `frontend/web/src/pages/content/media.vue` | 1029 | 拆 `MediaTree` / `MediaGrid` / `MediaList` / `MediaDetailDrawer` 四个组件（现在四块视图挤在一个 SFC） |
| `scripts/cli.py` | 1071 | ✅ **已完成**：拆成 `scripts/cli_commands/`（project 205 / db 196 / plugin 168 / user 156 / theme 110 / cache 76 / generate 73），`cli.py` 只留 argparse 注册（191）。顺带删掉 `generate_model` 空壳（它指向已删的 `apps/`）并改为提示新流程。**两套 CLI 并存（`cli/` Typer 与 `scripts/cli.py` argparse）仍未合并** —— 那是行为变更（命令签名不同），需单独立项 |

- **验收**：每个文件拆完后单文件 ≤600 行；拆分前后 `pytest` 全绿、`type-check` + `build` 通过；README「代码规模」无需改动。
- **风险**：纯重构无行为变化，但要防"搬家时顺手改逻辑"。建议一个文件一个 PR，diff 只看"移动 + 引用路径"。

#### P1 实际进度与剩余清单（2026-11-28 实测）

后端 4 个已完成：`translation/service.py` 1584→620、`backup_service.py` 1253→149、
`public_upload.py` 1219→217、`scripts/cli.py` 1071→195。

但**拆分后仍有 33 个 ≥600 行的 Python 文件**（不含 3 个测试文件与 alembic 迁移）—— 这条清单
比 ROADMAP 原先列的 Top 7 大得多。不按"行数一刀切"排期，改按「行数 × 变更频率」排：

| 行数 | 文件 | 备注 |
|---|---|---|
| 880 | `src/app.py` | 应用入口，中间件/路由注册集中处；拆分收益高但风险也最高，建议最后做 |
| 845 | `content/yjs/service.py` | 协作 CRDT |
| 829 | `system/oauth/service.py` | OAuth/OIDC |
| 819 | `plugins/plugin_manager/core.py` | 插件加载与生命周期 |
| 819 | `content/article/service.py` | 文章主链路 |
| 811 | `scripts/scaffold_generator.py` | 只有 CLI 用 |
| 805 | `shared/services/integrations/migration_service.py` | 与 `ops/migration` 有重叠嫌疑 |
| 802 | `system/workflow/service.py` | 审批流 |
| 798 | `commerce/shop/service.py` | 商城 |
| 784 | `shared/services/users/session_management_service.py` | 会话 |
| 779 | `shared/services/payment/tax_compliance.py` | 税务（疑似零引用，先确认存活） |
| 772 | `shared/services/ai/content_creator.py` | AI 生成 |
| 763 | `analytics/report/service.py` | 报表 |
| 762 | `ops/cdn/remote.py` | CDN 远端适配 |
| 740 | `chat/web_push/service.py` | 推送 |
| 737 | `shared/services/seo/seo_service.py` | 疑似 v2 遗留，先确认存活 |
| 700 | `content/media/service.py` | 媒体（刚加过 thumbnail 端点） |
| 683～606 | `system/edge`、`ops/migration/importers`、`shared/services/plugins/plugin_manager/manifest`、`shared/services/payment/order_management`、`ops/upgrade/executor`、`shared/services/widgets/widget_manager/service`、`shared/services/compliance/compliance_service`、`content/amp/service`、`shared/services/ai/core_skills`、`src/extensions.py`、`shared/services/core/membership`、`utils/security/safe`、`shared/services/integrations/wordpress_import` | 同批处理 |

**先做存活确认的**：`tax_compliance`、`seo_service`、`core_skills`、`order_management`、`migration_service`
在遗留项 4 的勘察里都属于「仅被 `__init__.py` 再导出」那一档 —— 先确认是不是死代码，是就直接删，
不是再拆。拆一个 800 行文件和一个删一个 800 行文件，收益一样但风险差一个数量级。


---

## P2 · 质量治理（4–6 人日）

### P2-1 覆盖率基线与关键路径补测
- **现状**：97 个 v3 controller 按模块名去重后 84 个，其中 **58 个没有同名测试文件**（多数靠同域合并覆盖，如 `test_v3_content.py` 同时覆盖 article/category/tag/comment，但**没有覆盖率数据支撑**）；`pytest-cov` 未装。
- **动作**：装 `pytest-cov` → 跑一次全量拿基线 → 把「<60% 且属核心链路」的模块列出来（重点是 `content/article`、`system/auth`、`system/permission`、`commerce/payment`）。
- **验收**：`docs/` 下有一份覆盖率基线表；核心模块 ≥70%；CI 加一条 non-blocking 的覆盖率报告。

### P2-2 清理"自我验证"的假测试
- **现状**：已发现 2 个（`TestCommentService` 的用例 patch 自己的 mock 再断言 mock 返回值，删掉被测模块后仍"通过"，已在遗留项 4 处理时删除）。同类问题可能还有：全仓 `@patch(...)` 后只断言 `mock.return_value` 的用例。
- **动作**：扫描 `@patch` 用例，筛出"断言目标全是 mock"的，要么补真实断言，要么删。
- **验收**：抽查任意 20 个 `@patch` 用例，每个都能指出"验的是哪段真实代码"。

### P2-3 前台 a11y 清零（遗留项 6）
- **现状**：`e2e/a11y.spec.ts` 有 26 处基线内违规（图标按钮缺可访问名、表单 label、横向滚动容器缺 `tabindex`、对比度）；**需要运行中的后端 + 超管凭据**才能跑。
- **动作**：起环境 → `npm run test:e2e:a11y` → 按类别修（四类分四批）→ 逐批收紧 `a11y-baseline.json`。
- **验收**：基线降到 0；`A11Y_UPDATE_BASELINE=1` 后可长期守住。

### P2-4 把剩余 ruff 基线清掉
- **现状**：W293 1377、I001 346、E501 186、UP017 94（共约 2,000 条，纯风格）。
- **动作**：按「W293 → UP017 → I001 → E501」顺序分批 `--fix`，每批跑全量测试；E501 建议直接调 `line-length` 而非硬拆行。
- **验收**：`[tool.ruff.lint] select` 扩到 `["E","F","W","I","UP"]` 且仍 0 error；pyproject 里"待清理基线"注释撤掉。

### P2-5 前端产物体积
- **现状**：`.output` 15.05 MB；首屏预算 200 KB、全量 1600 KB 由 `check-bundle-budget.mjs` 守。
- **动作**：先看现有预算的实测值（脚本会打印），把 Element Plus 与 ECharts 改成路由级按需加载；后台 12 个 ECharts 图表页优先。
- **验收**：全量 bundle 下降 ≥15%；预算阈值同步下调并写进 CI。

---

## P3 · 产品能力缺口（按业务优先级排，暂无工时承诺）

以下四项来自 `vendor/handover.md`（已并入 CHANGELOG 的「已知限制」），是**真实功能缺口**而非技术债：

| # | 能力 | 现状 | 建议 |
|---|---|---|---|
| P3-1 | 页面构建器可视化 | `page_builder` 是 JSON 直通，没有拖拽编排，**也没有前台渲染器** | 先做前台渲染器（区块已有 `blocks/*.vue` 可复用），编辑器后置 |
| P3-2 | 容器化备份/恢复 | 镜像里缺 `pg` 客户端，容器内跑备份失败 | Dockerfile 装 `postgresql-client`；或改走 `asyncpg` 的 `COPY TO` |
| P3-3 | 指标导出 | 没有 Prometheus / OpenTelemetry 端点 | 用现成的 `system/monitor` 数据源，加 `/api/v3/system/monitor/metrics`（Prometheus 文本格式） |
| P3-4 | 短信告警渠道 | `alert_channel_service` 只有 email/webhook，SMS 明确未实现（库里也没有网关配置表） | 先加配置表与 `sms-provider` 插件对接，再补渠道实现 |

---

## 依赖更新（与上述并行，独立小任务）

dependabot 现开 9 个分支，建议分三档处理：

| 档 | 分支 | 处理 |
|---|---|---|
| 直接合 | `actions/checkout-7`、`actions/cache-6`、`web-vitals-6.2.3`、`cachetools-8.0.0` | rebase 到新 main 后合并，跑一次 CI |
| 需复核 | `sentry-sdk-2.72.0` / `2.75.0`（两个重复，留新的）、`vueuse/core-15.0.0` | 看 breaking changes，前端那条要过 e2e |
| 谨慎 | `strawberry-graphql-0.341.2` | 必须连带复核 `graphql-core==3.2.8` 钉版（3.3+ 会让 `test_v3_graphql.py` 收集期 ImportError） |
| 暂缓 | `docker/python-3.15-slim` | 3.15 尚未 GA，且 `pyproject` 声明 3.11–3.13 的 classifier，先不动 |

已关闭建议：`dependabot/pip/wtforms-*` —— `wtforms` 已作为零引用包删除，合并会把 Flask 时代依赖带回来。

---

## 功能路线（F1–F4）

> 只列**有证据的缺口**：要么是"设施齐全只差最后一环"的半成品闭环，要么是运维/产品上确实缺的能力。
> 不写"再做一个大功能"式的空想。每条都附了当前的实测证据。

### 判断依据（2026-11-28 勘察）

| 项目 | 实测 |
|---|---|
| v3 后端 | 11 域 / 100 模块 / 65,501 行 |
| 前端页面 | 93 个（system 25、content 13、ops 11…） |
| 前端组件 | admin 42、editor 10、site 63、ui 12 |
| 已具备能力 | 创作（编辑器 + Yjs 协作）、审核、多平台发布、RSS/sitemap（`analytics/seo/feed.py`）、关注流、VIP/打赏/商城、积分勋章、备份（含云与增量）、进程监督、在线升级、CDN、数据迁移、GDPR、第三方集成 |

结论：**能力面已经很宽**。真正的问题不是"缺功能"，而是有几个功能**建了但闭环没接上** —— 投入小、见效快，优先级应该高于新功能。

---

### F1 · 打通三个半成品闭环（1–2 周，最高性价比）

#### F1-1 页面构建器：编辑器能建，前台看不到 ⭐ 最严重

证据：
- 后端 `content/page_builder`：6 个路由，**全部是管理端点**（列表 / 新建 / 详情 / 更新 / 删除 / 发布），
  **没有公开读端点** —— 前台连数据都拿不到
- 数据格式 `blocks_data: list[dict]`，后端注释明写"块对象结构由前端定义，后端只透传"
- 前端只有 `pages/content/page-builder.vue`（493 行，编辑器）+ `api/modules/pageBuilder.ts`（API 客户端），
  **没有任何组件消费 `blocks_data`**
- 前台 `pages/p/[slug].vue` 渲染的是**另一条线**（`content/page` 的 `content` 字段，纯 HTML），两者不相通

也就是说：运营在后台拖出页面、点了发布，访问 `/p/<slug>` 看到的不是它。

要做：
1. **定义区块契约**（前端 + 后端共用）：`{type, id, props, children?}`，先支持
   `hero / richtext / image / gallery / cta / video / embed / columns / divider / spacer` 十种
2. 前端 `components/blocks/*.vue`：每种区块一个 SSR 安全组件（**不用 v-html**，props 逐字段渲染）
3. 公开读端点 `GET /api/v3/content/page-builder/public/slug/{slug}`（只返回 `is_published=true`，
   与 `content/page` 的 `public/slug` 同一鉴权模型）
4. 前台路由分流：`p/[slug]` 先查 page_builder，命中走区块渲染器，否则回落 `content/page`
5. 后端加区块结构校验（现在是 `list[dict]` 全透传，脏数据会一路灌到渲染器）

验收：后台拖 10 种区块 → 发布 → 前台 SSR 输出对应 DOM（`curl` 可见，无需 JS）；未发布返回 404；
缺字段的脏块不导致 500。

#### F1-2 AI 生成结果落不到草稿箱 ✅ 已完成（2026-11-28）

证据：`ai/skill/builtin.py` 的 `content_creator` 有真实 LLM 调用（复用 `ai/config` + `ai/llm` +
`workflow/tasks` 的提示词），但**只把文本返回给调用方**，全仓无 `insert(Article)` —— 生成完还得手工复制。

做法：`content_creator` 新增 `persist=none|article_draft`（默认 none）+ `title` / `category_id` /
`tags` 三个可选参数。选 `article_draft` 时复用 `article_service.create_article`（slug 冲突检查、
tags 归一化、缓存失效、正文落 `article_content` 都走同一条路径），**强制 `status=0`**，
返回 `article_id` 与 `editable_url`。标题留空则从输出的首个标题行推导（去 Markdown 标记、截断 255）。

**顺带修掉两个互补的事件 bug**（这是做 F1-2 时暴露的，必须先修，否则落草稿会误发通知）：

| 路径 | 修前 | 后果 |
|---|---|---|
| `create_article(status=0)` | **无条件发** `article.published` | 新建草稿也触发 newsletter 群发、积分 +10、SEO 生成 |
| `set_published(publish=True)` | **完全不发** | 「先存草稿、过几天发布」这条最常见路径永远不通知订阅方 |

正确语义：只有状态真正进入「已发布」才发 —— 新建即发布发、草稿转发布发、重复发布不重复发、
新建草稿不发。`tests/test_v3_article_publish_events.py` 用 5 个用例钉住这四种情形。

验证：`tests/test_v3_ai_content_persist.py`（12 个用例）+ 上面 5 个，共 17 个新增用例。

#### F1-3 容器内备份跑不了 ✅ 已完成（2026-11-28）

证据：`Dockerfile` 只装了 `libpq5`（**运行时库**），没装 `postgresql-client` —— 容器里没有
`pg_dump` / `pg_restore`。而 `backup_db.py` 的两个核心方法正是调它们。宿主机上跑测试发现不了
（那里有系统 pg 客户端），所以 32 个备份测试全绿也照样在容器里点「备份」失败。

做法：Dockerfile 装 `postgresql-client`，并在注释里写明版本约束 —— `pg_dump` 必须
**≥ 服务端大版本**（compose 是 `postgres:16-alpine`）；`python:3.14-slim` 基于 Debian trixie，
其 `postgresql-client` 是 17，满足。将来把 postgres 镜像升到 18 时要一起升级。

> 仍待验证：真实 `docker compose build` + 容器内跑一次备份→恢复。本地无 Docker，只能靠 CI 的
> `docker` job 或你在有 Docker 的机器上确认。


---

### F2 · 可观测性（3–5 天）

#### F2-1 没有任何指标导出 ✅ 已完成（2026-11-28）

证据：全仓无 `/metrics`、无 `prometheus_client`；`ops/supervisor` 的 `health/metrics` 是进程状态，不是业务指标。

做法：新增 `src/utils/metrics.py`（进程内 counter / gauge / histogram + 文本 exposition，
**不引入新依赖**）与 `GET /api/v3/system/monitor/metrics`。

指标集：`http_requests_total{method,path,status}`、`http_request_duration_seconds`（histogram，
桶 5ms–10s）、`http_in_flight_requests`、`db_pool_checked_out/_size/_overflow`、
`cache_hit_ratio`、`process_uptime_seconds` / `_resident_memory_bytes`、
`worker_info{pid,ppid}` / `info{version,environment}`。

**两个关键设计**：

1. **path 标签用路由模板而不是实际路径** —— 否则 `/api/v3/content/article/12345` 里每个 ID
   都是一条独立时间序列，基数直接爆掉（还泄露 ID）。拿不到路由时统一归到 `__unmatched__`。
2. **鉴权用共享密钥而非 JWT** —— Prometheus 抓取不带登录态。`METRICS_TOKEN` 设置后要求
   `Authorization: Bearer`，未设置则放行（指标不含 ID / 用户 / 请求参数）。

**多 worker 限制已写进文档**：`--workers N` 时每个进程独立计数，抓到的是「处理该请求的 worker」
的视角；导出里带 `fastblog_worker_info{pid=...}` 便于识别。推荐指标场景用 `WORKERS=1`，
或后续做 Redis 聚合。

验证：`tests/test_metrics.py`（22 个用例）覆盖计数/仪表/直方图累计语义、未声明指标与未知标签报错、
标签转义（引号/反斜杠/换行）、路由模板而非实际路径、端点鉴权三种情形、
中间件埋点（按模板聚合、延迟记录、in-flight 归零、**异常路径也落 500 计数且 in-flight 归零**）。

> 业务指标（`articles_published_total` 等）未做：需要决定计数来源（DB 聚合 vs 事件累计），
> 与下一个待决事项（SMS 砍还是做）一起排。


#### F2-2 SMS 渠道 ✅ 已核实：无需改动，只修正了误导性注释（2026-11-28）

原判断「SMS 只有 TODO、从未实现」**不准确**。核实后：

- SMS **发送能力**已由 `plugins/sms-provider` 提供（阿里云 / 腾讯云 / Twilio，对外能力
  `send:custom:sms`，含 112 行 metadata 与后台设置页）
- 告警推送**有意不接 SMS**：`alert_channel_service.PLATFORMS` 只含
  telegram / discord / slack / webhook / email，且 `create_channel` 对不在白名单的平台
  **直接 400 并列出可选值** —— 不存在「配了不生效」的静默失败
- 前端也没有 SMS 选项

所以「砍掉」这个动作无对象可砍。改的是注释：原先写「v2 也只有 TODO，从未实现」，
会让人以为核心也缺短信发送能力、需要自己实现一遍。现在写明三条理由 ——
发送能力在插件、告警不适合短信（高频/可重复/计费按条/长度模板限制）、白名单直接拒绝。

> 如果将来真要「告警 + 短信」，正确做法是在 `PLATFORMS` 里加 `sms` 并委派到插件的
> `send:custom:sms` 能力（不是再写一套网关客户端）。那是新功能，需要先确认成本模型。


---

### F3 · 内容消费端增强（2–3 周）

前置：需要产品侧确认优先级，这里只列有代码依据的候选。

1. **主题系统闭环**：`components/site/ThemePage.vue`（88 行）+ `pages/extension/theme.vue`（管理页）+
   两个主题插件（`magazine`、`modern-minimal`）。需核实：主题切换后前台是否真的换版式，
   还是只换了配色。这是内容型产品的门面。
2. **全站搜索**：`pages/search.vue`（107 行）+ `analytics/search.vue`（搜索分析）；
   后端有 `meilisearch-python-sdk` 依赖，需核实是"真接了 Meilisearch"还是"只有页面"。
3. **订阅/Newsletter**：`plugins/newsletter` 是插件，核心无订阅者管理；`marketing/form` 可承载表单。
   若要做"邮件列表 + 定时推送"，需要订阅者表 + 退订 + 发送队列。

---

### F4 · 多租户运营（按需）

证据：多租户已在 `system/site`（11 路由 / 99 行 service，很薄）+ 全表 `site_id` 隔离 +
迁移 `e5f1b8c93a07`。隔离做完了，**运营能力没做**：没有站点配额、没有用量统计、没有跨站点复制。

候选：站点级配额（文章数 / 存储 / API 调用）、用量看板、内容跨站点复制、站点级主题与配置继承。

---

## 建议的推进顺序

```
已完成   P0-1 P0-2 P0-3  +  P1 后端 4 个巨型文件（translation / backup / public_upload / cli）
第 1 周  F1-1 页面构建器闭环       ← 唯一"功能建好却用不了"的硬伤，优先
第 2 周  F1-2 AI 落草稿 + F1-3 容器备份 + F2-1 指标端点
第 3 周  F2-2 SMS 决策 + 剩余 ruff 基线（P2-4）
第 4 周  P2-1 覆盖率 / P2-2 假测试 / P2-5 前端体积
待环境   P2-3 a11y（需要能跑的实例）
评估后   F3 内容消费端、F4 多租户运营
常驻     依赖更新
暂缓     P1 剩余 29 个 ≥600 行文件（先做其中 5 个的存活确认）
```

每个任务一个 PR；P1 的拆分类 PR 必须满足「单文件 ≤600 行 + 全量测试绿 + type-check/build 绿」三条才能合。

> **注**：`CHANGELOG.md` 的「已知限制」章节已部分过时 —— 缩略图 URL、`svg_sanitizer` 收敛、
> 类型注解现代化、v2 遗留服务四项已在 2026-11-28 处理完毕；且它列的
> `system/translation.vue`(1773) 与 `system/monitoring.vue`(1581) 实际已是 **115 / 109 行**
> （已被拆过），`analytics/seo.vue`(1804) 才是唯一真正未拆的巨型页。下次发版时一并更正。

