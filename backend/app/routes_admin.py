from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, func, select, update
from sqlalchemy.orm import Session
from .authorization import (
    can_place,
    descendants,
    permission_codes,
    require,
    require_delegable,
    require_global_admin,
    scope_clause,
)
from .db import get_db
from .errors import fail
from .models import Customer, Department, Permission, Role, Tenant, User, user_roles
from .presenters import permission_out, role_out, user_out
from .schemas import DepartmentInput, RoleInput, RoleUpdate, UserCreate, UserUpdate
from .security import passwords

router = APIRouter(prefix="/api", tags=["组织与授权管理"])


def tenant_item(db, model, item_id, tenant_id):
    item = db.scalar(
        select(model).where(model.id == item_id, model.tenant_id == tenant_id)
    )
    if not item:
        fail(404, "NOT_FOUND", "记录不存在")
    return item


def bump_policy(db, tenant_id):
    db.execute(
        update(Tenant)
        .where(Tenant.id == tenant_id)
        .values(policy_version=Tenant.policy_version + 1)
    )


def role_values(db, user, body, operation):
    require_global_admin(user, operation)
    permissions = db.scalars(
        select(Permission).where(Permission.id.in_(set(body.permission_ids)))
    ).all()
    if len(permissions) != len(set(body.permission_ids)):
        fail(422, "INVALID_PERMISSION", "包含不存在的权限")
    if {p.code for p in permissions} - set(permission_codes(user)):
        fail(403, "DELEGATION_DENIED", "不能授予自己未持有的权限")
    require_delegable(user, permissions)
    ids = sorted(set(body.custom_dept_ids)) if body.data_scope == "CUSTOM" else []
    if body.data_scope == "CUSTOM" and not ids:
        fail(422, "EMPTY_SCOPE", "自定义数据范围至少选择一个部门")
    if ids:
        count = db.scalar(
            select(func.count())
            .select_from(Department)
            .where(Department.id.in_(ids), Department.tenant_id == user.tenant_id)
        )
        if count != len(ids):
            fail(422, "INVALID_DEPARTMENT", "数据范围包含无效部门")
    return permissions, ids


@router.get("/permissions")
def permissions(
    user=Depends(require("permissions.read")), db: Session = Depends(get_db)
):
    return {
        "items": [
            permission_out(p)
            for p in db.scalars(select(Permission).order_by(Permission.id)).all()
        ]
    }


@router.get("/roles")
def roles(user=Depends(require("roles.read")), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Role).where(Role.tenant_id == user.tenant_id).order_by(Role.id)
    ).all()
    stats = {
        row.role_id: row
        for row in db.execute(
            select(
                user_roles.c.role_id,
                func.count(User.id).label("members"),
                func.sum(case((User.enabled.is_(True), 1), else_=0)).label(
                    "enabled_members"
                ),
            )
            .join(User, User.id == user_roles.c.user_id)
            .where(
                User.tenant_id == user.tenant_id,
                user_roles.c.role_id.in_([role.id for role in rows]),
            )
            .group_by(user_roles.c.role_id)
        )
    }
    result = []
    for role in rows:
        stat = stats.get(role.id)
        result.append(
            {
                **role_out(role),
                "member_count": stat.members if stat else 0,
                "enabled_member_count": int(stat.enabled_members) if stat else 0,
            }
        )
    return {"items": result, "total": len(result)}


@router.post("/roles", status_code=201)
def create_role(
    body: RoleInput,
    user=Depends(require("roles.create")),
    db: Session = Depends(get_db),
):
    perms, ids = role_values(db, user, body, "roles.create")
    role = Role(
        tenant_id=user.tenant_id,
        **body.model_dump(exclude={"permission_ids", "custom_dept_ids"}),
        custom_dept_ids=ids,
        permissions=perms,
    )
    db.add(role)
    bump_policy(db, user.tenant_id)
    db.commit()
    return role_out(role)


@router.put("/roles/{role_id}")
def update_role(
    role_id: int,
    body: RoleUpdate,
    user=Depends(require("roles.update")),
    db: Session = Depends(get_db),
):
    role = tenant_item(db, Role, role_id, user.tenant_id)
    if role.built_in:
        fail(409, "PROTECTED_ROLE", "系统保护角色不可修改")
    if any(r.id == role_id for r in user.roles):
        fail(409, "SELF_ROLE_CHANGE", "不能修改自己持有的角色，请由其他管理员操作")
    perms, ids = role_values(db, user, body, "roles.update")
    result = db.execute(
        update(Role)
        .where(
            Role.id == role.id,
            Role.tenant_id == user.tenant_id,
            Role.revision == body.revision,
        )
        .values(
            **body.model_dump(
                exclude={"permission_ids", "custom_dept_ids", "revision"}
            ),
            custom_dept_ids=ids,
            revision=Role.revision + 1,
        )
    )
    if result.rowcount != 1:
        fail(409, "STALE_REVISION", "角色已被其他人修改，请刷新后重试")
    role.permissions = perms
    bump_policy(db, user.tenant_id)
    db.commit()
    db.refresh(role)
    return role_out(role)


@router.delete("/roles/{role_id}", status_code=204)
def delete_role(
    role_id: int, user=Depends(require("roles.delete")), db: Session = Depends(get_db)
):
    require_global_admin(user, "roles.delete")
    role = tenant_item(db, Role, role_id, user.tenant_id)
    if role.built_in:
        fail(409, "PROTECTED_ROLE", "系统保护角色不可删除")
    if db.scalar(select(User.id).where(User.roles.any(Role.id == role_id)).limit(1)):
        fail(409, "ROLE_IN_USE", "该角色仍有成员，请先移除分配")
    db.delete(role)
    bump_policy(db, user.tenant_id)
    db.commit()


@router.get("/departments")
def departments(
    user=Depends(require("departments.read")), db: Session = Depends(get_db)
):
    rows = db.scalars(
        select(Department)
        .where(Department.tenant_id == user.tenant_id)
        .order_by(Department.id)
    ).all()
    return {
        "items": [
            {
                "id": d.id,
                "name": d.name,
                "parent_id": d.parent_id,
                "member_count": db.scalar(
                    select(func.count())
                    .select_from(User)
                    .where(User.tenant_id == user.tenant_id, User.department_id == d.id)
                ),
            }
            for d in rows
        ]
    }


@router.post("/departments", status_code=201)
def create_department(
    body: DepartmentInput,
    user=Depends(require("departments.create")),
    db: Session = Depends(get_db),
):
    require_global_admin(user, "departments.create")
    if body.parent_id:
        tenant_item(db, Department, body.parent_id, user.tenant_id)
    dept = Department(tenant_id=user.tenant_id, **body.model_dump())
    db.add(dept)
    db.commit()
    return {"id": dept.id, "name": dept.name, "parent_id": dept.parent_id}


@router.patch("/departments/{department_id}")
def update_department(
    department_id: int,
    body: DepartmentInput,
    user=Depends(require("departments.update")),
    db: Session = Depends(get_db),
):
    require_global_admin(user, "departments.update")
    dept = tenant_item(db, Department, department_id, user.tenant_id)
    if body.parent_id:
        tenant_item(db, Department, body.parent_id, user.tenant_id)
        if body.parent_id in descendants(db, user.tenant_id, department_id):
            fail(409, "DEPARTMENT_CYCLE", "部门不能移动到自身或下级部门")
    dept.name, dept.parent_id = body.name, body.parent_id
    bump_policy(db, user.tenant_id)
    db.commit()
    return {"id": dept.id, "name": dept.name, "parent_id": dept.parent_id}


@router.delete("/departments/{department_id}", status_code=204)
def delete_department(
    department_id: int,
    user=Depends(require("departments.delete")),
    db: Session = Depends(get_db),
):
    require_global_admin(user, "departments.delete")
    dept = tenant_item(db, Department, department_id, user.tenant_id)
    used = (
        db.scalar(select(User.id).where(User.department_id == dept.id).limit(1))
        or db.scalar(
            select(Department.id).where(Department.parent_id == dept.id).limit(1)
        )
        or db.scalar(
            select(Customer.id).where(Customer.department_id == dept.id).limit(1)
        )
    )
    roles = db.scalars(
        select(Role).where(
            Role.tenant_id == user.tenant_id, Role.data_scope == "CUSTOM"
        )
    ).all()
    if used or any(dept.id in r.custom_dept_ids for r in roles):
        fail(409, "DEPARTMENT_IN_USE", "部门仍关联成员、客户、下级或数据授权")
    db.delete(dept)
    bump_policy(db, user.tenant_id)
    db.commit()


@router.get("/users")
def users(
    q: str = Query(default="", max_length=60),
    department_id: int | None = None,
    role_id: int | None = Query(default=None, gt=0),
    user_id: int | None = Query(default=None, gt=0),
    enabled: bool | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
    user=Depends(require("users.read")),
    db: Session = Depends(get_db),
):
    clause = scope_clause(db, user, User, "users.read")
    if q:
        clause &= User.name.contains(q, autoescape=True) | User.username.contains(
            q, autoescape=True
        )
    if department_id:
        clause &= User.department_id == department_id
    if role_id:
        clause &= User.roles.any(
            (Role.id == role_id) & (Role.tenant_id == user.tenant_id)
        )
    if user_id:
        clause &= User.id == user_id
    active = db.scalar(
        select(func.count()).select_from(User).where(clause, User.enabled.is_(True))
    )
    inactive = db.scalar(
        select(func.count()).select_from(User).where(clause, User.enabled.is_(False))
    )
    if enabled is not None:
        clause &= User.enabled.is_(enabled)
    total = db.scalar(select(func.count()).select_from(User).where(clause))
    rows = (
        db.scalars(
            select(User)
            .where(clause)
            .order_by(User.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .unique()
        .all()
    )
    editable = set()
    if "users.update" in permission_codes(user) and rows:
        editable = set(
            db.scalars(
                select(User.id).where(
                    User.id.in_([row.id for row in rows]),
                    scope_clause(db, user, User, "users.update"),
                    User.id != user.id,
                    ~User.roles.any(Role.built_in.is_(True)),
                )
            ).all()
        )
    return {
        "items": [
            {**user_out(row), "allowed_actions": {"update": row.id in editable}}
            for row in rows
        ],
        "total": total,
        "summary": {"all": active + inactive, "enabled": active, "disabled": inactive},
        "page": page,
        "page_size": page_size,
    }


def validated_roles(db, user, ids):
    rows = db.scalars(
        select(Role).where(Role.id.in_(set(ids)), Role.tenant_id == user.tenant_id)
    ).all()
    if len(rows) != len(set(ids)):
        fail(422, "INVALID_ROLE", "包含无效角色")
    is_admin = any(r.built_in and r.code == "super_admin" for r in user.roles)
    if any(r.built_in for r in rows) and not is_admin:
        fail(403, "PROTECTED_ROLE", "只有超级管理员可以分配系统角色")
    if {p.code for r in rows for p in r.permissions} - set(permission_codes(user)):
        fail(403, "DELEGATION_DENIED", "不能分配包含自己未持有权限的角色")
    require_delegable(user, [p for r in rows for p in r.permissions])
    return rows


@router.post("/users", status_code=201)
def create_user(
    body: UserCreate,
    user=Depends(require("users.create")),
    db: Session = Depends(get_db),
):
    tenant_item(db, Department, body.department_id, user.tenant_id)
    if not can_place(db, user, "users.create", body.department_id, None):
        fail(403, "DATA_SCOPE_DENIED", "不能在用户创建权限范围之外添加成员")
    roles = validated_roles(db, user, body.role_ids)
    target = User(
        tenant_id=user.tenant_id,
        username=body.username,
        name=body.name,
        password_hash=passwords.hash(body.password),
        department_id=body.department_id,
        roles=roles,
    )
    db.add(target)
    db.commit()
    db.refresh(target)
    return user_out(target)


@router.patch("/users/{user_id}")
def update_user(
    user_id: int,
    body: UserUpdate,
    user=Depends(require("users.update")),
    db: Session = Depends(get_db),
):
    target = db.scalar(
        select(User).where(
            User.id == user_id, scope_clause(db, user, User, "users.update")
        )
    )
    if not target:
        fail(404, "NOT_FOUND", "记录不存在")
    if target.id == user.id:
        fail(409, "SELF_ACCOUNT_CHANGE", "请由其他管理员修改你的角色和账号状态")
    if any(r.built_in for r in target.roles):
        fail(409, "PROTECTED_ACCOUNT", "系统管理员账号受保护")
    tenant_item(db, Department, body.department_id, user.tenant_id)
    if not can_place(db, user, "users.update", body.department_id, target.id):
        fail(403, "DATA_SCOPE_DENIED", "不能将成员移动到数据范围之外")
    if target.department_id != body.department_id and db.scalar(
        select(Customer.id).where(Customer.owner_id == target.id).limit(1)
    ):
        fail(409, "USER_HAS_CUSTOMERS", "该成员仍负责客户，请先转移客户再调整部门")
    roles = validated_roles(db, user, body.role_ids)
    changed = db.execute(
        update(User)
        .where(
            User.id == target.id,
            scope_clause(db, user, User, "users.update"),
            User.auth_version == body.revision,
        )
        .values(
            name=body.name,
            department_id=body.department_id,
            enabled=body.enabled,
            auth_version=User.auth_version + 1,
        )
    )
    if changed.rowcount != 1:
        fail(409, "STALE_REVISION", "成员配置已被其他人修改，请载入最新版本后重试")
    target.roles = roles
    bump_policy(db, user.tenant_id)
    db.commit()
    db.refresh(target)
    return user_out(target)
