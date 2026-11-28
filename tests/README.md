# FastBlog 测试套件

后端测试基于 **pytest**。当前 `tests/` 下共 **101 个 `test_*.py`**（**1808 个用例**），其中 **63 个是 v3 域模块测试**
（`test_v3_*.py`），另有 38 个基础/工具测试。

> 交互式运行：`python scripts/test.py`（按域/分组多选，可组合执行；`--list` 只看清单，`--run 1,14,16` 非交互执行）。

## 运行环境

- Python 依赖：`pip install -r requirements.txt`（含 `pytest`、`pytest-asyncio`；CI 里另外显式装了这两个）
- 外部服务：**PostgreSQL 16** 与 **Redis 7**（部分用例需要；本地可 `docker compose -f docker-compose.dev.yml up -d`）
- 环境变量：`tests/conftest.py` 已为所有用例注入默认值，无需手工配置

  | 变量 | conftest 默认值 |
    |---|---|
  | `ENVIRONMENT` | `testing` |
  | `SECRET_KEY` | `test-secret-key-for-testing-only`（仅本地测试用） |
  | `JWT_SECRET_KEY` | `test-jwt-secret-key` |
  | `DB_NAME` | `fast_blog_test` |

  `test_config` fixture 提供 `database_url`（`DATABASE_URL`，默认
  `postgresql+asyncpg://postgres:postgres@localhost:5432/fast_blog_test`）与 `redis_url`（`REDIS_URL`，默认
  `redis://localhost:6379/1`）。

## 运行

```bash
python -m pytest tests/ -q                       # 全量
python -m pytest tests/test_v3_content.py -q     # 单个文件
python -m pytest tests/ -m unit                  # 仅单元测试
python -m pytest tests/ -m "not slow"            # 跳过慢用例
python -m pytest tests/ --cov=src --cov-report=html
```

标记（`pytest.ini` 与 `conftest.py` 均已注册）：`unit`、`integration`、`slow`、`asyncio`。

## v3 路由契约（唯一权威）

**新增 v3 模块或端点时，只需要改一处**：`tests/test_v3_route_contract.py`。

- 该文件从 `src/api/v3/__init__.py` 的 `DOMAIN_MODULES` **派生**检查：登记完整性、未登记模块、
  路由冲突 / 遮蔽、统一响应形状、fail-fast、鉴权分流（公开端点免登录、后台端点 401、匿名 POST 放行）、
  POST-only 路由拒绝 GET。
- 另用**全量路由快照** `tests/v3_route_snapshot.txt`（923 条 `METHOD /path`）比对：端点被删、改名、
  改方法都会立刻失败。有意变更后更新快照：

  ```bash
  python -m pytest tests/test_v3_route_contract.py --update-snapshot
  ```

> 历史说明：这些检查原先分散在 21 个 `test_v3_*.py` 里，各自维护一份
> `EXPECTED_PATHS` / `DOMAIN_MODULES` / `SYSTEM_MODULES` 副本，`DOMAIN_MODULES` 一变就要同步 21 处。
> 现已合并为上述单一权威文件（对应约 180 个重复测试项已删除，断言覆盖面反而更全）。

## 文件组织

| 分组           | 文件                                                                                        | 覆盖内容                                                                                                                                                                                                                            |
|--------------|-------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| 基础           | `test_health.py`、`test_api.py`、`test_crud_api.py`、`test_models.py`                        | 健康检查、API 端点、CRUD 骨架、模型                                                                                                                                                                                                          |
| 认证与安全        | `test_auth.py`、`test_security.py`、`test_permission_control.py`、`test_permission_cache.py` | JWT、安全中间件、权限判定与缓存                                                                                                                                                                                                               |
| 查询行为         | `test_filters.py`、`test_field_filter.py`、`test_pagination.py`                             | 过滤、字段裁剪、分页                                                                                                                                                                                                                      |
| SEO / 内容辅助   | `test_seo.py`                                                                             | sitemap、元数据等                                                                                                                                                                                                                    |
| 插件与 MCP      | `test_plugins.py`、`test_mcp_agent_engine.py`、`test_mcp_tool_handlers.py`                  | 插件系统、MCP 引擎与工具                                                                                                                                                                                                                  |
| v3 路由契约      | `test_v3_route_contract.py` + `v3_route_snapshot.txt`                                     | **唯一权威**：登记 / 冲突 / 快照 / 鉴权分流                                                                                                                                                                                                    |
| v3 域模块（63）   | `test_v3_*.py`                                                                            | 按域覆盖 `system` / `content` / `analytics` / `ops` / `extension` / `marketing` / `mobile` / `ai` / `chat` / `commerce` / `gamification`；同域多能力已合并（如 `test_v3_ai.py` = 配置与执行引擎 + Agent 技能框架，`test_v3_seo.py` = 纯函数 + 内容助手 + JSON-LD） |
| 工具链          | `test_version_manager_format.py`                                                          | `version.txt` 格式（INI 读写、`bump_version` 保格式）                                                                                                                                                                                        |
| 共享 fixture   | `conftest.py`                                                                             | 事件循环、`test_config`、环境变量默认值                                                                                                                                                                                                      |
| 压测（非 pytest） | `load/benchmark.js`                                                                       | k6 脚本，见下方「负载测试（k6）」                                                                                                                                                                                                     |

## 约定

- 文件 `test_<module>.py`、类 `Test<Feature>`、函数 `test_<behavior>`（`pytest.ini` 的 `python_files` / `python_classes` /
  `python_functions`）。
- 需要真实外部工具的能力（备份类依赖 `pg_dump` / `pg_restore` / `psql`）在工具或权限缺失时 `pytest.skip`，
  不会伪装通过。
- `DOMAIN_MODULES` 是 v3 路由的唯一事实来源；新增模块必须登记，否则启动期 fail-fast（契约测试会先一步红）。

## 注意事项

- 本机 **Redis 不可用会让登录相关用例超时**（限流/防爆破中间件同步等待缓存），表现为大面积挂起而不是 401/500。
- 迁移相关用例通过 `DATABASE_URL` + `alembic upgrade head` 建表；`alembic_migrations/env.py` 会以 `config/.env` 覆盖环境变量。
- CI 的 `test-backend` job 会跑 `tests/` 全量，并额外做 `alembic upgrade head → downgrade -1 → upgrade head` 往返（
  `.github/workflows/ci.yml`）。
- 前端 e2e 见 `frontend/web/e2e/`；凭证从 `frontend/web/.env.e2e` 读取，可用 `E2E_ADMIN_USER` / `E2E_ADMIN_PASS` 覆盖。
  并发跑多个 worker 会因后端按 IP 防爆破而被限流，建议 `--workers=1`。

## 负载测试（k6）

针对 **API v3** 的压测脚本：`tests/load/benchmark.js`。压测前请确认目标环境已装好数据（至少一个管理员账号与若干文章）。

```bash
k6 run tests/load/benchmark.js                                        # 默认直连后端 :9421
BASE_URL=http://localhost:9421 ADMIN_USER=admin ADMIN_PASS=secret k6 run tests/load/benchmark.js
BASE_URL=http://localhost:4321 k6 run tests/load/benchmark.js         # 压 nginx 入口（注意限流）

# k6 二进制不在 PATH 时可按需下载到 .k6-tool/（该目录已被 .gitignore 忽略）
```

> 走 nginx（`:4321`）时注意 `nginx/conf.d/fastblog.conf` 的限流：`/api/` 为 30r/s、登录为 5r/m、其余 50r/s。
> 高并发下出现 429/503 是限流生效，不是应用错误。

| # | 场景 | 请求 |
|---|------|------|
| 0 | 登录（每次迭代） | `POST /api/v3/system/auth/login` |
| 1 | 权限校验（最频繁） | `POST /api/v3/system/permission/check` |
| 2 | 用户列表 | `GET /api/v3/system/user?page=1&page_size=10` |
| 3 | 文章列表 | `GET /api/v3/content/article?page=1&page_size=10` |
| 4 | 仪表盘统计 | `GET /api/v3/analytics/dashboard/overview` |
| 5 | 角色列表 | `GET /api/v3/system/role?page=1&page_size=10` |
| 6 | 缓存统计 | `GET /api/v3/system/cache/stats` |

判定遵循 v3 约定：HTTP 200 **且** 响应体 `code === 200` 才算成功。

- 自定义指标：`perm_check_ms`（权限校验耗时）、`errors`（失败率）
- 阈值：`http_req_duration: p(95) < 500ms`、`errors: rate < 0.05`
- 负载曲线：预热 30s（5 VU）→ 爬升 30s（20 VU）→ 稳定 1m（50 VU）→ 高峰 30s（100 VU）

压测请针对**专用测试环境**：脚本只做读操作与登录，但高并发登录会触发防爆破与账号锁定。
登录失败时先确认账号密码、`ENVIRONMENT` 与 Redis 是否可用（限流/防爆破依赖 Redis）。
