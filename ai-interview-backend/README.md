# AI-Interview 后端脚手架说明

本文整理 FastAPI 后端的**文件路径树**，并为每个目录和关键文件给出注释，方便快速定位「某个功能写在哪、该往哪里加代码」。

> 分层约定：**API 层（`app/api`）→ Service 层（`app/services`）→ Model 层（`app/models`）**。
> 用户端（client）和管理端（backoffice）各有独立路由与认证入口，但复用同一套 Service / Model。
> 根目录的 `README.md` 是项目总览；本文是后端目录级的细读说明。

---

## 一、顶层路径树（根目录）

```text
ai-interview-backend/
├── main.py                      FastAPI 进程入口：创建 app 并启动 uvicorn
├── celery_worker.py             Celery Worker 进程入口：加载 celery_app 并启动 worker
├── app/                         业务代码根包（见下文详细展开）
├── migrations/                  Alembic 数据库迁移（含少量手工 .sql 补表脚本）
├── scripts/                     运维 / 评测 / 部署脚本
├── tests/                       pytest 测试集
├── evaluation/                  面试与简历等评测数据集、阈值与回放报告
├── resources/                   运行期静态资源（邮件 HTML 模板）
├── nginx/                       Nginx 容器与站点配置
├── uploads/                     本地上传目录（头像、简历；生产通常挂载卷）
├── .github/workflows/           后端目录下的 CI 工作流副本
├── alembic.ini                  Alembic 配置（script_location=migrations）
├── requirements.txt             Python 依赖锁
├── pytest.ini                   pytest markers 与测试策略
├── ruff.toml                    只开「运行时出错」类规则的 Lint 门禁
├── .env.example                 环境变量模板
├── Dockerfile                   生产镜像构建
├── Dockerfile.dev               开发镜像构建
├── docker-compose.yml           全栈本地编排（app / worker / beat / pg / redis / nginx）
├── docker-compose.dev.yml       开发环境覆盖
├── docker-compose.prod.yml      生产环境覆盖
├── .dockerignore                 Docker 构建上下文忽略清单
├── .gitignore                    后端本地忽略清单
└── deploy.sh                    手工按 SHA 部署的辅助脚本（CI/CD 为首选路径）
```

### 根目录逐项说明

| 路径 | 备注 |
| --- | --- |
| `main.py` | 进程入口。调用 `app.route.create_app()` 组装应用；`__main__` 下用 uvicorn 启动，`ENV=development` 时开热重载。生产一般由容器命令/`uvicorn main:app` 启动。 |
| `celery_worker.py` | Celery Worker 入口，仅加载 `app.core.celery_app.celery_app` 后 `start(['celery','worker'])`；定时任务由 `celery-beat` 容器以 `celery -A app.core.celery_app beat` 驱动，而不是 `main.py` 里的 APScheduler。 |
| `app/` | 业务主包，分层结构见第二节。 |
| `migrations/` | Alembic 迁移目录：`env.py`、`script.py.mako` 模板、`versions/` 下按时间编号的迁移脚本，另有少量手工 `.sql` 补表脚本。 |
| `scripts/` | 运维与评测脚本，见第五节。 |
| `tests/` | pytest 用例，markers 见第六节。 |
| `evaluation/` | 评测数据集、阈值与历史报告，见第七节。 |
| `resources/` | 邮件 HTML 模板（注册验证、找回密码、欢迎、候补名单验证/通知）。运行期通过文件路径读取，不需要打进 Python 包。 |
| `nginx/` | Nginx 镜像与站点配置（`default.conf` 容器内站点、`prepwise.conf` 宿主机 `/etc/nginx/sites-available` 模板）。 |
| `uploads/` | 本地文件上传落盘目录（`avatars/`、`resumes/`，仅保留 `.gitkeep`）。生产通过卷挂载，媒体工具文件另行落盘到 `uploads/media`。 |
| `.github/workflows/` | 后端目录内的 CI 工作流（quick-check、preview-deploy、production-deploy）。GitHub 只识别仓库根目录 `.github/workflows/`，此处的副本不会自动触发。 |
| `alembic.ini` | Alembic 配置入口，`script_location = migrations`；数据库 URL 由 `migrations/env.py` 从 settings 读取。 |
| `requirements.txt` | FastAPI / SQLAlchemy / asyncpg / Celery / LangGraph / OpenAI 等依赖的精确版本。 |
| `pytest.ini` | 定义 `unit` / `integration` / `evaluation` / `load` 四个 marker。 |
| `ruff.toml` | 只启用 `E9/F63/F7/F82/F811` 这类会导致运行时报错的规则作为门禁。 |
| `.env.example` | 环境变量模板（数据库、Redis、邮件、AI 服务商、鉴权密钥等）。 |
| `Dockerfile` / `Dockerfile.dev` | 生产 / 开发镜像；生产镜像已装 FFmpeg、FFprobe 供媒体工具调用。 |
| `.dockerignore` | Docker 构建上下文排除清单，避免把本地缓存、日志等打入镜像。 |
| `.gitignore` | 本地忽略清单（排除 `.env`、`uploads` 实际文件、日志等）。 |
| `docker-compose.yml` | 全栈本地编排：`app`（API）、`celery-worker`、`celery-beat`、`postgres`、`redis`、`nginx`。 |
| `docker-compose.dev.yml` / `.prod.yml` | 开发 / 生产环境覆盖配置。 |
| `deploy.sh` | 手工按不可变 SHA 镜像部署的辅助脚本；CI/CD 是首选部署路径。 |

---

## 二、`app/` 清单

```text
app/
├── route/          应用工厂、路由注册中心、生命周期管理
├── api/            HTTP 路由层（client 用户端 / backoffice 管理端 / 公共）
├── services/       业务逻辑层（client / backoffice / common / media）
├── schemas/        Pydantic 请求 / 响应模型
├── models/         SQLAlchemy ORM 模型
├── db/             数据库引擎、会话与 Base
├── core/           配置、安全、日志、Celery、异步执行器
├── common/         跨模块小工具（审计、国际化文案、发布开关、日志消费）
├── exceptions/     自定义 HTTP / 数据库异常
├── graphs/         LangGraph 面试流程状态机
├── prompts/        AI Prompt 模板集中管理
├── schedule/       定时任务与 Celery 任务定义
├── configs/        分离的 FastAPI 文档应用与 Swagger 配置
├── scripts/        应用内初始化脚本（种子管理员等）
└── utils/          通用工具函数
```

---

## 三、`app/` 逐项说明

### 3.1 入口与路由层 `app/route/`、`app/configs/`

| 路径 | 备注 |
| --- | --- |
| `app/route/__init__.py` | 暴露 `create_app`。 |
| `app/route/route.py` | `create_app()`：注册 CORS、活跃度追踪中间件、异常处理、client / backoffice 文档应用与路由；`lifespan` 负责启动/关闭 Redis checkpoint、日志消费线程、数据库引擎、线程池等资源。 |
| `app/route/router_registry.py` | 路由注册中心。`CLIENT_ROUTES` / `BACKOFFICE_ROUTES` / `COMMON_ROUTES` 用 `RouteConfig(module_path, prefix, tags)` 声明每条路由模块及其 URL 前缀；新增模块在此登记，无需改 `route.py`。 |
| `app/configs/__init__.py` | 配置包。 |
| `app/configs/docs_apps.py` | 分离文档应用工厂：`create_client_app` / `create_backoffice_app`，为两端分别挂载 OpenAPI/Swagger。 |
| `app/configs/client_swagger_config.py` | 用户端 Swagger UI 文档配置。 |
| `app/configs/backoffice_swagger_config.py` | 管理端 Swagger UI 文档配置。 |
| `app/api/__init__.py` | API 包。 |
| `app/api/docs_export.py` | 公共路由：导出 OpenAPI JSON（`/api-docs`，`COMMON_ROUTES` 中登记）。 |
| `app/api/rate_limit.py` | 基于 Redis 的请求限流工具。 |

### 3.2 用户端 API `app/api/client/`

前缀统一为 `settings.API_V1_STR`（`/api/v1`），每个模块对应 `router_registry.CLIENT_ROUTES` 中的一条。

| 路径 | 备注 |
| --- | --- |
| `app/api/client/__init__.py` | 用户端 API 包。 |
| `app/api/client/deps.py` | 用户端依赖注入：当前用户、数据库会话、鉴权等。 |
| `app/api/client/v1/__init__.py` | v1 用户端路由包。 |
| `app/api/client/v1/auth.py` | 注册、登录、验证码、找回密码、刷新 token（`/auth`）。 |
| `app/api/client/v1/demo.py` | 演示接口（`/demo`）。 |
| `app/api/client/v1/config.py` | 运行期配置：健康检查、版本发布信息、站点信息（`/config`）。 |
| `app/api/client/v1/aws.py` | 获取 S3 临时凭证（`/aws`）。 |
| `app/api/client/v1/waiting_list.py` | 候补名单申请与邮件验证（`/waiting-list`）。 |
| `app/api/client/v1/resume.py` | 简历上传、按 id 查询与列表（`/resumes`）。 |
| `app/api/client/v1/interview.py` | 面试会话：开始、答题（含 SSE 流式）、报告生成/重生成/导出 DOCX、分享、差距分析、消息列表（`/interviews`）。 |
| `app/api/client/v1/experience.py` | 面经浏览、投稿、收藏、分组（`/experiences`）。 |
| `app/api/client/v1/learning_note.py` | 学习笔记 CRUD 与 AI 总结（`/learning-notes`）。 |
| `app/api/client/v1/notebook.py` | 笔记本（文件夹）管理（`/notebooks`）。 |
| `app/api/client/v1/note_template.py` | 笔记模板（面试复盘/错题/面经/知识笔记）（`/note-templates`）。 |
| `app/api/client/v1/flashcard.py` | 闪卡复习与间隔重复（`/flashcards`）。 |
| `app/api/client/v1/weakness.py` | 薄弱项分析（`/weakness`）。 |
| `app/api/client/v1/image.py` | 图片生成任务提交与任务列表/详情/删除（`/images`）。 |
| `app/api/client/v1/announcement.py` | 公告浏览（`/announcements`）。 |
| `app/api/client/v1/feedback.py` | 用户反馈提交与查询（`/feedbacks`）。 |
| `app/api/client/v1/tracking.py` | 页面曝光/埋点上报（`/track`）。 |
| `app/api/client/v1/notification.py` | 站内通知列表、已读（`/notifications`）。 |
| `app/api/client/v1/shared.py` | 报告分享等公共访问接口（`/shared`）。 |
| `app/api/client/v1/media/__init__.py` | 媒体工具 API 包。 |
| `app/api/client/v1/media/files.py` | 媒体文件上传、列表、删除（`/media-tools`）。 |
| `app/api/client/v1/media/tasks.py` | 媒体转换/压缩/裁剪等任务提交与状态查询（`/media-tools`）。 |

### 3.3 管理端 API `app/api/backoffice/`

前缀为 `/api/v1/backoffice`，对应 `router_registry.BACKOFFICE_ROUTES`。

| 路径 | 备注 |
| --- | --- |
| `app/api/backoffice/__init__.py` | 管理端 API 包。 |
| `app/api/backoffice/deps.py` | 管理端依赖注入：管理员鉴权、角色校验、数据库会话。 |
| `app/api/backoffice/v1/__init__.py` | v1 管理端路由包。 |
| `app/api/backoffice/v1/auth.py` | 管理员登录、token（`/backoffice/auth`）。 |
| `app/api/backoffice/v1/admin.py` | 管理员账号 CRUD 与角色（`/backoffice/admins`）。 |
| `app/api/backoffice/v1/ai_provider.py` | AI 服务商配置、连通性测试、模型列表、激活（`/backoffice/ai-providers`）。 |
| `app/api/backoffice/v1/aws.py` | 管理端 S3 操作（`/backoffice/aws`）。 |
| `app/api/backoffice/v1/waiting_list.py` | 候补名单审核（`/backoffice/waiting-list`）。 |
| `app/api/backoffice/v1/users.py` | 用户管理与封禁/角色（`/backoffice/users`）。 |
| `app/api/backoffice/v1/interviews.py` | 面试记录查看与审核（`/backoffice/interviews`）。 |
| `app/api/backoffice/v1/announcement.py` | 公告发布与编辑（`/backoffice/announcements`）。 |
| `app/api/backoffice/v1/setting.py` | 系统设置读写（`/backoffice/settings`）。 |
| `app/api/backoffice/v1/feedback.py` | 反馈处理（`/backoffice/feedbacks`）。 |
| `app/api/backoffice/v1/audit_log.py` | 操作审计日志查询（`/backoffice/audit-logs`）。 |
| `app/api/backoffice/v1/analytics.py` | 统计数据与地理分布（`/backoffice/analytics`）。 |
| `app/api/backoffice/v1/experience.py` | 面经审核与运营（`/backoffice/experiences`）。 |
| `app/api/backoffice/v1/media_tasks.py` | 媒体任务后台管理与状态机（`/backoffice/media/tasks`）。 |

### 3.4 业务服务层 `app/services/`

| 路径 | 备注 |
| --- | --- |
| `app/services/__init__.py` | 服务包。 |
| `app/services/client/__init__.py` | 用户端服务包。 |
| `app/services/client/ai_service.py` | AI 调用封装：provider 选择、流式/非流式、降级容错。 |
| `app/services/client/auth.py` | 用户注册/登录/校验/密码重置的业务逻辑。 |
| `app/services/client/document_export_service.py` | 文档导出（如笔记/报告导出为文档）。 |
| `app/services/client/document_parser.py` | 简历文档解析（PDF/DOCX/TXT 抽取文本）。 |
| `app/services/client/email_templates.py` | 用户端邮件模板渲染与发送入口。 |
| `app/services/client/evaluation_service.py` | 版本化 Rubric 与结构化面试评分。 |
| `app/services/client/experience_service.py` | 面经 CRUD、收藏、分组。 |
| `app/services/client/flashcard_service.py` | 闪卡间隔重复调度与复习记录。 |
| `app/services/client/image_service.py` | 图片保存、base64 处理。 |
| `app/services/client/interview_gap_service.py` | 岗位描述与简历的差距分析。 |
| `app/services/client/interview_report_service.py` | 面试报告独立生成（LLM 调用、状态流转）。 |
| `app/services/client/interview_service.py` | 面试会话、答题、轮次推进核心逻辑。 |
| `app/services/client/learning_note_service.py` | 学习笔记 CRUD 与 AI 摘要。 |
| `app/services/client/note_interaction_service.py` | 笔记点赞/收藏等互动计数。 |
| `app/services/client/note_recommend_service.py` | 笔记推荐排序。 |
| `app/services/client/note_template.py` | 笔记模板定义与实例化。 |
| `app/services/client/notebook_service.py` | 笔记本（文件夹）管理。 |
| `app/services/client/notification_service.py` | 站内通知创建与查询。 |
| `app/services/client/redis_verification.py` | 验证码在 Redis 中的存取与校验。 |
| `app/services/client/resume_service.py` | 简历上传、解析调度与查询。 |
| `app/services/client/search_backend_service.py` | 全文搜索后端适配（笔记等检索）。 |
| `app/services/client/waiting_list.py` | 候补名单申请与验证。 |
| `app/services/client/weakness_service.py` | 薄弱项统计与生成。 |
| `app/services/backoffice/__init__.py` | 管理端服务包。 |
| `app/services/backoffice/admin.py` | 管理员账号与角色管理。 |
| `app/services/backoffice/ai_provider.py` | AI 服务商配置增删改查、测试、激活。 |
| `app/services/backoffice/auth.py` | 管理员登录与鉴权。 |
| `app/services/backoffice/waiting_list.py` | 候补名单审核逻辑。 |
| `app/services/common/__init__.py` | 通用服务包。 |
| `app/services/common/email.py` | 邮件发送统一入口（按配置路由到 SMTP/Brevo）。 |
| `app/services/common/email_smtp.py` | SMTP 发送实现。 |
| `app/services/common/email_brevo.py` | Brevo 事务邮件发送实现。 |
| `app/services/common/interview_metrics.py` | 面试链路轻量指标采集。 |
| `app/services/common/login_guard.py` | 按账号与来源 IP 的登录失败限制守卫。 |
| `app/services/common/redis.py` | Redis 客户端封装与缓存工具。 |
| `app/services/common/setting_service.py` | 系统设置读写与 Redis 缓存。 |
| `app/services/common/thread_pool.py` | 邮件等阻塞任务的线程池。 |
| `app/services/media/__init__.py` | 媒体工具服务包，导出格式配置。 |
| `app/services/media/format_config.py` | 格式别名、编码器默认值、兼容矩阵。 |
| `app/services/media/observability.py` | 媒体任务事件与指标。 |
| `app/services/media/probe.py` | FFprobe 探测媒体元信息。 |
| `app/services/media/repository.py` | 媒体文件与任务的数据访问。 |

### 3.5 数据模型与 Schema `app/models/`、`app/schemas/`、`app/db/`

| 路径 | 备注 |
| --- | --- |
| `app/models/__init__.py` | 汇总导入所有 ORM 模型，保证 `Base.metadata` 注册完整（Alembic 自动发现依赖它）。 |
| `app/models/base.py` | 抽象基类 `BaseModel`，提供 `created_at` / `updated_at` 公共时间戳字段，所有业务模型继承它。 |
| `app/models/admin.py` | 管理员账号与角色（`UserRole` 枚举）。 |
| `app/models/ai_provider.py` | AI 服务商配置表。 |
| `app/models/announcement.py` | 公告。 |
| `app/models/audit_log.py` | 操作审计日志。 |
| `app/models/experience.py` | 面经与收藏分组（`CollectionGroup` 等）。 |
| `app/models/feedback.py` | 用户反馈。 |
| `app/models/flashcard.py` | 闪卡。 |
| `app/models/image_task.py` | 图片任务。 |
| `app/models/interview.py` | 面试会话。 |
| `app/models/interview_message.py` | 面试问答消息。 |
| `app/models/learning_note.py` | 学习笔记。 |
| `app/models/media_tool.py` | 媒体文件与媒体任务。 |
| `app/models/note_interaction.py` | 笔记点赞等互动。 |
| `app/models/notebook.py` | 笔记本（文件夹）。 |
| `app/models/notification.py` | 站内通知。 |
| `app/models/page_view.py` | 页面访问与地理统计。 |
| `app/models/resume.py` | 简历与解析结果。 |
| `app/models/setting.py` | 系统设置（`SystemSetting`）。 |
| `app/models/token.py` | 令牌（刷新/验证）。 |
| `app/models/user.py` | 用户账号。 |
| `app/models/waiting_list.py` | 候补名单。 |
| `app/models/weakness_stat.py` | 薄弱项统计。 |
| `app/schemas/__init__.py` | Schema 包。 |
| `app/schemas/base.py` | 通用基础 Schema。 |
| `app/schemas/paginator.py` | 分页参数与结果。 |
| `app/schemas/response.py` | 统一响应包装 `ApiResponse`。 |
| `app/schemas/waiting_list.py` | 候补名单公共 Schema。 |
| `app/schemas/client/__init__.py` | 用户端 Schema 包。 |
| `app/schemas/client/auth.py` | 用户端认证请求/响应。 |
| `app/schemas/client/evaluation.py` | 评分与 Rubric Schema。 |
| `app/schemas/client/experience.py` | 面经 Schema。 |
| `app/schemas/client/image.py` | 图片 Schema。 |
| `app/schemas/client/interview.py` | 面试会话与答题 Schema。 |
| `app/schemas/client/learning_note.py` | 学习笔记 Schema。 |
| `app/schemas/client/parsed_resume.py` | 简历解析结果 Schema。 |
| `app/schemas/client/resume.py` | 简历上传 Schema。 |
| `app/schemas/client/user.py` | 用户信息 Schema。 |
| `app/schemas/backoffice/__init__.py` | 管理端 Schema 包。 |
| `app/schemas/backoffice/admin.py` | 管理员 Schema。 |
| `app/schemas/backoffice/ai_provider.py` | AI 服务商 Schema。 |
| `app/schemas/backoffice/auth.py` | 管理员认证 Schema。 |
| `app/schemas/backoffice/waiting_list.py` | 候补审核 Schema。 |
| `app/db/__init__.py` | 数据库包。 |
| `app/db/base.py` | 异步引擎工厂、session 工厂、`close_db_engine`。 |
| `app/db/models.py` | 旧版 `declarative_base()` 兼容入口（当前以 `app/db/base.py` 定义 `Base` 为准）。 |
| `app/db/session.py` | `get_db` 依赖与 `transaction` 上下文管理器。 |

### 3.6 基础设施 `app/core/`、`app/common/`、`app/exceptions/`

| 路径 | 备注 |
| --- | --- |
| `app/core/__init__.py` | 核心包。 |
| `app/core/config.py` | `Settings`（pydantic-settings）：环境、数据库、Redis、邮件、AI、鉴权密钥；生产环境校验弱密钥并拒绝启动。 |
| `app/core/security.py` | JWT 生成/校验、密码哈希。 |
| `app/core/log_config.py` | 日志初始化、JSON 格式、主/子进程判定、关闭。 |
| `app/core/celery_app.py` | Celery 应用与 `beat_schedule` 定时任务声明。 |
| `app/core/async_runner.py` | Celery worker 进程内的协程执行器（统一事件循环，避免每任务新建循环导致的失败）。 |
| `app/common/__init__.py` | 公共包。 |
| `app/common/audit.py` | 审计日志写入 `log_audit`。 |
| `app/common/language.py` | 错误文案国际化字典与 `get_message`。 |
| `app/common/log_consumer.py` | 日志消费线程：`consume_logs_forever` 从 Redis 队列 `app:logs` 读取日志并写入当日日志文件（仅主进程启动）。 |
| `app/common/release.py` | 版本与发布配置（版本号、强制升级、维护开关）。 |
| `app/exceptions/db_exceptions.py` | 数据库异常装饰器（如外键冲突）。 |
| `app/exceptions/http_exceptions.py` | 自定义 HTTP 异常 `APIException`（由 `route.py` 的异常处理器统一转为 `ApiResponse`）。 |
| `app/utils/__init__.py` | 工具包。 |
| `app/utils/counters.py` | 计数列原子自增/自减。 |
| `app/utils/file_names.py` | 安全文件命名。 |
| `app/utils/request.py` | 请求相关工具（提取 IP 等）。 |
| `app/utils/utils.py` | 杂项工具（JSON、上传解包等）。 |

### 3.7 AI 流程 `app/graphs/`、`app/prompts/`

| 路径 | 备注 |
| --- | --- |
| `app/graphs/__init__.py` | 图包。 |
| `app/graphs/interview_graph.py` | LangGraph 面试状态机：`load_context → evaluate → determine_next_step → persist_interview_turn`，流式经 `asyncio.Queue` 推 SSE。 |
| `app/graphs/checkpoint.py` | 基于 Redis 的 LangGraph checkpoint 生命周期。 |
| `app/graphs/nodes/__init__.py` | 节点包。 |
| `app/graphs/nodes/interview_nodes.py` | 四个节点的具体实现（评分、推进、落库）。 |
| `app/prompts/__init__.py` | 统一导出 Prompt。 |
| `app/prompts/interview.py` | 面试相关 Prompt（简历解析、分析、提问、评分等）。 |
| `app/prompts/learning_note.py` | 学习笔记 AI Prompt（摘要、要点等）。 |

### 3.8 后台任务 `app/schedule/`、初始化脚本 `app/scripts/`

| 路径 | 备注 |
| --- | --- |
| `app/schedule/__init__.py` | 调度包。 |
| `app/schedule/schedule.py` | APScheduler 版调度器（单进程启动路径，`main.py` 中默认注释掉）。 |
| `app/schedule/celery_job.py` | Celery + Beat 版调度器初始化（生产推荐路径）。 |
| `app/schedule/job.py` | 调度任务注册辅助。 |
| `app/schedule/jobs/__init__.py` | 任务包。 |
| `app/schedule/jobs/demo.py` | 示例 Celery 任务。 |
| `app/schedule/jobs/email_tasks.py` | 邮件发送异步任务。 |
| `app/schedule/jobs/image_task.py` | 图片任务处理。 |
| `app/schedule/jobs/media_tasks.py` | 媒体转换/压缩/裁剪等 FFmpeg 后台任务。 |
| `app/schedule/jobs/media_cleanup.py` | 媒体存储清理定时任务（Beat 每天 03:40）。 |
| `app/schedule/jobs/notification_tasks.py` | 通知创建异步任务。 |
| `app/schedule/jobs/report_tasks.py` | 面试报告后台生成任务。 |
| `app/schedule/jobs/resume_tasks.py` | 简历解析异步任务。 |
| `app/scripts/__init__.py` | 脚本包。 |
| `app/scripts/seed_admin.py` | 初始化默认管理员账号（容器内 `python -m app.scripts.seed_admin`）。 |

---

## 四、`migrations/` 迁移目录

| 路径 | 备注 |
| --- | --- |
| `migrations/README` | Alembic 自动生成的说明。 |
| `migrations/env.py` | 迁移环境：从 settings 读取数据库 URL、导入 `Base.metadata`。 |
| `migrations/script.py.mako` | 新迁移脚本模板。 |
| `migrations/create_experiences_tables.sql` | 手工补建面经相关表。 |
| `migrations/create_image_tasks.sql` | 手工补建图片任务表。 |
| `migrations/versions/*.py` | 逐个迁移脚本：初始化、简历/面试、候补、通知、笔记、笔记本、搜索、页面访问、媒体工具箱、AI 服务商、计数列规范化等。按文件名中的 revision id 排序应用。 |

---

## 五、`scripts/` 运维与评测脚本

| 路径 | 备注 |
| --- | --- |
| `scripts/deploy.sh` | 按不可变 SHA 镜像手工部署。 |
| `scripts/rollback.sh` | 回滚到上一版本。 |
| `scripts/backup.sh` | 数据库 / 资源备份。 |
| `scripts/create_first_admin.py` | 创建首个超级管理员。 |
| `scripts/seed_settings.py` | 灌入系统设置默认值。 |
| `scripts/load_seed_users.py` | 压测用户种子（批量建带已完成简历的用户）。 |
| `scripts/k6_smoke.js` | k6 冒烟/负载脚本。 |
| `scripts/load_report.py` | 负载测试报告汇总。 |
| `scripts/mock_llm_server.py` | 本地模拟 OpenAI 兼容服务，离线开发/测试用。 |
| `scripts/benchmark_gate.py` | 基准门禁（对比阈值）。 |
| `scripts/eval_gate.py` | 评测门禁（综合）。 |
| `scripts/eval_parse_success.py` | 简历解析成功率评测。 |
| `scripts/eval_resume_accuracy.py` | 简历解析准确率评测。 |
| `scripts/dataset_gen_synthetic.py` | 合成评测数据集生成（固定随机种子）。 |
| `scripts/dataset_replay.py` | 数据集回放。 |
| `scripts/dataset_reliability_replay.py` | 可靠性（模型降级/幂等）回放。 |
| `scripts/dataset_validate.py` | 数据集结构校验。 |
| `scripts/check_migration_state.py` | 迁移门禁：断言「从零跑完迁移」后表结构与模型一致。 |

---

## 六、`tests/` 测试目录

`pytest.ini` 定义四个 marker：`unit`（纯逻辑）、`integration`（依赖 DB/Redis）、`evaluation`（数据集回放）、`load`（负载，默认不作门禁）。

| 路径 | 备注 |
| --- | --- |
| `tests/conftest.py` | 公共夹具（DB / Redis / 异步上下文）。 |
| `tests/test_document_export_service.py` | 文档导出服务。 |
| `tests/test_evaluation_service.py` | 评分 Rubric 服务。 |
| `tests/test_interview_*.py` | 面试流程、答题锁、checkpoint、并发、差距分析、指标、报告、问题归一化。 |
| `tests/test_learning_note_service.py` | 学习笔记服务。 |
| `tests/test_login_guard.py` | 登录失败守卫。 |
| `tests/test_media_*.py` | 媒体格式、可观测性、存储守卫、任务状态机与生命周期。 |
| `tests/test_resume_*.py` | 简历异步任务与解析加固。 |
| `tests/test_admin_role_guard.py` | 管理端角色校验。 |
| `tests/test_ai_config.py` | AI 服务商配置。 |
| `tests/test_async_notification_and_search.py` | 通知与搜索异步。 |
| `tests/test_async_password_work.py` | 异步重置密码。 |
| `tests/test_async_runner.py` | 协程执行器。 |
| `tests/test_backoffice_media_tasks.py` | 管理端媒体任务。 |
| `tests/test_config_secret_key.py` | 生产弱密钥拒启。 |
| `tests/test_dataset_fallback_replay.py` / `test_dataset_sse_replay.py` | 数据集回放用例。 |
| `tests/test_file_names.py` | 文件命名。 |
| `tests/test_example.py` | 示例用例。 |

---

## 七、`evaluation/` 评测资产

| 路径 | 备注 |
| --- | --- |
| `evaluation/thresholds.json` | 评测阈值。 |
| `evaluation/benchmark_thresholds.json` | 基准门禁阈值。 |
| `evaluation/interview_eval_cases.json` | 面试评测用例。 |
| `evaluation/datasets/README.md` | 数据集卡（来源、许可、版本）。 |
| `evaluation/datasets/manifest.json` | 数据集清单。 |
| `evaluation/datasets/schemas/dataset_schemas.json` | 数据集结构定义。 |
| `evaluation/datasets/resume_parse/` | 简历解析评测：`gold.jsonl`、`assessment_pairs.jsonl`、`manifest.csv`、`samples/`。 |
| `evaluation/datasets/interview_workflow/` | 面试编排与中断恢复：`sessions.jsonl`、`interruption_cases.jsonl`。 |
| `evaluation/datasets/async_sse/` | 长任务异步/SSE：`workload_manifest.jsonl`、`expected_events.jsonl`。 |
| `evaluation/datasets/model_fallback_idempotency/` | 模型降级与幂等：`fallback_cases.jsonl`、`duplicate_cases.jsonl`。 |
| `evaluation/datasets/engineering_checks/` | 工程回归索引：`regression_manifest.jsonl`。 |
| `evaluation/datasets/reports/` | 历史回放报告（validation / replay / load / reliability）。 |

---

## 八、其他资源目录

| 路径 | 备注 |
| --- | --- |
| `resources/emails/auth/registration_verification.html` | 注册验证邮件。 |
| `resources/emails/auth/password_reset.html` | 找回密码邮件。 |
| `resources/emails/auth/welcome.html` | 欢迎邮件。 |
| `resources/emails/auth/waiting_list_verification.html` | 候补名单验证邮件。 |
| `resources/emails/auth/waiting_list_admin_notification.html` | 候补名单管理员通知邮件。 |
| `nginx/Dockerfile` | Nginx 镜像构建。 |
| `nginx/nginx.conf` | 主配置。 |
| `nginx/default.conf` | 容器内站点（8080，反代 API 与静态资源、健康检查）。 |
| `nginx/prepwise.conf` | 宿主机 `/etc/nginx/sites-available` 站点模板。 |
| `uploads/avatars/.gitkeep` | 头像上传目录。 |
| `uploads/resumes/.gitkeep` | 简历上传目录。 |
| `.github/workflows/quick-check.yml` | PR 快速检查（仅对改动的 `.py` / requirements / Dockerfile 做语法与 flake8 断言）；目前仅存在于后端目录，仓库根目录无同名工作流。 |
| `.github/workflows/preview-deploy.yml` | 预览环境构建部署（同上，位于后端目录）。 |
| `.github/workflows/production-deploy.yml` | 生产环境构建部署（同上，位于后端目录）。 |

---

## 九、新增功能时该改哪里（速查）

1. **新接口**：在 `app/api/{client,backoffice}/v1/` 加路由模块 → 在 `app/route/router_registry.py` 对应列表登记 `RouteConfig`。
2. **新业务逻辑**：写在 `app/services/{client,backoffice}/`，保持路由层只做参数校验与编排。
3. **新请求/响应结构**：放到 `app/schemas/{client,backoffice}/`，通用结构放 `app/schemas/`。
4. **新表/列**：在 `app/models/` 建/改模型 → `alembic revision --autogenerate` 生成迁移 → 跑 `scripts/check_migration_state.py` 校验。
5. **新后台任务**：任务写在 `app/schedule/jobs/`，定时表在 `app/core/celery_app.py` 的 `beat_schedule`。
6. **新 AI 提示词**：统一放 `app/prompts/`。
7. **新配置项**：加到 `app/core/config.py` 的 `Settings`，同步更新 `.env.example`。
