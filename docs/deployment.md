# 部署与实施操作

## 开发演示

标准部署使用 `compose.yml` 的 MySQL 8.0、Redis 7.4、迁移任务、FastAPI 和 Nginx。MySQL 与 Redis 均不发布宿主机端口；API 只在容器网络内访问；网页默认仅监听宿主机 `127.0.0.1:8080`。

```powershell
python scripts/init_env.py
docker compose --profile demo up --build -d
docker compose ps
docker compose logs api
```

`init_env.py` 生成 URL 安全的随机密码和 JWT 密钥，存在 `.env` 时不覆盖。`migrate` 先执行 Alembic；`seed` 只在 demo profile 执行虚构数据初始化；应用启动本身不自动创建表或插入账号。

排障顺序：`docker compose ps` → MySQL / Redis 健康状态 → `migrate` 返回码 → `/ready` → 登录 → 业务接口。数据库能连接，不等于表已完成迁移；优先阅读迁移服务日志。

停止并保留数据：`docker compose down`。删除卷会永久丢失本项目数据库和会话数据，不是普通的重启步骤。

## 实施交付前确认

把岗位职责先映射为“资源、操作、数据范围”表，再创建角色。部门及下级用于地区负责人；SELF 用于一线人员；跨部门协作用 CUSTOM。不要默认给每个角色 ALL，也不要把只读审计角色同时勾选为可编辑。

导入组织时先建父部门再建子部门，导入成员时先建角色再分配。账号移部门前必须转移其客户。自定义部门只包含选中的节点，不会自动递归包含下级。

配置完角色后，至少用两种身份复测：查看列表、分页总数、直接请求详情、修改、导出和猜测其他企业记录 ID。前端不显示按钮不能作为后端已安全的证据。

## 部署到实际环境

1. 使用新的空数据库及独立 Redis，先完成数据库备份策略与网络隔离。
2. 生成新的随机密钥；配置 `APP_ENV=production`、`COOKIE_SECURE=true`、`VITE_SHOW_DEMO=false`，移除 `DEMO_PASSWORD`。
3. 不启动 demo profile。通过受信任的 HTTPS 入口访问；把 `CORS_ORIGINS` 改成实际前端来源，按实际域名调整 Compose 的配置值。
4. 执行迁移后，运行交互式首次管理员初始化：

   ```text
   docker compose exec api python -m app.bootstrap_admin --tenant "你的企业" --username admin --name "管理员"
   ```

   密码通过隐藏的终端输入提示读取，不放在命令行参数中。命令只允许空库初始化，不提供绕过现有授权的重置入口。

5. 以真实组织和最小权限配置角色，再进行 UAT；演示账号与虚构客户不进入正式库。
6. 将 stdout JSON 日志收集到组织日志系统，制定审计访问权限、保留时间、告警及脱敏要求。

当前 Compose 的 HTTP 入口适合本机开发，**不是配置好域名与 TLS 的公网成品**。实际反向代理需要固定受信任来源；不要在直接对公网开放 API 的情况下无条件信任任意 `X-Forwarded-For`。

生产配置会拒绝 SQLite、内存会话、不安全刷新 Cookie，以及已设置的演示密码；隐藏 Swagger 与 OpenAPI 目录。`APP_ENV` 使用固定枚举，拼错不会悄悄退回开发模式。

## 备份、迁移与回滚

- MySQL：按组织规范备份数据库和验证恢复；数据库卷持久化不等于备份。
- Redis：开启 AOF。Redis 故障时认证失败关闭；Redis 数据丢失意味着用户需要重新登录。
- 迁移：发布前在备份恢复出的测试库执行 upgrade / downgrade。DDL 在 MySQL 中的事务语义与 SQLite 不同，不能用“Python 事务回滚”替代真实迁移演练。
- 密钥：更换 JWT 密钥会使现有访问令牌失效；同时清理旧会话或按受控流程重新登录。当前没有密钥环或双密钥平滑轮换。
- 回滚：业务镜像与数据库版本共同评估，禁止只回滚应用、忽略已经写入的新数据结构。

## 依赖和可复现构建

`backend/requirements.lock` 为经过本地运行的生产依赖版本闭包；`requirements-dev.lock` 包含测试与格式化工具。前端由 `package-lock.json` 固定版本。

更新依赖后需重跑权限与迁移测试，再执行 `python scripts/lock_requirements.py` 和 `--dev` 版本更新锁文件。锁文件帮助复现，不代表自动完成了漏洞扫描。

## 常见问题

v1.5 新增只读自检：在项目根目录执行 `.venv\Scripts\python scripts/doctor.py`，或追加 `--json` 供脚本采集。检查 Python、配置、数据库、Alembic 当前版本和会话存储，不输出密钥、不执行迁移或改动数据；失败时退出码为 1。它不替代 API 全链路、备份恢复与生产验收。

从 v1.4 升级到 v1.5 时同步部署前后端；成员更新请求需要携带响应中的 `revision`。没有数据库结构变更，现有迁移 head 仍为 `0001`。重启内存开发会话的 API 会使旧会话失效，需重新登录。

| 现象 | 优先检查 |
| --- | --- |
| 登录报错或没有演示账号 | 是否执行 `seed`；是否误用已有库导致种子整批跳过 |
| 刷新 / 退出 403 | Origin 是否在配置列表；页面来源的 localhost 与 127.0.0.1 是否一致 |
| 登录后立刻过期 | Redis 会话是否存在；账号是否停用、改密或重新分配角色 |
| 角色改了但按钮没变 | 点击右上角“刷新授权”；后端会先于前端缓存使用新策略 |
| 更新返回 409 | revision 已过旧，重新读取记录；或系统保护 / 关联约束触发 |
| 修改客户负责人失败 | 新负责人必须属于所选部门，且原记录与目标归属都在授权范围 |
| 内存开发模式重启后掉线 | 正常：内存会话不能跨进程或重启保存，正式环境使用 Redis |

本次本机没有可用 Docker daemon / Compose 插件，容器构建与整套容器启动未实跑。实际通过的检查见 `verification.md`，不能用文件存在代替部署成功。
