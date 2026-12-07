# 接口约定与集成

本地开发 API 为 `http://127.0.0.1:8000`，Vue 通过 `/api` 同源代理调用。Compose 统一入口为 `http://localhost:8080`。非生产环境的 `/docs` 提供可交互 OpenAPI。

## 认证

```http
POST /api/auth/login
Content-Type: application/json

{"username":"staff","password":"Sentinel@2026"}
```

响应包含 `access_token`、`token_type`、`expires_in` 和当前 `user`；刷新令牌通过 HttpOnly Cookie 下发，不出现在 JSON 响应中。

业务请求：`Authorization: Bearer <access_token>`。浏览器请求同时使用 `credentials: include`。不要把访问令牌写进 localStorage。

| 接口 | 含义 | 认证要求 |
| --- | --- | --- |
| POST `/api/auth/login` | 登录 | 账号密码、来源及限流校验 |
| POST `/api/auth/refresh` | 轮换 Cookie、获取新访问令牌 | 刷新 Cookie + 允许的 Origin |
| POST `/api/auth/logout` | 撤销当前会话族 | Cookie + 允许的 Origin；重复退出返回 204 |
| GET `/api/auth/me` | 最新用户、角色、权限标识、策略版本 | Bearer |
| POST `/api/auth/password` | `old_password`、`new_password` | Bearer；成功后所有旧会话失效 |

非浏览器客户端访问刷新与注销也必须发送配置中的 `Origin`。登录用户名统一转为小写，密码保留首尾空格的原始值。

## 业务接口

| 资源 | 方法与路径 | 权限标识 |
| --- | --- | --- |
| 工作台 | GET `/api/dashboard` | `dashboard.read` |
| 用户 | GET / POST `/api/users` | `users.read` / `users.create` |
| 用户 | PATCH `/api/users/{id}` | `users.update` |
| 角色 | GET / POST `/api/roles` | `roles.read` / `roles.create` |
| 角色 | PUT / DELETE `/api/roles/{id}` | `roles.update` / `roles.delete` |
| 部门 | GET / POST `/api/departments` | `departments.read` / `departments.create` |
| 部门 | PATCH / DELETE `/api/departments/{id}` | `departments.update` / `departments.delete` |
| 权限目录 | GET `/api/permissions` | `permissions.read` |
| 客户 | GET / POST `/api/customers` | `customers.read` / `customers.create` |
| 客户详情 | GET / PATCH / DELETE `/api/customers/{id}` | `customers.detail` / `customers.update` / `customers.delete` |
| 客户导出 | GET `/api/customers/export` | `customers.export` |
| 审计 | GET `/api/audit-logs` | `audit.read` |
| 自身鉴权诊断 | POST `/api/authorization/check` | 已登录，仅检查自身，不允许指定其他用户 |

分页资源返回 `{items, total, page, page_size}`。`page >= 1`，`1 <= page_size <= 100`。查询和排序在数据库内完成，不是先取全量再由前端过滤。

v1.1 的客户列表额外返回每条记录的只读 `allowed_actions: {detail, update, delete}`。这些布尔值由对应操作的 SQL 数据范围批量计算，用于页面显示详情、编辑、删除或“只读”。客户端不能在写入请求中提交该字段；真实操作仍会重新鉴权，不能把旧页面提示当作授权凭据。

客户列表支持 `q`、`status=active|prospect|archived`、`department_id`；用户列表支持 `q`、`department_id`；审计支持 `q`、`result=allowed|denied`。导出应用相同筛选，最多一万条，且对 CSV 公式前缀做转义。

控制台 v1.3 以一次查询捕获的筛选快照同步 URL、请求参数和结果摘要。输入新关键词但尚未查询时，页面显示待应用提示并禁用导出；导出使用最近一次成功查询的筛选条件，不携带分页参数。是否允许导出及实际可导出记录仍由服务端独立判断。

控制台 v1.4 仅在拥有对应目录读取权限时获取辅助选项。客户归属调整需要部门与负责人选项均已就绪；目录不可读或加载失败时保留原记录的已知名称，禁用归属调整，其他字段仍可编辑。成员角色调整依赖角色目录，新增成员需先载入可选角色；这些界面依赖不会放宽服务端的操作、数据范围或委派检查。

客户创建字段为 `name, industry, contact, status, department_id, owner_id`；更新增加 `revision`。租户字段不能从客户端传入，额外字段返回 422。删除客户需查询参数 `?revision=当前版本`。

角色创建字段为 `name, code, description, data_scope, custom_dept_ids, permission_ids`；更新增加 `revision`，使用 PUT 提交完整配置。CUSTOM 范围必须选择至少一个本企业部门。

用户创建需要 `username, name, password, department_id, role_ids`；v1.5 编辑提交 `name, department_id, role_ids, enabled, revision`。`revision` 从列表或当前资料响应取得，缺失返回 422，过期返回 `409 + STALE_REVISION`。此版本复用已有认证版本，无数据库 DDL 变化；改密同样会使旧配置草稿过期。密码至少 10 位；用户编辑不承担重置密码功能。

v1.5 的用户列表支持 `role_id`、`user_id` 和 `enabled=true|false`。响应中的 `summary: {all, enabled, disabled}` 应用相同的数据范围、关键词、部门和角色条件，仅不应用 `enabled` 条件，供状态分类统计使用。每行 `allowed_actions.update` 同时考虑当前操作数据范围、本人保护和系统账号保护。

角色列表增加 `enabled_member_count`，与 `member_count` 一起供保存前展示涉及人数；这是读取时的配置快照，不作为提交授权凭据。自身资料增加 `unrestricted_permissions`，列出通过 ALL 范围角色持有的操作。角色与部门结构变更要求该**具体操作**具有 ALL 范围；不满足返回 `ADMIN_SCOPE_DENIED`。创建、修改和删除之间不能互相替代。

审计列表增加 `hours=1..168` 与 `result=error`（5xx）筛选。工作台的 `operations` 提供最近 24 小时实际审计统计、可见范围内停用成员数、未分配角色数；无相应管理读取权限的配置指标返回 null，审计统计在无审计权限时仅包含本人。

## 鉴权诊断

```json
{"permission_code":"customers.detail","resource_id":1}
```

业务专员检查别人客户的典型响应：

```json
{
  "allowed": false,
  "api_allowed": true,
  "row_allowed": false,
  "method": "GET",
  "path": "/api/customers/1",
  "permission": "customers.detail",
  "grants": [{"role":"业务专员","scope":"仅本人"}],
  "tenant_id": 1,
  "reason": "记录不存在或不在当前操作的数据范围"
}
```

诊断本身成功返回 200，表示检查已完成；不等于被检查的业务操作获得了许可。没有接口权限时不会继续查询目标记录。未提供客户记录或检查非客户操作时，`row_allowed` 为 null；真实业务写操作仍会再次校验。

## 错误与请求编号

```json
{"error":{"code":"PERMISSION_DENIED","message":"当前角色没有此接口的操作权限","request_id":"..."}}
```

响应头 `X-Request-ID` 与错误体、结构化日志一致。验证错误只返回字段名和说明，不返回请求体中的密码。

| 状态 | 处理方式 |
| --- | --- |
| 401 | 无有效身份、过期、注销、停用或账号版本不匹配；刷新或重新登录 |
| 403 | 缺少接口权限、目标归属超范围、委派越权或不可信 Origin |
| 404 | 记录不存在，或不可见；不向调用者区分 |
| 409 | 唯一约束、版本过旧、保护角色、部门循环、记录仍被引用 |
| 422 | 输入不合法、未知权限、跨租户角色/自定义部门、导出过大 |
| 429 | 登录尝试超限 |
| 503 | Redis 等必要会话服务不可用，失败关闭 |

控制台 v1.2 遇到 `409 + STALE_REVISION` 时保留客户或角色草稿，并提供“载入最新”。该操作需确认替换草稿，获取服务器当前版本后才允许重新编辑，不自动合并或覆盖并发修改。客户端取消请求使用内部 `REQUEST_CANCELLED` 分类，不属于服务端 HTTP 错误码。

健康接口：`/health` 检查进程；`/ready` 检查数据库连通性和会话服务。就绪检查不代替迁移验证、全链路测试或生产验收。
