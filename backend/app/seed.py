"""Explicit, idempotent demo seed. Never runs automatically at API startup."""

from sqlalchemy import select
from .config import get_settings
from .db import SessionLocal
from .models import Customer, Department, Permission, Role, Tenant, User
from .security import passwords

PERMISSIONS = [
    ("dashboard.read", "查看工作台", "工作台", "/api/dashboard", "GET"),
    ("users.read", "查看用户", "用户管理", "/api/users", "GET"),
    ("users.create", "创建用户", "用户管理", "/api/users", "POST"),
    ("users.update", "编辑用户与分配角色", "用户管理", "/api/users/:id", "PATCH"),
    ("departments.read", "查看组织", "组织架构", "/api/departments", "GET"),
    ("departments.create", "创建部门", "组织架构", "/api/departments", "POST"),
    ("departments.update", "编辑部门", "组织架构", "/api/departments/:id", "PATCH"),
    ("departments.delete", "删除部门", "组织架构", "/api/departments/:id", "DELETE"),
    ("roles.read", "查看角色", "角色权限", "/api/roles", "GET"),
    ("roles.create", "创建角色", "角色权限", "/api/roles", "POST"),
    ("roles.update", "修改角色授权", "角色权限", "/api/roles/:id", "PUT"),
    ("roles.delete", "删除角色", "角色权限", "/api/roles/:id", "DELETE"),
    ("permissions.read", "查看权限目录", "接口权限", "/api/permissions", "GET"),
    ("customers.read", "查询客户列表", "客户台账", "/api/customers", "GET"),
    ("customers.detail", "查看客户详情", "客户台账", "/api/customers/:id", "GET"),
    ("customers.create", "创建客户", "客户台账", "/api/customers", "POST"),
    ("customers.update", "修改客户", "客户台账", "/api/customers/:id", "PATCH"),
    ("customers.delete", "删除客户", "客户台账", "/api/customers/:id", "DELETE"),
    ("customers.export", "导出客户", "客户台账", "/api/customers/export", "GET"),
    ("audit.read", "查看操作审计", "审计日志", "/api/audit-logs", "GET"),
]


def seed():
    cfg = get_settings()
    if cfg.app_env == "production" or not cfg.demo_password:
        raise RuntimeError(
            "Demo seed requires non-production APP_ENV and explicit DEMO_PASSWORD"
        )
    with SessionLocal() as db:
        if db.scalar(select(Tenant.id).limit(1)):
            print("Seed skipped: database already contains tenants.")
            return
        perms = [
            Permission(code=c, name=n, group=g, path=p, method=m)
            for c, n, g, p, m in PERMISSIONS
        ]
        db.add_all(perms)
        tenant = Tenant(name="知行科技")
        other = Tenant(name="独立测试租户")
        db.add_all([tenant, other])
        db.flush()
        root = Department(tenant_id=tenant.id, name="知行科技", parent_id=None)
        other_root = Department(tenant_id=other.id, name="隔离事业部", parent_id=None)
        db.add_all([root, other_root])
        db.flush()
        sales = Department(tenant_id=tenant.id, name="华东业务中心", parent_id=root.id)
        product = Department(
            tenant_id=tenant.id, name="产品研发中心", parent_id=root.id
        )
        ops = Department(tenant_id=tenant.id, name="运营支持中心", parent_id=root.id)
        db.add_all([sales, product, ops])
        db.flush()
        shanghai = Department(
            tenant_id=tenant.id, name="上海业务组", parent_id=sales.id
        )
        hangzhou = Department(
            tenant_id=tenant.id, name="杭州业务组", parent_id=sales.id
        )
        db.add_all([shanghai, hangzhou])
        db.flush()
        business = {
            "dashboard.read",
            "departments.read",
            "customers.read",
            "customers.detail",
            "customers.create",
            "customers.update",
        }
        admin = Role(
            tenant_id=tenant.id,
            name="超级管理员",
            code="super_admin",
            description="企业全部接口与数据权限；系统保护角色",
            data_scope="ALL",
            built_in=True,
            permissions=perms,
        )
        manager = Role(
            tenant_id=tenant.id,
            name="业务负责人",
            code="business_manager",
            description="管理本部门及下级部门的客户，可导出",
            data_scope="DEPT_TREE",
            permissions=[
                p
                for p in perms
                if p.code in business | {"customers.export", "users.read"}
            ],
        )
        staff = Role(
            tenant_id=tenant.id,
            name="业务专员",
            code="business_staff",
            description="仅维护自己负责的客户资料",
            data_scope="SELF",
            permissions=[p for p in perms if p.code in business],
        )
        auditor = Role(
            tenant_id=tenant.id,
            name="审计观察员",
            code="auditor",
            description="全企业只读与审计，不具备写入权限",
            data_scope="ALL",
            permissions=[p for p in perms if p.method == "GET"],
        )
        custom = Role(
            tenant_id=tenant.id,
            name="跨部门协作",
            code="custom_reader",
            description="仅查看指定协作部门的客户",
            data_scope="CUSTOM",
            custom_dept_ids=[shanghai.id, product.id],
            permissions=[
                p
                for p in perms
                if p.code
                in {
                    "dashboard.read",
                    "departments.read",
                    "customers.read",
                    "customers.detail",
                }
            ],
        )
        dept = Role(
            tenant_id=tenant.id,
            name="部门维护员",
            code="department_editor",
            description="维护本部门客户，不包含下级部门",
            data_scope="DEPT",
            permissions=[p for p in perms if p.code in business],
        )
        other_admin = Role(
            tenant_id=other.id,
            name="隔离管理员",
            code="super_admin",
            data_scope="ALL",
            built_in=True,
            permissions=perms,
        )
        db.add_all([admin, manager, staff, auditor, custom, dept, other_admin])
        db.flush()
        hashed = passwords.hash(cfg.demo_password)
        accounts = [
            ("admin", "林知远", root, admin),
            ("manager", "陈嘉宁", sales, manager),
            ("staff", "周予安", shanghai, staff),
            ("auditor", "许清和", ops, auditor),
            ("collaborator", "苏念", product, custom),
            ("dept", "陆川", sales, dept),
            ("hangzhou", "沈言", hangzhou, staff),
            ("product", "顾言之", product, staff),
        ]
        users = []
        for username, name, department, role in accounts:
            u = User(
                tenant_id=tenant.id,
                username=username,
                name=name,
                department_id=department.id,
                password_hash=hashed,
                roles=[role],
            )
            db.add(u)
            users.append(u)
        outsider = User(
            tenant_id=other.id,
            username="tenant2",
            name="隔离租户用户",
            department_id=other_root.id,
            password_hash=hashed,
            roles=[other_admin],
        )
        db.add(outsider)
        db.flush()
        names = [
            "云杉数字",
            "栖山设计",
            "远见物流",
            "海川智能",
            "清禾食品",
            "星野文化",
            "木棉科技",
            "行知教育",
            "蓝湾供应链",
            "一方建筑",
            "叙白传媒",
            "青岳能源",
            "山海医疗",
            "观澜数据",
            "北辰制造",
            "长风零售",
            "初见品牌",
            "朴石咨询",
            "知微软件",
            "禾序农业",
            "飞鸟出行",
            "松间文旅",
            "拾光家居",
            "知原新材",
        ]
        owners = [users[1], users[2], users[6], users[7], users[5], users[4]]
        for i, name in enumerate(names):
            owner = owners[i % len(owners)]
            db.add(
                Customer(
                    tenant_id=tenant.id,
                    name=name,
                    industry=["企业服务", "智能制造", "消费零售", "文化创意"][i % 4],
                    contact=["王女士", "李先生", "张女士"][i % 3],
                    status=["active", "active", "prospect", "archived"][i % 4],
                    department_id=owner.department_id,
                    owner_id=owner.id,
                )
            )
        db.add(
            Customer(
                tenant_id=other.id,
                name="隔离租户机密客户",
                industry="测试",
                contact="不可跨租户读取",
                department_id=other_root.id,
                owner_id=outsider.id,
            )
        )
        db.commit()
        print(
            "Seeded 2 tenants, 20 API permissions, 7 roles, 9 users and 25 customers."
        )


if __name__ == "__main__":
    seed()
