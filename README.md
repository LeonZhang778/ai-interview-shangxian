<p align="center">
  <img src="ai-interview-frontend/public/site-logo.png" alt="智面 AI-Interview" width="112" />
</p>

<h1 align="center">AI-Interview · 智面</h1>

<p align="center">
  面向求职者的 AI 面试与成长平台：从简历解析、岗位面试，到反馈复盘与持续练习。
</p>

<p align="center">
  <a href="https://github.com/LeonZhang778/ai-interview-shangxian/actions/workflows/main.yml"><img src="https://img.shields.io/github/actions/workflow/status/LeonZhang778/ai-interview-shangxian/main.yml?branch=main&label=deploy" alt="Deploy workflow" /></a>
  <a href="https://github.com/LeonZhang778/ai-interview-shangxian/stargazers"><img src="https://img.shields.io/github/stars/LeonZhang778/ai-interview-shangxian?style=flat&label=stars" alt="GitHub stars" /></a>
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white" alt="Python 3.12" />
  <img src="https://img.shields.io/badge/Vue-3-42B883?logo=vuedotjs&logoColor=white" alt="Vue 3" />
  <img src="https://img.shields.io/badge/FastAPI-async-009688?logo=fastapi&logoColor=white" alt="FastAPI" />
</p>

<p align="center">
  <a href="https://zhangzhengqiang.xyz/">在线体验</a> ·
  <a href="#功能预览">功能预览</a> ·
  <a href="#本地开发">本地开发</a> ·
  <a href="#架构与目录">架构与目录</a> ·
  <a href="#测试与发布">测试与发布</a> ·
  <a href="README-en.md">English</a>
</p>

<p align="center">
  <img src="readme-assets/interview-flow.svg" alt="从简历解析到多轮面试、评估报告与学习复盘" width="820" />
</p>

## 功能预览

上传简历，填写目标岗位和职位描述，先看简历与岗位要求的差距，再选择文字或实时语音面试。面试结束后，可以从报告中挑出薄弱项，针对性练习，再对比不同轮次的表现。

| 简历上传 | 面试报告 |
| :---: | :---: |
| ![上传简历并准备面试](ai-interview-frontend/public/screenshots/shot-upload.png) | ![查看面试评估与反馈](ai-interview-frontend/public/screenshots/shot-report.png) |

- **文字面试**：流式显示面试官的提问与反馈，围绕简历经历和岗位要求展开多轮问答。
- **实时语音面试**：全屏人像配实时字幕。面试官可以根据回答追问或换题，你也可以打断、反问、静音或暂停。面试官结束面试时，客户端会等告别语音播放完再自动挂断。录音可选择保存到本地。
- **复盘与交流**：查看和分享评估报告，用闪卡、错题和笔记巩固薄弱项，也可以浏览、收藏或发布面经。
- **生图与媒体工具**：按提示词生成图片、查看历史任务并下载结果。音视频转换、压缩、裁剪、合并和音轨提取等耗时操作由后台任务处理。
- **运营管理**：配置模型与语音服务、实时试音，管理用户、面试、公告、反馈和任务，查看访问统计及审计记录。

## 本地开发

下面的命令使用 Bash，从仓库根目录开始。准备 Node.js 20、npm、Docker 和支持 `!override` 的 Docker Compose（2.24.4 或更高版本）。开发配置中的 API 容器使用宿主机网络，使用 Docker Desktop 时请先启用 **Host networking**。

### 1. 准备后端配置

```bash
cd ai-interview-backend
test -f .env || cp .env.example .env
```

编辑本地 `.env`，字段说明见[配置模板](ai-interview-backend/.env.example)。本地开发和生产环境应使用不同的凭据。

| 用途 | 配置 |
| --- | --- |
| 运行环境 | `ENV=development`、`API_PORT=8006` |
| 数据库与缓存 | 设置 `POSTGRES_USER`、`POSTGRES_PASSWORD`、`POSTGRES_DB`、`REDIS_PASSWORD`；宿主机端口使用 `POSTGRES_PORT=5434`、`REDIS_PORT=6379` |
| 应用签名 | 为 `SECRET_KEY` 生成独立的强随机值 |
| 模型服务 | 按服务商配置 `AI_BASE_URL`、`AI_API_KEY` 和 `AI_MODEL`；使用 Pollinations 生图时配置 `POLLINATIONS_API_KEY` |

### 2. 启动 API 和后台任务

[基础配置](ai-interview-backend/docker-compose.yml)和[开发配置](ai-interview-backend/docker-compose.dev.yml)都发布了 PostgreSQL 的 `5434` 端口。为避免重复绑定，并让数据库和 Redis 只监听本机，在当前后端目录新建 `.env.ports.yml`：

```yaml
services:
  postgres:
    ports: !override ["127.0.0.1:5434:5432"]
  redis:
    ports: !override ["127.0.0.1:6379:6379"]
  celery-beat:
    environment:
      POSTGRES_PORT: "5432"
```

在同一个终端运行下面的命令。`dev` 是当前 Bash 会话的快捷函数；重新打开终端后需要在后端目录重新定义。

```bash
dev() {
  docker compose -f docker-compose.yml -f docker-compose.dev.yml -f .env.ports.yml "$@"
}

dev config --quiet &&
  dev up -d --build postgres redis app &&
  dev exec -T app alembic upgrade head &&
  dev exec -T app python scripts/seed_settings.py &&
  dev up -d --build celery-worker celery-beat
```

用 `dev ps` 查看状态，必要时运行 `dev logs --tail=100 app` 排查启动问题。停止服务用 `dev down`，默认保留数据卷。

### 3. 启动两个前端

从仓库根目录分别打开终端。只体验面试时，可以只启动用户端。

```bash
# 终端一：用户端
cd ai-interview-frontend && npm ci && npm run dev
```

```bash
# 终端二：管理端
cd ai-interview-admin && npm ci && npm run dev
```

| 本地入口 | 地址 |
| --- | --- |
| 用户端 | <http://localhost:3000/> |
| 管理端 | <http://localhost:3001/admin/> |
| API 健康检查 | <http://localhost:8006/api/v1/config/health> |
| 用户端接口文档 | <http://localhost:8006/client/docs> |
| 管理端接口文档 | <http://localhost:8006/backoffice/docs> |

两个 Vite 服务默认把 `/api`（含 WebSocket）和 `/uploads` 代理到 `127.0.0.1:8006`。如果调整了 API 端口，请在启动 Vite 前同步设置 `AI_INTERVIEW_DEV_API_PORT`。

- **实时语音**：需要在管理端启用可用的实时语音服务。在 `localhost` 或 HTTPS 页面中允许麦克风访问；可先在管理端试音，再进入面试。
- **管理端登录**：使用已授权的管理员账号。`seed_settings.py` 只补齐缺失的系统设置，不创建账号。当前[首个管理员初始化脚本](ai-interview-backend/scripts/create_first_admin.py)仍依赖旧的 `app.db.base` 模块，新建环境暂不能直接用该脚本开通管理员。

## 架构与目录

```mermaid
flowchart LR
    web[用户端 Vue 3] -->|HTTP / WebSocket| api[FastAPI]
    admin[管理端 Vue 3] --> api
    api --> db[(PostgreSQL 16)]
    api --> model[模型与语音服务]
    api --> redis[(Redis Stack)]
    beat[Celery Beat] -->|投递定时任务| redis
    redis -->|任务队列| worker[Celery Worker]
    worker --> db
    worker --> media[FFmpeg / FFprobe]
```

- [用户端](ai-interview-frontend/)和[管理端](ai-interview-admin/)是两个独立的 Vue 3 应用，使用 Vite、Vue Router 和 Pinia。
- [后端](ai-interview-backend/)使用 Python、FastAPI、SQLAlchemy 2、asyncpg 和 Alembic。[路由注册表](ai-interview-backend/app/api/router_registry.py)组织 `/api/v1` 下的接口，管理接口使用 `/api/v1/backoffice` 前缀。业务实现见 [app/modules](ai-interview-backend/app/modules/)，数据库等基础设施见 [app/infrastructure](ai-interview-backend/app/infrastructure/)。
- Redis Stack 同时支持面试状态和 Celery 队列。LangGraph 的 Redis 检查点依赖 RedisJSON 和 RediSearch，不能直接换成缺少这些模块的 Redis 实例。

## 测试与发布

### 本地验证

在仓库根目录运行两端的单元测试。构建时分别进入两个前端目录，执行 `npm ci` 和 `npm run build`。用户端另有 Playwright 端到端测试（`npm test`），需要可访问的应用环境。

```bash
node --test ai-interview-frontend/unit-tests/*.test.js ai-interview-admin/tests/*.test.js
```

后端测试需安装项目依赖、Ruff 和 pytest，并配置**独立的测试数据库与 Redis Stack**。迁移检查使用空的测试库，不要连接生产环境。

```bash
cd ai-interview-backend
ruff check app tests scripts
python -m pytest tests -q
python -m alembic upgrade head
python -m alembic check
```

### 生产发布

**推送到 `main` 会触发 [Deploy 工作流](.github/workflows/main.yml)，只改文档也会触发。** 如只需预览或评审，先推送到独立分支。

1. GitHub Actions 检查部署配置，运行后端静态检查、测试和空库迁移检查，再构建并测试用户端与管理端。
2. 两端静态资源随后端一起打入以提交 SHA 标记的镜像，推送至 ACR。无需手动上传 `dist`。
3. 服务器从同一镜像[提取静态资源](ai-interview-backend/scripts/release-static.sh)，备份数据，检查 API 就绪状态，执行数据库迁移并补齐系统设置，然后更新 Worker、Beat 和 Nginx。
4. 工作流核对静态资源和服务健康状态。上线后可复查 `/`、`/admin/`、`/api/v1/config/health` 和 `/api/v1/config/release`。迁移失败时应先核对数据库状态和备份，不能假设切回旧镜像就能恢复数据。

部署凭据只放在 GitHub Actions Secrets 或服务器受限配置中。不要提交 `.env`、密钥、简历、录音或日志。部署时应限制上传文件、报告和备份的访问权限，并设置保留期限。

## 许可

项目代码采用 [MIT 许可证](LICENSE)。前端第三方素材的授权信息见[素材许可说明](ai-interview-frontend/public/ASSET-LICENSES.txt)。
