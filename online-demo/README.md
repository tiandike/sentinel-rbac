# Sentinel 公开演示适配

[打开真实后台演示](https://sentinel-rbac-demo.pages.dev/) · [作品集项目页](https://tiandike-project-demos.pages.dev/portfolio/experience/access.html)。2026-12-07公网27次接口验收与匿名浏览器检查通过，含390像素视口；检查证据见仓库 `docs/public-acceptance.json`。

本目录将现有 Vue 界面和原生 FastAPI/Casbin/SQLAlchemy 后端用于求职演示。接口鉴权、数据范围、租户隔离、乐观锁、审计和刷新令牌校验仍由原后端执行。

## 数据与架构

- Cloudflare Pages 提供前端，通过 Service Binding 调用独立 Worker；浏览器只访问同一个 Pages 域名。
- 每位访客的签名 HttpOnly Cookie 对应独立 SQLite Durable Object。该对象串行处理请求，保存合成数据库快照与原后端会话状态，持久化完成后才返回操作结果。
- Vercel Python Function 是带内部密钥的计算网关：进程锁内恢复快照、运行原生 API、等待审计完成，再返回更新后的快照。临时文件不作为持久存储。
- 数据和缓存快照只在云端服务之间传递，不返回浏览器。直接访问网关不能绕过内部密钥；未持有当前访客的原生会话也不能复用其他空间的访问令牌。
- 每轮演示 24 小时后清理，也可点击“重新开始演示”换到初始空间。**重置的是演示数据，公开访问链接没有设置到期时间。**
- 账号为 `admin`、`manager`、`staff`、`auditor`，仅含合成数据；登录页选择身份后自动填写演示密码。禁止录入真实客户、公司账号或敏感资料。

公开版使用 SQLite 快照与 Durable Object 会话持久化，不代表 MySQL/Redis 生产部署。原项目的 MySQL/Redis 配置和生产校验保持不变。冷启动或免费服务限额可能导致短暂等待；这不是生产 SLA 或真实商用上线证明。

## 构建与部署

1. 前端设置 `VITE_PUBLIC_DEMO=true`、`VITE_SHOW_DEMO=true` 后执行 `npm run build`。
2. 在项目根执行 `node online-demo/prepare.mjs`，生成忽略版本控制的 `.local/vercel-source`、密钥文件和 `online-demo/site`。
3. Vercel 后端项目配置加密环境变量 `JWT_SECRET`、`DEMO_GATEWAY_KEY`、`CORS_ORIGINS=["https://sentinel-rbac-demo.pages.dev"]`；从 `.local/vercel-source` 发布 FastAPI 应用。生成的 `vercel.json` 显式设置 `framework: "fastapi"`，避免预建项目的 Other 设置把入口误识别为静态站。不要把密钥或 `.local` 目录提交到仓库。
4. Worker 设置同一 `DEMO_GATEWAY_KEY` 和独立 `WORKSPACE_KEY` 为秘密，核对 `GATEWAY_URL` 后用 Wrangler 发布 `online-demo/wrangler.jsonc`。
5. 使用 `online-demo/pages/wrangler.jsonc` 将 `online-demo/site` 发布到 Pages 项目 `sentinel-rbac-demo`。
6. 匿名验收真实登录、管理员 24 家/专员 4 家客户、专员导出返回 403、角色保存、审计、刷新恢复、第二访客隔离和手机布局。验收通过后才能在作品集标记为可在线运行。

`run-local.mjs` 用于完整本地演示检查。先安装 Wrangler，将 `WRANGLER_CLI` 环境变量设为其 `bin/wrangler.js` 的绝对路径；分别运行 `node online-demo/run-local.mjs gateway` 和 `node online-demo/run-local.mjs worker`，再打开 `http://127.0.0.1:8790`。本地临时配置、密钥和存储文件均在忽略版本控制的 `.local` 目录中。

## 适配回归

```powershell
.\.venv\Scripts\python.exe online-demo/test_gateway.py
```

覆盖私有网关保护、原生 RBAC、恢复后的刷新会话、跨访客令牌拒绝和数据库修改隔离。原有后端、前端测试继续独立运行。
