# Sentinel · 企业 RBAC 权限管理平台 · v1.5

面向小团队后台的权限管理底座，以组织、成员和岗位角色为中心，贯穿接口授权、数据范围、成员交接与审计排查。客户台账用于验证权限在真实业务请求中生效，也适合后端与实施岗的项目展示和技术面试。

v1.5 将管理流程进一步落到功能：工作台真实访问统计与治理入口、成员状态 / 角色筛选、配置版本保护、角色与成员变更复核、精确到具体操作的结构管理范围守卫，以及只读环境检查。[本轮功能与验收](docs/enterprise-v1.5.md) · [交接说明](docs/handover.md)。

沿用 [v1.1](docs/polish-v1.1.md) 至 [v1.4](docs/final-v1.4.md) 的校验、草稿保护、筛选恢复、记录级操作提示与按需加载。前后端版本现为 **1.5.0**；成员更新新增必填 `revision`，升级时需同步更新客户端。数据库结构未变。本项目经过本地验证，尚未完成生产部署验收。

**后端**：FastAPI / SQLAlchemy 2 / MySQL 8.0 / Redis / Casbin / Pydantic 2 / Alembic / Loguru。  
**前端**：Vue 3 / TypeScript / Element Plus / Pinia / Vue Router / Vite。  
**交付范围**：源码、迁移、虚构种子数据、自动化测试、Docker Compose、CI 配置、权限设计与面试材料。当前属于经过本地验证的项目首版，不代表已经在真实企业投产。

## 项目展示

[进入公开权限工作台](https://sentinel-rbac-demo.pages.dev/) · [个人作品集项目页](https://tiandike-project-demos.pages.dev/portfolio/experience/access.html)。选择管理员、负责人、专员或审计员后点击登录，无需注册平台账号。

2026-12-07完成公网27次接口验收及匿名浏览器检查，包含角色保存、客户修改、导出、审计、刷新登录和跨访客隔离。管理员初始可见24家合成客户，专员仅4家；访客拥有独立空间，数据24小时重置，访问链接未设置到期日期。手机尺寸检查已通过，实体手机与各地网络仍需实际访问反馈。

![公网工作台](docs/online-overview.jpg)

![公网角色授权](docs/online-roles.jpg)

![公网专员客户范围](docs/online-staff.jpg)

![公开站点手机尺寸检查](docs/online-mobile.jpg)

## 在线部署适配

见 [公开演示适配](online-demo/README.md)。公开版保留原生 FastAPI/Casbin/SQLAlchemy 鉴权，用 Cloudflare SQLite Durable Object 持久化每位访客的数据库与会话，Vercel Python Function 执行原生请求。该运行方式与下方 MySQL/Redis 完整环境分别说明；均不代表真实企业投产。

## 已实现的完整场景

| 模块 | 功能 |
| --- | --- |
| 认证与会话 | Argon2 密码哈希、短期 JWT、HttpOnly 刷新 Cookie、原子轮换、重放检测、注销、改密与停用后会话失效、登录限流 |
| 用户管理 | 搜索、分页、创建、编辑、停用、多角色分配、保护管理员与自身账号 |
| 角色授权 | 角色创建、权限模块勾选、五种数据范围、版本冲突检测、变更后续请求立即使用新策略 |
| 组织架构 | 部门树、新建、改名、调整上级、循环检查、关联数据删除保护 |
| 接口鉴权 | 20 个业务权限，权限标识对应实际路径和 HTTP 方法，默认拒绝 |
| 数据权限 | 全部 / 本部门 / 部门及下级 / 仅本人 / 自定义部门；租户条件始终参与 SQL |
| 客户台账 | 查询、详情、创建、修改、删除、CSV 导出；分页总数与导出也受数据范围控制 |
| 安全审计 | 请求编号、操作人、方法、路径、结果、耗时、来源；日志不记录密码、令牌和请求体 |
| 鉴权验证 | 使用当前身份真实执行 Casbin 与记录级 SQL 检查，不执行模拟的写入操作 |
| 管理界面 | 按权限显示菜单与按钮、403 页面、空状态、错误重试、加载态、移动导航 |

## 启动完整 MySQL + Redis 环境

需要 Docker Engine / Docker Desktop 和 **Docker Compose v2**，首次构建需要联网。

在项目根目录执行：

```powershell
python scripts/init_env.py
docker compose --profile demo up --build -d
```

访问 [管理界面](http://localhost:8080)、[Swagger](http://localhost:8080/docs)、[服务就绪状态](http://localhost:8080/ready)。演示密码统一为 `Sentinel@2026`，登录后可以从右上角退出并切换账号。

| 账号 | 身份 | 数据范围 | 初始可见客户 |
| --- | --- | --- | --- |
| `admin` | 超级管理员 | 当前企业全部 | 24 |
| `manager` | 业务负责人 | 华东业务中心及下级 | 16 |
| `staff` | 业务专员 | 仅本人 | 4 |
| `dept` | 部门维护员 | 华东业务中心直属 | 8 |
| `collaborator` | 跨部门协作 | 上海业务组、产品研发中心 | 12 |
| `auditor` | 审计观察员 | 全部，只读 | 24 |
| `tenant2` | 独立隔离租户 | 另一个企业 | 1 |

以上为新数据库的虚构样例。`hangzhou`、`product` 是另外两个业务专员账号。种子脚本只允许非生产环境，且对已有企业数据整批跳过，不会重置已有用户。

停止容器并保留数据：`docker compose down`。**不要使用 `down -v`，除非确定要删除本项目全部数据库卷。**

## 不依赖 Docker 的本地开发

Python 3.12、Node.js 22.12+。以下使用明确的 SQLite + 内存会话开发模式，仅用于单进程调试。也可按 `backend/.env.example` 接入自己的 MySQL 和 Redis。

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r backend/requirements-dev.lock
.venv\Scripts\python scripts/init_local.py
cd backend
..\.venv\Scripts\python -m alembic upgrade head
..\.venv\Scripts\python -m app.seed
..\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

另一个终端：

```powershell
cd frontend
npm ci
npm run dev
```

访问 [本地界面](http://127.0.0.1:5173)。`.env` 以 `backend` 为工作目录读取；Vite 将 `/api` 代理给 `127.0.0.1:8000`。Windows 已安装依赖后，可分别运行 `scripts/dev.ps1 api` 和 `scripts/dev.ps1 web`。

本次电脑上的预览连接的是 **隔离 MySQL 8.0.41 + 内存会话**，MySQL 数据位于临时测试目录，端口 `3308`，账号密钥在忽略跟踪的 `backend/.env` 内。它用于本次联调，不作为长期部署。需要独立重现时，优先使用上面的 Compose 启动方式；也可另建目录使用 `init_local.py`。

## 五分钟演示顺序

1. `admin` 查看用户、角色、20 项接口权限和客户台账。
2. 切换 `staff`：菜单收敛，客户只有 4 条，没有导出、删除按钮。
3. 打开“鉴权验证”，检查 `customers.detail`：客户 ID `1` 不可见，ID `2` 可见。
4. 仍用 ID `2` 检查 `customers.delete`：接口授权被拒绝，即使这条数据属于本人。
5. 使用 `manager` 查看 16 条部门及下级数据，并导出 CSV。
6. `admin` 编辑“业务负责人”角色，移除导出权限；原账号的后续接口请求立即返回 403，前端“刷新授权”后同步按钮。
7. `admin` 在审计页检索对应操作与请求编号。
8. 使用 `tenant2`：只能看到另一个企业的 1 条数据，不能通过猜 ID 读取第一个企业。

## 自动化验证

```powershell
cd backend
..\.venv\Scripts\python -m pytest
cd ../frontend
npm test
npm run build
```

默认测试使用临时 SQLite 与内存会话，Redis 分支使用 fakeredis + Lua 执行器。接入独立测试服务：

```powershell
$env:TEST_DATABASE_URL='mysql+pymysql://user:password@127.0.0.1:3306/sentinel_test?charset=utf8mb4'
$env:TEST_REDIS_URL='redis://127.0.0.1:6379/15'
```

**测试会清空 `sentinel_test` 和 Redis DB 15，必须使用专用测试实例。** 代码拒绝在其他 MySQL 库名或 Redis DB 上运行破坏性夹具。CI 配置已提供，但本地创建 CI 文件不等于已在 GitHub 运行成功。

迁移：`alembic upgrade head`；新增变更：`alembic revision --autogenerate -m "description"` 后审查生成的 DDL。测试包括 upgrade → 与 ORM 比较 → downgrade → upgrade 的完整往返。

## 设计与项目边界

- [权限模型、表结构、SQL 与安全取舍](docs/architecture.md)
- [接口约定与集成方法](docs/api.md)
- [部署与实施操作](docs/deployment.md)
- [面试讲解、常见追问、可写进简历的事实](docs/interview.md)
- [实际验证记录与尚未验证的内容](docs/verification.md)

数据范围依赖业务查询显式使用统一的 `scope_clause`，不是任意 SQL 自动隔离的数据库 RLS。日志落库与业务写入是分开的事务；严肃合规环境应进一步采用事务 Outbox、集中审计存储与保留策略。项目未包含 SSO、MFA、字段脱敏、审批授权和高可用容灾。

## 源码索引

```text
backend/app/authorization.py    Casbin、数据范围、授权委派边界
backend/app/security.py         JWT、密码与会话验证
backend/app/cache.py            Redis 原子轮换、限流、显式开发替代
backend/app/routes_*.py         管理、业务、认证接口
backend/app/models.py           数据模型与索引
backend/alembic/                可往返的显式数据库迁移
backend/tests/                  正常链路、越权与并发场景
frontend/src/stores/auth.ts     Pinia 身份与界面权限
frontend/src/api.ts             API 错误处理、令牌内存存储、刷新互斥
frontend/src/views/             可操作的管理页面
compose.yml                    MySQL、Redis、迁移、API、Nginx
.github/workflows/ci.yml        真实 MySQL + Redis 的 CI 配置
```
