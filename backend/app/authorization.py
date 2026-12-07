from pathlib import Path
import casbin
from fastapi import Depends, Request
from sqlalchemy import false, or_, select, true
from .errors import fail
from .models import Department
from .security import current_user

SCOPES = {
    "ALL": "全部数据",
    "DEPT": "本部门",
    "DEPT_TREE": "部门及下级",
    "SELF": "仅本人",
    "CUSTOM": "自定义部门",
}


def enforcer_for(user):
    """Request-local immutable policy snapshot: no shared mutable enforcer or stale worker cache."""
    enforcer = casbin.Enforcer(str(Path(__file__).with_name("rbac_model.conf")))
    for role in user.roles:
        if role.tenant_id != user.tenant_id:
            continue
        subject = f"role:{role.id}"
        enforcer.add_grouping_policy(f"user:{user.id}", subject, str(user.tenant_id))
        for perm in role.permissions:
            enforcer.add_policy(subject, str(user.tenant_id), perm.path, perm.method)
    return enforcer


def can(user, path, method):
    return enforcer_for(user).enforce(
        f"user:{user.id}", str(user.tenant_id), path, method
    )


def require(code):
    def dependency(request: Request, user=Depends(current_user)):
        request.state.permission = code
        # Both semantic registration and actual path/method must match. Default deny.
        registered = any(
            p.code == code
            for r in user.roles
            if r.tenant_id == user.tenant_id
            for p in r.permissions
        )
        if not registered or not can(user, request.url.path, request.method):
            fail(403, "PERMISSION_DENIED", "当前角色没有此接口的操作权限")
        return user

    return dependency


def descendants(db, tenant_id, root):
    rows = db.scalars(select(Department).where(Department.tenant_id == tenant_id)).all()
    found = {root}
    while True:
        more = {d.id for d in rows if d.parent_id in found} - found
        if not more:
            return found
        found |= more


def scope_clause(db, user, entity, permission):
    """Union scopes ONLY from roles granting this operation; tenant isolation always intersects."""
    parts = []
    owner_column = entity.id if entity.__tablename__ == "users" else entity.owner_id
    for role in user.roles:
        if role.tenant_id != user.tenant_id or not any(
            p.code == permission for p in role.permissions
        ):
            continue
        if role.data_scope == "ALL":
            parts.append(true())
        elif role.data_scope == "SELF":
            parts.append(owner_column == user.id)
        elif role.data_scope == "DEPT":
            parts.append(entity.department_id == user.department_id)
        elif role.data_scope == "DEPT_TREE":
            parts.append(
                entity.department_id.in_(
                    descendants(db, user.tenant_id, user.department_id)
                )
            )
        elif role.data_scope == "CUSTOM":
            parts.append(entity.department_id.in_(role.custom_dept_ids or []))
    return (entity.tenant_id == user.tenant_id) & (or_(*parts) if parts else false())


def permission_codes(user):
    return sorted(
        {
            p.code
            for r in user.roles
            if r.tenant_id == user.tenant_id
            for p in r.permissions
        }
    )


def can_place(db, user, permission, department_id, owner_id):
    for role in user.roles:
        if role.tenant_id != user.tenant_id or not any(
            p.code == permission for p in role.permissions
        ):
            continue
        if role.data_scope == "ALL":
            return True
        if role.data_scope == "SELF" and owner_id == user.id:
            return True
        if role.data_scope == "DEPT" and department_id == user.department_id:
            return True
        if role.data_scope == "DEPT_TREE" and department_id in descendants(
            db, user.tenant_id, user.department_id
        ):
            return True
        if role.data_scope == "CUSTOM" and department_id in role.custom_dept_ids:
            return True
    return False


def require_delegable(user, permissions):
    # Creating reusable tenant-wide grants requires ALL scope for each delegated operation.
    # Merely holding an operation with SELF/DEPT scope must never allow privilege amplification.
    unrestricted = {
        p.code
        for r in user.roles
        if r.tenant_id == user.tenant_id and r.data_scope == "ALL"
        for p in r.permissions
    }
    if {p.code for p in permissions} - unrestricted:
        fail(403, "DELEGATION_DENIED", "只能委派自己持有且数据范围为全部的操作权限")


def require_global_admin(user, operation):
    if not any(
        role.tenant_id == user.tenant_id
        and role.data_scope == "ALL"
        and any(permission.code == operation for permission in role.permissions)
        for role in user.roles
    ):
        fail(
            403,
            "ADMIN_SCOPE_DENIED",
            "此项组织或角色配置操作需要全部数据范围的对应权限",
        )
