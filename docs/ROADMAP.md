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

## 建议的推进顺序

```
第 1 周   P0-1 P0-2 P0-3        ← 先把"发布可用"钉牢
第 2 周   P1 前 3 个巨型文件     ← seo.vue / translation service / backup_service
第 3 周   P1 后 4 个 + P2-4     ← 剩余拆分 + ruff 基线清零
第 4 周   P2-1 P2-2 P2-5        ← 覆盖率、假测试、体积
待环境    P2-3                  ← a11y（需要能跑的实例）
按业务    P3-1 … P3-4
常驻      依赖更新
```

每个任务一个 PR；P1 的拆分类 PR 必须满足「单文件 ≤600 行 + 全量测试绿 + type-check/build 绿」三条才能合。
