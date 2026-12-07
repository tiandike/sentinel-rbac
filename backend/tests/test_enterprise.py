from datetime import datetime, timedelta, timezone
from sqlalchemy import select
import pytest
from app.db import SessionLocal
from app.models import AuditLog, Department, Permission, Role, User
from test_authorization import find


def member_payload(user, **changes):
    return {
        "name": user.name,
        "department_id": user.department_id,
        "role_ids": [role.id for role in user.roles],
        "enabled": user.enabled,
        "revision": user.auth_version,
        **changes,
    }


def test_member_revision_prevents_lost_role_and_status_changes(client, login):
    headers = login()
    member = find(User, username="staff")
    original = member_payload(member)
    readonly = find(Role, code="auditor")
    saved = client.patch(
        f"/api/users/{member.id}",
        headers=headers,
        json={**original, "name": "并发保护专员", "role_ids": [readonly.id]},
    )
    assert (
        saved.status_code == 200
        and saved.json()["revision"] == original["revision"] + 1
    )
    stale = client.patch(
        f"/api/users/{member.id}", headers=headers, json={**original, "enabled": False}
    )
    assert (
        stale.status_code == 409 and stale.json()["error"]["code"] == "STALE_REVISION"
    )
    latest = client.get(f"/api/users?user_id={member.id}", headers=headers).json()[
        "items"
    ][0]
    assert latest["name"] == "并发保护专员" and latest["enabled"] is True
    assert [role["id"] for role in latest["roles"]] == [readonly.id]


def test_member_revision_is_required_and_password_change_invalidates_drafts(
    client, login
):
    admin = login()
    member = find(User, username="staff")
    payload = member_payload(member)
    missing = {key: value for key, value in payload.items() if key != "revision"}
    assert (
        client.patch(f"/api/users/{member.id}", headers=admin, json=missing).status_code
        == 422
    )
    staff = login("staff")
    assert (
        client.post(
            "/api/auth/password",
            headers=staff,
            json={
                "old_password": "Sentinel@2026",
                "new_password": "ChangedPassword@2026",
            },
        ).status_code
        == 204
    )
    stale = client.patch(f"/api/users/{member.id}", headers=admin, json=payload)
    assert (
        stale.status_code == 409 and stale.json()["error"]["code"] == "STALE_REVISION"
    )


def test_member_filters_and_status_summary_stay_inside_operation_scope(client, login):
    with SessionLocal() as db:
        staff = db.scalar(select(User).where(User.username == "staff"))
        staff.enabled = False
        db.commit()
    role = find(Role, code="business_staff")
    outside = find(User, username="tenant2")
    headers = login("manager")
    filtered = client.get(
        f"/api/users?role_id={role.id}&enabled=false", headers=headers
    ).json()
    assert [row["username"] for row in filtered["items"]] == ["staff"]
    assert filtered["total"] == 1 and filtered["summary"] == {
        "all": 2,
        "enabled": 1,
        "disabled": 1,
    }
    hidden = client.get(f"/api/users?user_id={outside.id}", headers=headers).json()
    assert hidden["items"] == [] and hidden["summary"] == {
        "all": 0,
        "enabled": 0,
        "disabled": 0,
    }
    assert client.get("/api/users?enabled=invalid", headers=headers).status_code == 422


def test_member_actions_do_not_expand_with_a_broad_read_role(client, login):
    with SessionLocal() as db:
        staff = db.scalar(select(User).where(User.username == "staff"))
        permissions = db.scalars(
            select(Permission).where(
                Permission.code.in_(["users.read", "users.update"])
            )
        ).all()
        staff.roles.extend(
            [
                Role(
                    tenant_id=staff.tenant_id,
                    name="全量成员只读",
                    code="people_reader",
                    data_scope="ALL",
                    permissions=[p for p in permissions if p.code == "users.read"],
                ),
                Role(
                    tenant_id=staff.tenant_id,
                    name="本人维护",
                    code="people_self_writer",
                    data_scope="SELF",
                    permissions=[p for p in permissions if p.code == "users.update"],
                ),
            ]
        )
        db.commit()
    rows = client.get("/api/users?page_size=100", headers=login("staff")).json()[
        "items"
    ]
    assert len(rows) == 8 and not any(row["allowed_actions"]["update"] for row in rows)
    admin_rows = client.get("/api/users?page_size=100", headers=login()).json()["items"]
    assert (
        next(row for row in admin_rows if row["username"] == "admin")[
            "allowed_actions"
        ]["update"]
        is False
    )
    assert (
        next(row for row in admin_rows if row["username"] == "staff")[
            "allowed_actions"
        ]["update"]
        is True
    )


def test_role_impact_counts_active_members_within_the_tenant(client, login):
    with SessionLocal() as db:
        staff = db.scalar(select(User).where(User.username == "staff"))
        staff.enabled = False
        db.commit()
    roles = client.get("/api/roles", headers=login()).json()["items"]
    business = next(role for role in roles if role["code"] == "business_staff")
    assert business["member_count"] == 3 and business["enabled_member_count"] == 2
    assert len(roles) == 6


def seed_audit(db, actor, path, status, hours=0):
    db.add(
        AuditLog(
            tenant_id=actor.tenant_id,
            actor_id=actor.id,
            actor_name=actor.name,
            method="GET",
            path=path,
            status=status,
            request_id=f"enterprise-{actor.id}-{status}-{hours}",
            ip="127.0.0.1",
            duration_ms=1,
            permission="customers.read",
            created_at=datetime.now(timezone.utc) - timedelta(hours=hours),
        )
    )


def test_operations_counts_use_actor_scope_and_a_real_time_window(client, login):
    with SessionLocal() as db:
        staff = db.scalar(select(User).where(User.username == "staff"))
        other = db.scalar(select(User).where(User.username == "product"))
        foreign = db.scalar(select(User).where(User.username == "tenant2"))
        seed_audit(db, staff, "/ops-staff", 403)
        seed_audit(db, staff, "/ops-old", 500, 25)
        seed_audit(db, other, "/ops-team", 503)
        seed_audit(db, foreign, "/ops-foreign", 503)
        db.commit()
    own = client.get("/api/dashboard", headers=login("staff")).json()["operations"]
    assert own["audit_scope"] == "self" and own["denied"] == 1 and own["errors"] == 0
    assert own["disabled_users"] is None and own["unassigned_roles"] is None
    team = client.get("/api/dashboard", headers=login()).json()["operations"]
    assert (
        team["audit_scope"] == "tenant" and team["denied"] == 1 and team["errors"] == 1
    )


def test_audit_time_and_server_error_filters_never_include_other_tenants(client, login):
    with SessionLocal() as db:
        actor = db.scalar(select(User).where(User.username == "staff"))
        foreign = db.scalar(select(User).where(User.username == "tenant2"))
        seed_audit(db, actor, "/enterprise-window-denied", 403)
        seed_audit(db, actor, "/enterprise-window-current", 503)
        seed_audit(db, actor, "/enterprise-window-old", 503, 25)
        seed_audit(db, foreign, "/enterprise-window-foreign", 503)
        db.commit()
    headers = login()
    response = client.get(
        "/api/audit-logs?q=enterprise-window&hours=24&result=error", headers=headers
    ).json()
    assert (
        response["total"] == 1
        and response["items"][0]["path"] == "/enterprise-window-current"
    )
    all_time = client.get(
        "/api/audit-logs?q=enterprise-window&result=error", headers=headers
    ).json()
    assert all_time["total"] == 2
    assert client.get("/api/audit-logs?hours=169", headers=headers).status_code == 422


@pytest.mark.parametrize(
    "operation",
    [
        "roles.update",
        "roles.delete",
        "departments.create",
        "departments.update",
        "departments.delete",
    ],
)
def test_structural_changes_require_all_scope_for_the_exact_operation(
    client, login, operation
):
    with SessionLocal() as db:
        actor = db.scalar(select(User).where(User.username == "staff"))
        create = db.scalar(select(Permission).where(Permission.code == "roles.create"))
        actual = db.scalar(select(Permission).where(Permission.code == operation))
        actor.roles.extend(
            [
                Role(
                    tenant_id=actor.tenant_id,
                    name="全量新建授权",
                    code="global_create_only",
                    data_scope="ALL",
                    permissions=[create],
                ),
                Role(
                    tenant_id=actor.tenant_id,
                    name="本人配置授权",
                    code="self_structure_only",
                    data_scope="SELF",
                    permissions=[actual],
                ),
            ]
        )
        role = Role(
            tenant_id=actor.tenant_id,
            name="空测试角色",
            code="empty_structure_test",
            data_scope="SELF",
            permissions=[],
        )
        department = Department(
            tenant_id=actor.tenant_id, name="空测试部门", parent_id=None
        )
        db.add_all([role, department])
        db.commit()
        role_id = role.id
        department_id = department.id
    headers = login("staff")
    profile = client.get("/api/auth/me", headers=headers).json()
    assert "roles.create" in profile["unrestricted_permissions"]
    assert operation not in profile["unrestricted_permissions"]
    assert operation in profile["permissions"]
    if operation == "roles.update":
        response = client.put(
            f"/api/roles/{role_id}",
            headers=headers,
            json={
                "name": "被覆盖的角色",
                "code": "empty_structure_test",
                "description": "",
                "data_scope": "SELF",
                "custom_dept_ids": [],
                "permission_ids": [],
                "revision": 1,
            },
        )
    elif operation == "roles.delete":
        response = client.delete(f"/api/roles/{role_id}", headers=headers)
    elif operation == "departments.create":
        response = client.post(
            "/api/departments",
            headers=headers,
            json={"name": "不应创建的部门", "parent_id": None},
        )
    elif operation == "departments.update":
        response = client.patch(
            f"/api/departments/{department_id}",
            headers=headers,
            json={"name": "不应修改的部门", "parent_id": None},
        )
    else:
        response = client.delete(f"/api/departments/{department_id}", headers=headers)
    assert (
        response.status_code == 403
        and response.json()["error"]["code"] == "ADMIN_SCOPE_DENIED"
    )
