# 更新日志

版本号格式：`主.YYMMDD.NN`（例如 `1.261127.01` = 主版本 1、2026-11-27 的第 1 次发布）。
历史版本的逐条变更可用 `git log <旧tag>..<新tag> --oneline` 或 GitHub Releases 查询。

结构参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)。

## [1.261127.01] - 2026-11-27

首个 `1.x` 版本。本版在功能收敛之外做了一次**仓库彻底清理**：删除 52 个零引用文件（约 9,200 行）、
统一版本号与文档事实、修复 4 处 v1/v2 路径残留导致的防护失效。

### 新增

- **后台 UI 骨架**：`styles/admin.css` 设计令牌（oklch 色板 + 间距/圆角/阴影）与 Element Plus 变量映射；
  后台暗色模式（复用前台 `data-theme`，同步 `html.dark`）；共享组件 `AdminPage` / `AdminListShell` /
  `AdminEmpty` / `AdminTableSkeleton` / `AdminSelectionBar` / `AdminFormDrawer`；`useAdminList` 组合式
  （行选择与批量、URL 查询同步、空/失败/加载三态）。后台 41 个列表页统一到新骨架，`useTable` 残留归零
- **文章管理**：列表迁新骨架，新增独立编辑页 `/content/article/[id]`（左侧标题/摘要/别名/正文，
  右侧发布设置与属性，顶部保存/预览/发布，未保存离开确认）
- **编辑器底座换成 CodeMirror 6 Markdown**：源码编辑 + 跟随选区的格式气泡 + 「+」/「/」块菜单；
  阅读态与编辑态同宽；文档大纲与分栏视图
- **协作**：文章历史版本管理（版本对比与删除）与实时协作编辑（Yjs CRDT + WebSocket 在场状态）
- **媒体库重构**：文件树增删改 + 网格/列表双视图（持久化）+ 拖拽上传 + 详情侧栏（预览/元信息/URL 复制/
  元数据编辑）+ 批量移动与可见性切换
- **评论管理重构**：三标签（全部/待审/已通过，带待审徽标）+ 批量通过/拒绝 + 管理员回复 + 垃圾评分
- **分类 / 标签**：树形拖拽排序、内联重命名、同层合并（服务端同事务迁移子分类与文章）
- **页面管理与权限组管理**：`/content/page`（从占位页改为完整 CRUD）与 `/system/group`（树形列表、
  组成员、组角色绑定）
- **后端批量与事务端点**：`POST /content/article/batch/publish`、`POST /content/comment/batch/decide`、
  `POST /content/comment/{id}/reply`、`POST /content/media/batch/update`、
  `POST /content/category/{id}/merge`、`POST /ops/notification/batch/{read,delete}`（均带权限码与写操作审计）
- **前台失败态**：`components/site/ErrorState.vue` + `ArticleListSection` 的 `error`/`retry`，替代
  「接口异常伪装成暂无内容」；`useToast` + `ToastHost` 统一操作反馈；24 个 `<img>` 补
  `decoding`/`loading`/尺寸
- **`install.py`**：跨平台交互式安装（环境自检 → 生成 `.env` 与 4 个强随机密钥 → 检查/下载静态 ffmpeg →
  起容器并等待 `/api/v3/health` → 迁移 → 选装种子 → 按内置角色建用户），支持 `--yes` 非交互与 `--check`
- **`scripts/create_user.py`**：按角色建用户，支持 `--password-env`（密码不进进程列表）、`--list-roles`、`--force`

### 变更

- 版本号格式由 `主.次.年份.月日`（`0.9.26.1109`）改为 `主.YYMMDD.NN`（`1.261127.01`），
  `version.txt` 仍是唯一真相源
- 前端包管理器统一为 **npm**（`frontend/web/package-lock.json`），文档不再出现 pnpm 表述
- i18n 拆分：`i18n/locales/*.json` 为真相源，构建期派生 `messages/`、`site/`、`public/i18n/admin/`
- 文档收敛：`docs/` 只保留部署、开发两篇；`frontend/web/README.md`、`docs/refactor/THEME_HOT_SWAP_PLAN.md`、
  `tests/load/README.md` 合并或移入对应正文；README / CHANGELOG / tests README 的数字与实测对齐
  （11 域 / 97 模块 / 924 路由 / 101 测试文件 / 1808 用例 / 迁移 head `c4e9a1b7d2f3`）
- 文档导出改为从 `/api/v3/openapi.json` 生成（`scripts/export_openapi.py`），不再维护手工 Postman 集合

### 修复

- **安全**：`http_cache_middleware` 的缓存豁免表全是 `/api/v1`、`/api/v2` 前缀，v3 登录与用户接口
  实际上不被跳过缓存 → 修正为 `/api/v3/system/{auth,user,install,oauth}`
- **安全**：`rate_limiter` 的端点限流键 `/api/v2/articles` 精确匹配永不命中，文章接口 200 次/小时限流
  形同不存在 → 修正为 `/api/v3/content/article`
- Swagger 的 `oauth2-redirect` 指向 `/api/v2/docs/oauth2-redirect`（404）→ 改为 v3
- 草稿预览 URL 由 `/api/v2/articles/preview/{token}` 改为 `/api/v3/content/article/public/preview/{token}`
- 静态页缓存的排除表由 `/api/v1/{admin,user,profile}` 改为 v3 路径
- `plugins/*/frontend/manifest.json` 的 `component` 由 `./admin/Page.tsx` 改为 `./admin/Page.vue`
  （宿主页实际加载 `.vue`，原登记已失效）
- `scripts/build_release.py`：打包清单误写 `.env_example`（实际文件 `.env.example`），导致发版包内没有
  env 模板；同时移除不存在的 `apps/`、`django_blog/` 目录引用
- `.pre-commit-config.yaml`：移除引用不存在脚本的 `model-lifecycle` hook；`detect-secrets` 去掉缺失的
  `--baseline .secrets.baseline` 参数
- `.gitignore` 由 GBK 混合编码转为纯 UTF-8（全仓唯一非 UTF-8 文件）；删除无效规则（`alembic.ini`
  已被追踪）、过时规则（Django `apps/*/migrations`、`frontend-next/`）与重复项
- `tests/test_v3_supervisor.py::test_run_action_executes_real_command` 在 Windows 上跳过
  （用例依赖 shell 内建 `echo`，无可执行文件；该失败在清理前的基线上同样存在）

### 移除

- **零引用后端模块 32 个（-7,129 行）**：`shared/services` 下 plugin_security_audit、plugins/dependency_manager、
  plugins/hot_swap_manager、integrations/{halo_import,ipfs_service,nft_service}、
  notifications/notification_integration_service、media/offline_download_service、users/two_factor_auth、
  articles/{article_search,user_behavior_analytics,article_analytics_service}、
  comments/comment_enhanced、seo/{seo_tracker,content_quality,breadcrumb_service,multilingual_hreflang_service}、
  ai/{ai_agent_recommendations,workflow_service}、advanced_features/personalized_feed_service、core/api_embed、
  shared/utils/plugin_database、`src/api/v3/common/enums.py`（4 个枚举零 import）、8 个空壳 schema/crud、
  `src/mcp/__main__.py`
- **零引用前端文件 21 个（-2,269 行）**：`RichEditor.vue` 及其 editor 链（`extensions.ts`、`tools.ts`、
  `callout.ts`、`MediaPickerDialog.vue`）、`AdminMediaPreview.vue`、`CollabEditor.vue`、
  `VariableVirtualList.vue`、`VirtualList.vue`、`PullToRefresh.vue`、`ArticleCard.vue`、`Placeholder.vue`、
  `useThirdPartyScript.ts`、`useHreflang.ts`、`hooks/useTable.ts`、5 个 `ui/*/index.ts` 桶文件、
  `utils/tiptap-markdown.ts`
- **前端依赖 16 个**：全部 `@tiptap/*`（13 个）、`nprogress`、`@types/nprogress`、`reka-ui`；
  同时补齐 2 个已在 import 但未声明的依赖（`@lezer/highlight`、`@intlify/core-base`）
- **一次性种子脚本 9 个（-822 行）**：`scripts/seed_batch{3..11}_menus.py`；`install.py` 同步移除
  `--seeds batch-menus` 选项。**BREAKING**：不再有 `batch-menus` 种子项，菜单由
  `seed_admin_menus --apply --grant-system-roles` 从 `frontend/web/src/utils/menus.ts` 全量同步
  （已核对 menus.ts 覆盖全部菜单 code，batch 脚本补插数据完全冗余）
- 插件前端的历史 React 实现 11 个 `.tsx`（宿主页早已改为加载同名 `.vue`）
- Django 时代残留：`scripts/cli.py` 的 4 处 `DJANGO_SETTINGS_MODULE` + `django.setup()`、
  `generate_routes.py` 的 `django_blog.django_ninja_compat` 导入、空目录 `apps/`
- `sdk/`（Python / JavaScript SDK，均指向已下线的 v2 API）、`install.sh` / `install.bat`（由 `install.py` 取代）
- `src/utils/security/ip_utils.py`（26 行 re-export shim，零使用者）
- `docs/FastBlog_API.postman_collection.json`、`.qoderignore`、`frontend/web/e2e/_tmp_*.spec.ts` ×2
- i18n 整族死命名空间 4 个（`settings` / `toast` / `validation` / `theme`，共 56 键 ×2 语言）

### 已知限制

- 媒体缩略图的 URL 仍由旧路径拼装（`/api/v1/media/thumbnail/{id}`），与 v3 的
  `/api/v3/assets/storage/{key}` 出口不一致，需专项修复（`public_upload.py`、`batch_upload_service.py`）
- `svg_sanitizer` 存在两套实现（字节级上传入口 / 媒体库 str 接口），职责不同但需收敛并补测试
- 类型注解现代化（`Optional[X]` → `X | None`、`typing.List` → `list`，约 5,700 处）未在本版执行，
  属风格重构而非清理，留待独立排期
- `shared/services` 下 43 个被 v3 替代的 v2 服务（约 14,500 行）仍保留，需按调用链逐个确认后处理
- 三个巨型管理页待拆分：`analytics/seo.vue`(1804)、`system/translation.vue`(1773)、
  `system/monitoring.vue`(1581)
- 前台 a11y 仍有基线内违规（图标按钮缺可访问名、表单 label、横向滚动容器 `tabindex`、对比度），
  由 `e2e/a11y.spec.ts` 基线比对守住不新增

## [0.8.26.0921] - 2026-09-21

- **新增**：云存储备份（S3 / 阿里云 OSS，SigV4 可离线验签）、增量/差异备份（表级 `xmin` 变更检测）、
  进程监督（`ops/supervisor`）、在线升级（预检→快照→备份→执行→回滚）、CDN 远端操作（阿里云/腾讯云/CloudFront）、
  真实数据迁移（WordPress WXR 等）、多平台内容发布、群聊消息（WebSocket）与关注流、VIP 支付与自助开通、
  打赏与收益提现、用户成长（积分/勋章/专家认证）、系统监控中心、内容协作（Yjs）、报表中心、
  页面构建器、内容审批、GDPR 同意记录、第三方集成、安全中心、社交账号管理、移动端媒体库与投稿
- **变更**：媒体文件服务迁 v3（`/api/v3/content/media/{id}/file`、受控 `/api/v3/assets/storage/**`）；
  RBAC 重构为菜单级授权 + 权限组 + 数据范围，权限码统一三段式 `module_{域}:{模块}:{动作}`；
  v3 统一响应 `{code, msg, data, pagination}` 落地；前端迁 Nuxt 4.5 单工程（前台 SSR + 后台 CSR），
  Element Plus 按需加载；i18n 双语言对称校验；PWA 与打包结构优化
- **移除**：独立进程监督器模块（并入 `ops/supervisor`）、OpenAPI 基线文档

## [0.7.26.0918] - 2026-09-18

- **新增**：两个主题插件（`magazine`、`modern-minimal`）、完整 SEO 能力（sitemap / meta / 结构化数据）
- **变更**：权限控制重构（三重缓存）、多个模块的数据统计与缓存优化、CI Node 20 → 22
- **测试**：更新性能测试工具与数据库会话模拟

## 版本时间线

| 版本            | 日期         |
|---------------|------------|
| `1.261127.01` | 2026-11-27 |
| `0.8.26.0921` | 2026-09-21 |
| `0.7.26.0918` | 2026-09-18 |
| `0.7.26.0906` | 2026-09-06 |
| `0.7.26.0905` | 2026-09-06 |
| `0.7.26.0904` | 2026-09-04 |
| `0.6.26.0831` | 2026-08-31 |
| `0.6.26.0824` | 2026-08-24 |
| `0.6.26.0705` | 2026-07-05 |
| `0.5.26.0617` | 2026-06-17 |
| `0.5.26.0615` | 2026-06-15 |
| `0.5.26.0613` | 2026-06-13 |
| `0.5.26.0612` | 2026-06-12 |
| `0.4.26.0610` | 2026-06-10 |
| `0.4.26.0604` | 2026-06-04 |
| `0.3.26.0603` | 2026-06-03 |
| `0.3.26.0602` | 2026-06-03 |
| `0.3.26.0601` | 2026-06-01 |
| `0.3.26.0530` | 2026-05-30 |
| `0.3.26.0525` | 2026-05-25 |
| `0.3.26.0523` | 2026-05-23 |
| `0.3.26.0521` | 2026-05-21 |
| `0.3.26.0520` | 2026-05-20 |
| `0.2.26.0519` | 2026-05-19 |

`0.2` – `0.7.26.0906` 的逐条变更未在本文件维护，请从 git 历史或 GitHub Releases 查询。

### 刻意不做（不是缺口）

- FastApiAdmin 兼容别名（`/list`、`/detail/{id}`、`/create`、`/update/{id}`、`/delete`、
  `/system/permission/capabilities`、`/system/role/permission/{id}`）：前端走 REST 主路径
- 三条第三方支付回调（`commerce/payment/callback/{id}`、`commerce/tipping/callback/{id}`、
  `mobile/vip/callback/{id}`）：前端无承载场景
