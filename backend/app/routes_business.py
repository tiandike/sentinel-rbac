import csv
import io
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session
from .authorization import (
    SCOPES,
    can,
    descendants,
    permission_codes,
    require,
    scope_clause,
)
from .db import get_db
from .errors import fail
from .models import AuditLog, Customer, Department, Permission, Role, User, user_roles
from .presenters import customer_out
from .routes_admin import tenant_item
from .schemas import CheckInput, CustomerInput, CustomerUpdate
from .security import current_user

router = APIRouter(prefix="/api", tags=["客户与数据权限"])


def customer_filters(db, user, permission, q="", status=None, department_id=None):
    clause = scope_clause(db, user, Customer, permission)
    if q:
        clause &= Customer.name.contains(q, autoescape=True)
    if status:
        clause &= Customer.status == status
    if department_id:
        clause &= Customer.department_id == department_id
    return clause


def customer_results(db, user, rows):
    """Presentation hints use the same SQL scopes; actual mutations always re-authorize."""
    ids = [row.id for row in rows]
    actions = {}
    codes = set(permission_codes(user))
    for action in ("detail", "update", "delete"):
        code = f"customers.{action}"
        actions[action] = (
            set(
                db.scalars(
                    select(Customer.id).where(
                        Customer.id.in_(ids), scope_clause(db, user, Customer, code)
                    )
                ).all()
            )
            if ids and code in codes
            else set()
        )
    return [
        {
            **customer_out(row),
            "allowed_actions": {
                action: row.id in allowed for action, allowed in actions.items()
            },
        }
        for row in rows
    ]


def validate_placement(db, user, body, permission):
    tenant_item(db, Department, body.department_id, user.tenant_id)
    owner = tenant_item(db, User, body.owner_id, user.tenant_id)
    if not owner.enabled or owner.department_id != body.department_id:
        fail(422, "INVALID_OWNER", "负责人必须属于所选部门且账号正常")
    for role in user.roles:
        if role.tenant_id != user.tenant_id or permission not in {
            p.code for p in role.permissions
        }:
            continue
        if (
            role.data_scope == "ALL"
            or (role.data_scope == "SELF" and body.owner_id == user.id)
            or (role.data_scope == "DEPT" and body.department_id == user.department_id)
            or (
                role.data_scope == "DEPT_TREE"
                and body.department_id
                in descendants(db, user.tenant_id, user.department_id)
            )
            or (
                role.data_scope == "CUSTOM"
                and body.department_id in role.custom_dept_ids
            )
        ):
            return
    fail(403, "DATA_SCOPE_DENIED", "不能将记录创建或转移到数据权限范围之外")


@router.get("/customers")
def customers(
    q: str = Query(default="", max_length=100),
    status: str | None = Query(default=None, pattern="^(active|prospect|archived)$"),
    department_id: int | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
    user=Depends(require("customers.read")),
    db: Session = Depends(get_db),
):
    clause = customer_filters(db, user, "customers.read", q, status, department_id)
    total = db.scalar(select(func.count()).select_from(Customer).where(clause))
    rows = (
        db.scalars(
            select(Customer)
            .where(clause)
            .order_by(Customer.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .unique()
        .all()
    )
    return {
        "items": customer_results(db, user, rows),
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def csv_cell(value):
    text = str(value)
    return (
        "'" + text
        if text.lstrip().startswith(("=", "+", "-", "@", "\t", "\r", "\n"))
        else text
    )


# Register before /:id; export has its own permission AND scope.
@router.get("/customers/export")
def export_customers(
    q: str = Query(default="", max_length=100),
    status: str | None = Query(default=None, pattern="^(active|prospect|archived)$"),
    department_id: int | None = None,
    user=Depends(require("customers.export")),
    db: Session = Depends(get_db),
):
    clause = customer_filters(db, user, "customers.export", q, status, department_id)
    if db.scalar(select(func.count()).select_from(Customer).where(clause)) > 10000:
        fail(422, "EXPORT_TOO_LARGE", "单次最多导出一万条，请缩小筛选范围")
    rows = (
        db.scalars(select(Customer).where(clause).order_by(Customer.id).limit(10000))
        .unique()
        .all()
    )
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(["ID", "客户名称", "行业", "联系人", "所属部门", "负责人", "状态"])
    for c in rows:
        writer.writerow(
            [
                c.id,
                *[
                    csv_cell(v)
                    for v in [
                        c.name,
                        c.industry,
                        c.contact,
                        c.department.name,
                        c.owner.name,
                        c.status,
                    ]
                ],
            ]
        )
    return Response(
        content="\ufeff" + stream.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="customers.csv"'},
    )


@router.get("/customers/{customer_id}")
def customer_detail(
    customer_id: int,
    user=Depends(require("customers.detail")),
    db: Session = Depends(get_db),
):
    row = db.scalar(
        select(Customer).where(
            Customer.id == customer_id,
            scope_clause(db, user, Customer, "customers.detail"),
        )
    )
    if not row:
        fail(404, "NOT_FOUND", "记录不存在")
    return customer_out(row)


@router.post("/customers", status_code=201)
def create_customer(
    body: CustomerInput,
    user=Depends(require("customers.create")),
    db: Session = Depends(get_db),
):
    validate_placement(db, user, body, "customers.create")
    row = Customer(tenant_id=user.tenant_id, **body.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return customer_out(row)


@router.patch("/customers/{customer_id}")
def update_customer(
    customer_id: int,
    body: CustomerUpdate,
    user=Depends(require("customers.update")),
    db: Session = Depends(get_db),
):
    clause = scope_clause(db, user, Customer, "customers.update")
    exists = db.scalar(select(Customer.id).where(Customer.id == customer_id, clause))
    if not exists:
        fail(404, "NOT_FOUND", "记录不存在")
    validate_placement(db, user, body, "customers.update")
    result = db.execute(
        update(Customer)
        .where(Customer.id == customer_id, clause, Customer.revision == body.revision)
        .values(**body.model_dump(exclude={"revision"}), revision=Customer.revision + 1)
    )
    if result.rowcount != 1:
        fail(409, "STALE_REVISION", "数据已被其他人修改，请刷新后重试")
    db.commit()
    row = db.get(Customer, customer_id)
    db.refresh(row)
    return customer_out(row)


@router.delete("/customers/{customer_id}", status_code=204)
def delete_customer(
    customer_id: int,
    revision: int = Query(ge=1),
    user=Depends(require("customers.delete")),
    db: Session = Depends(get_db),
):
    clause = scope_clause(db, user, Customer, "customers.delete")
    if not db.scalar(select(Customer.id).where(Customer.id == customer_id, clause)):
        fail(404, "NOT_FOUND", "记录不存在")
    result = db.execute(
        delete(Customer).where(
            Customer.id == customer_id, clause, Customer.revision == revision
        )
    )
    if result.rowcount != 1:
        fail(409, "STALE_REVISION", "数据已被修改，请刷新后重试")
    db.commit()


@router.get("/dashboard")
def dashboard(user=Depends(require("dashboard.read")), db: Session = Depends(get_db)):
    codes = permission_codes(user)
    clause = scope_clause(db, user, Customer, "customers.read")
    visible = db.scalar(select(func.count()).select_from(Customer).where(clause))
    active = db.scalar(
        select(func.count())
        .select_from(Customer)
        .where(clause, Customer.status == "active")
    )
    groups = db.execute(
        select(Department.name, func.count(Customer.id))
        .join(Customer, Customer.department_id == Department.id)
        .where(clause)
        .group_by(Department.name)
        .order_by(func.count(Customer.id).desc())
    ).all()
    user_count = (
        db.scalar(
            select(func.count())
            .select_from(User)
            .where(scope_clause(db, user, User, "users.read"))
        )
        if "users.read" in codes
        else None
    )
    role_count = (
        db.scalar(
            select(func.count())
            .select_from(Role)
            .where(Role.tenant_id == user.tenant_id)
        )
        if "roles.read" in codes
        else len(user.roles)
    )
    audit_clause = AuditLog.tenant_id == user.tenant_id
    if "audit.read" not in codes:
        audit_clause &= AuditLog.actor_id == user.id
    recent = db.scalars(
        select(AuditLog).where(audit_clause).order_by(AuditLog.id.desc()).limit(5)
    ).all()
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    audit_counts = dict(
        db.execute(
            select(AuditLog.status, func.count())
            .where(audit_clause, AuditLog.created_at >= since)
            .group_by(AuditLog.status)
        ).all()
    )
    disabled_users = (
        db.scalar(
            select(func.count())
            .select_from(User)
            .where(scope_clause(db, user, User, "users.read"), User.enabled.is_(False))
        )
        if "users.read" in codes
        else None
    )
    empty_roles = (
        db.scalar(
            select(func.count())
            .select_from(Role)
            .where(
                Role.tenant_id == user.tenant_id,
                ~Role.id.in_(select(user_roles.c.role_id)),
            )
        )
        if "roles.read" in codes
        else None
    )
    return {
        "visible_customers": visible,
        "active_customers": active,
        "visible_users": user_count,
        "role_count": role_count,
        "permission_count": len(codes),
        "scope_labels": list(dict.fromkeys(SCOPES[r.data_scope] for r in user.roles)),
        "departments": [{"name": name, "count": count} for name, count in groups],
        "recent_activity": [audit_out(a) for a in recent],
        "operations": {
            "disabled_users": disabled_users,
            "unassigned_roles": empty_roles,
            "audit_scope": "tenant" if "audit.read" in codes else "self",
            "window_hours": 24,
            "requests": sum(audit_counts.values()),
            "denied": sum(
                count for status, count in audit_counts.items() if 400 <= status < 500
            ),
            "errors": sum(
                count for status, count in audit_counts.items() if status >= 500
            ),
        },
    }


def audit_out(a):
    return {
        "id": a.id,
        "actor_name": a.actor_name,
        "actor_id": a.actor_id,
        "method": a.method,
        "path": a.path,
        "status": a.status,
        "request_id": a.request_id,
        "ip": a.ip,
        "duration_ms": a.duration_ms,
        "permission": a.permission,
        "created_at": a.created_at.isoformat(),
    }


@router.get("/audit-logs", tags=["安全审计"])
def audit_logs(
    q: str = Query(default="", max_length=100),
    result: str | None = Query(default=None, pattern="^(allowed|denied|error)$"),
    hours: int | None = Query(default=None, ge=1, le=168),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
    user=Depends(require("audit.read")),
    db: Session = Depends(get_db),
):
    clause = AuditLog.tenant_id == user.tenant_id
    if hours:
        clause &= AuditLog.created_at >= datetime.now(timezone.utc) - timedelta(
            hours=hours
        )
    if q:
        clause &= (
            AuditLog.actor_name.contains(q, autoescape=True)
            | AuditLog.path.contains(q, autoescape=True)
            | AuditLog.request_id.contains(q, autoescape=True)
        )
    if result == "denied":
        clause &= AuditLog.status >= 400
    elif result == "allowed":
        clause &= AuditLog.status < 400
    elif result == "error":
        clause &= AuditLog.status >= 500
    total = db.scalar(select(func.count()).select_from(AuditLog).where(clause))
    rows = db.scalars(
        select(AuditLog)
        .where(clause)
        .order_by(AuditLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "items": [audit_out(a) for a in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("/authorization/check", tags=["鉴权验证"])
def check_authorization(
    body: CheckInput, user=Depends(current_user), db: Session = Depends(get_db)
):
    perm = db.scalar(select(Permission).where(Permission.code == body.permission_code))
    if not perm:
        fail(422, "INVALID_PERMISSION", "权限标识不存在")
    path = perm.path.replace(":id", str(body.resource_id or 1))
    api_allowed = perm.code in permission_codes(user) and can(user, path, perm.method)
    row_allowed = None
    if (
        api_allowed
        and body.resource_id is not None
        and perm.code in {"customers.detail", "customers.update", "customers.delete"}
    ):
        row_allowed = (
            db.scalar(
                select(Customer.id).where(
                    Customer.id == body.resource_id,
                    scope_clause(db, user, Customer, perm.code),
                )
            )
            is not None
        )
    grants = [
        {"role": r.name, "scope": SCOPES[r.data_scope]}
        for r in user.roles
        if r.tenant_id == user.tenant_id
        and any(p.code == perm.code for p in r.permissions)
    ]
    allowed = api_allowed and row_allowed is not False
    return {
        "allowed": allowed,
        "api_allowed": api_allowed,
        "row_allowed": row_allowed,
        "method": perm.method,
        "path": path,
        "permission": perm.code,
        "grants": grants,
        "tenant_id": user.tenant_id,
        "reason": "接口授权通过，数据位于可访问范围"
        if allowed and row_allowed is True
        else "接口授权通过；实际数据操作仍会执行 SQL 数据范围过滤"
        if allowed
        else "记录不存在或不在当前操作的数据范围"
        if api_allowed
        else "没有授予该接口权限，默认拒绝",
    }
