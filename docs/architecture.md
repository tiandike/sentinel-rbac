# 权限模型与实现取舍

平台把接口权限和数据范围拆成两次独立判断：**角色是否拥有当前操作，以及目标数据是否位于该操作的允许范围。** 前端菜单只改善体验，不参与安全判定。

## 一次请求的完整路径

```mermaid
flowchart LR
    A[Vue 页面操作] --> B[Bearer JWT]
    B --> C[签名、过期、Redis 会话]
    C --> D[数据库账号状态与 auth_version]
    D --> E[Casbin 路径 + HTTP 方法 + 租户]
    E --> F[SQL 租户条件 AND 数据范围]
    F --> G[数据库事务 / 版本检查]
    G --> H[响应与 Request ID]
    H --> I[Loguru JSON + 审计落库]
```

1. JWT 仅携带用户编号、会话编号、账号版本、签发和过期信息，不相信客户端提供的角色和租户。
2. Redis 中的会话必须仍存在；数据库账号必须正常，且版本必须匹配。停用、角色重新分配或改密都会使旧会话失效。
3. 每个业务路由通过 `Depends(require("permission.code"))` 声明权限，同时校验实际路径与 HTTP 方法。
4. 客户查询、详情、修改、删除、总数和导出均使用统一的 SQL 范围条件。
5. 创建和转移数据还会校验**目标归属**，避免通过改负责人或部门，把数据转移到允许范围之外。

## Casbin 的职责

模型位于 `backend/app/rbac_model.conf`，采用带租户域的 RBAC：

```ini
r = sub, dom, obj, act
p = sub, dom, obj, act
g = _, _, _
m = g(r.sub, p.sub, r.dom) && r.dom == p.dom && keyMatch2(r.obj, p.obj) && r.act == p.act
```

例如 `user:3` 在企业域 `1` 中持有 `role:3`，该角色拥有 `GET /api/customers/:id`。这条策略可以匹配客户详情，但不会授予 `PATCH` 或 `DELETE`。语义权限标识也必须匹配，因此客户详情的路径模式不会顺便授予 `/api/customers/export` 的导出权限。

角色、权限与成员关系持久化在 MySQL；每个请求从数据库关系构建自己的 Enforcer。没有进程间共享的可变 Enforcer，也没有会过期的本地权限缓存。角色提交变更后，**新开始的后续请求**会读取新策略；已经进入处理阶段的请求不被强行中断。

这是便于解释和验证的实现取舍。更大规模时，可按 `(tenant_id, policy_version)` 缓存不可变策略快照，通过版本键或可靠事件失效；不能直接用一个有 TTL 的用户权限缓存，却声称撤权立即生效。

参考：[Casbin 租户域模型](https://casbin.apache.org/docs/rbac-with-domains/)、[路径匹配](https://casbin.apache.org/docs/rbac-with-pattern/)。

## 数据权限的组合规则

| 范围 | SQL 条件 | 边界 |
| --- | --- | --- |
| ALL | 企业内不追加业务范围 | 仍然限定当前租户 |
| DEPT | `department_id = user.department_id` | 不含子部门 |
| DEPT_TREE | `department_id IN descendant_ids` | 递归计算，包含本部门 |
| SELF | `owner_id = user.id` | 用户管理对应 `users.id = user.id` |
| CUSTOM | `department_id IN custom_dept_ids` | 只含明确选择的部门 |

同一用户有多个角色时，只合并**授予当前操作的角色**：

```text
租户条件 AND (当前操作的角色 A 范围 OR 当前操作的角色 B 范围 ...)
```

例子：“审计观察员”可读全部客户，“业务专员”只能修改本人客户。两个角色同时持有时，用户可以读全部客户，仍然只能修改本人客户。不能先把用户的全部数据范围合成 ALL，再用它处理所有操作。

实现接近以下 SQL，参数由 SQLAlchemy 绑定：

```sql
SELECT * FROM customers
WHERE tenant_id = :tenant_id
  AND (owner_id = :current_user_id OR department_id IN (...))
ORDER BY id DESC
LIMIT :limit OFFSET :offset;
```

分页 `COUNT(*)`、统计、CSV 导出使用相同范围构造器，防止返回“看不到的记录有多少条”。不可见与不存在的客户详情统一返回 404，减少 ID 枚举信息。

客户列表的 `allowed_actions` 是界面辅助信息：用当前页 ID 集合，按详情、修改、删除分别批量查询允许集合，最多追加三次范围查询，而不是逐行发起鉴权请求。拥有“全部只读 + 本人可写”的用户会看到全部列表，但只有本人行出现编辑入口。真正写入时仍重新检查接口、原记录与目标归属。

本项目没有数据库层的 RLS，也没有自动拦截任意原始 SQL。新增业务资源时必须声明接口权限，并显式调用范围构造器；路由注册完整性测试帮助发现漏加接口守卫，业务越权测试检查 SQL 行为。

## 授权委派

系统保护角色不能编辑或删除；账号不能修改自己的角色与状态。已经分配给成员的角色不能删除。只有超级管理员可以分配系统保护角色。

创建可复用角色或给用户分配角色时，操作者必须已经拥有其中每个操作的 **ALL 数据范围授权**。因此，拥有 SELF 范围客户查看权限的人，不能通过创建一个 ALL 范围的“客户查看角色”来提权。当前实现故意不开放复杂的部门管理员转授；要支持它，需要对“权限集合 × 范围集合 × 目标成员”的包含关系建立独立委派规则。

用户创建、修改也受对应操作的数据范围约束。成员仍负责客户时，不允许直接跨部门调动，需要先转移客户，避免负责人部门与客户归属发生隐含变化。

## 数据表与索引

```mermaid
erDiagram
    TENANTS ||--o{ DEPARTMENTS : contains
    TENANTS ||--o{ USERS : contains
    TENANTS ||--o{ ROLES : contains
    DEPARTMENTS ||--o{ USERS : belongs
    USERS ||--o{ USER_ROLES : assigned
    ROLES ||--o{ USER_ROLES : assigned
    ROLES ||--o{ ROLE_PERMISSIONS : grants
    PERMISSIONS ||--o{ ROLE_PERMISSIONS : defines
    USERS ||--o{ CUSTOMERS : owns
    DEPARTMENTS ||--o{ CUSTOMERS : belongs
    TENANTS ||--o{ AUDIT_LOGS : records
```

- `tenants`：企业、策略版本。
- `departments`：企业内的组织树；同租户名称唯一。
- `users`：账号、Argon2 哈希、部门、启用状态、认证版本。
- `roles`：角色、数据范围、自定义部门集合、修订版本、保护标记。
- `permissions`：固定权限标识、业务模块、接口路径、方法。
- `user_roles` / `role_permissions`：多对多关系。
- `customers`：演示业务数据、所属企业、部门、负责人、修订版本。
- `audit_logs`：只读请求记录，允许匿名认证事件的租户为空。

客户表建立 `(tenant_id, department_id)` 和 `(tenant_id, owner_id)` 联合索引；审计表使用 `(tenant_id, created_at)`。组合业务条件时按租户缩小范围。索引存在不等于已经验证大规模查询性能，本项目未给出未经压测的 QPS。

数据库中的普通外键保证记录存在；跨表的“必须属于同一租户”由服务层检查。任何绕过 API 的数据库写入都属于受信任运维边界，应使用最小权限数据库账号与受审查的数据迁移。

## 并发与事务

客户和角色使用整数 `revision` 实现乐观锁。写入语句包含 `WHERE id = ... AND revision = ...` 并原子递增版本；影响行数为 0 则返回 409。删除客户同样携带版本，避免删除别人刚修改的内容。

v1.5 的成员配置复用 `users.auth_version` 作为响应 `revision`，更新时原子比较并递增版本，再在同一事务内写入角色关联和企业策略版本。陈旧请求不能恢复旧角色、状态或姓名；密码变化也会使旧草稿失效。前端先对固定提交快照复核，再提交该版本，冲突时保留草稿。角色与部门等结构资源不具备“记录负责人”的语义，变更操作要求在当前租户内持有该具体操作的 ALL 范围，避免借用其他操作的管理范围。

控制台收到版本冲突后保留草稿，确认后重新获取最新版本，同时刷新列表。角色草稿以权限集合、有效数据范围比较变更，勾选顺序不同不会被误判为未保存。鉴权验证使用取消信号与请求序号两层保护：切换条件或离开页面后，旧响应不能覆盖当前结果。这些前端保护改善操作体验，业务授权仍以每次服务端检查为准。

角色字段、权限关联、企业策略版本在同一个数据库事务内提交。用户名、角色标识、部门名称等唯一性由数据库约束兜底，冲突转换成稳定的 409 响应，不暴露数据库报错参数。

部门环检测使用现有树递归遍历，适合本项目可控规模。并发调整多条部门父子关系仍需更强的组织级锁；当前未声称支持高并发组织重构。

## 会话与刷新

- Access Token 默认 15 分钟，存于前端内存，页面刷新后通过 Cookie 恢复。
- 刷新令牌是随机不透明字符串，Redis 只保存 SHA-256 摘要映射。
- HttpOnly、SameSite=Strict，生产环境强制 Secure；刷新和注销还校验浏览器 Origin。
- Lua 原子消费旧刷新令牌并签发新映射，记录已用令牌。再次使用旧令牌会撤销整个会话族。
- 单个会话族有固定 7 天有效期；轮换不能无限延长它。
- 前端使用同页 single-flight；支持 Web Locks 的浏览器还会串行化跨标签页刷新，减少合法请求碰撞。
- Redis 不可用时返回 503，不退回“只验证 JWT”的宽松模式。内存替代仅可在开发与测试显式启用。

参考：[FastAPI JWT 与密码哈希](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/)。

## 日志与局限

每个请求生成服务端 Request ID，响应、JSON 日志和审计表使用相同编号。记录实际客户端连接来源，不直接信任任意客户端自带的 IP 请求头。Compose 中 API 不向宿主机发布端口，仅信任容器入口的代理头。

审计写入发生在业务完成后的独立事务中。落库失败会记录 `audit_persistence_failed`，但不会回滚已经提交的业务。金融、强合规或有严格审计不丢失要求的系统，应把业务变更和审计 Outbox 一起提交，再可靠投递到独立审计存储。这是明确的扩展点，不能把当前实现描述成“不可丢失的审计链”。
