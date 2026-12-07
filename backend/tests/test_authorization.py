from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
import jwt
import pytest
from sqlalchemy import select
from app.cache import get_store
from app.config import get_settings
from app.db import SessionLocal
from app.models import AuditLog, Customer, Role, User


def find(model, **kwargs):
    with SessionLocal() as db:
        return db.scalar(select(model).filter_by(**kwargs))


def payload(row):
    return {
        k: row[k]
        for k in (
            "name",
            "industry",
            "contact",
            "status",
            "department_id",
            "owner_id",
            "revision",
        )
    }


def test_unauthenticated_default_deny(client):
    for path in [
        "/api/users",
        "/api/roles",
        "/api/customers",
        "/api/audit-logs",
        "/api/auth/me",
    ]:
        res = client.get(path)
        assert res.status_code == 401
        assert res.json()["error"]["request_id"] == res.headers["X-Request-ID"]


@pytest.mark.parametrize(
    "username,total",
    [
        ("admin", 24),
        ("manager", 16),
        ("staff", 4),
        ("dept", 8),
        ("collaborator", 12),
        ("auditor", 24),
        ("tenant2", 1),
    ],
)
def test_scope_pagination_counts(client, login, username, total):
    headers = login(username)
    res = client.get("/api/customers?page_size=2", headers=headers)
    assert res.status_code == 200
    assert res.json()["total"] == total
    assert len(res.json()["items"]) == min(total, 2)


def test_direct_api_bypass_denied(client, login):
    headers = login("staff")
    assert client.get("/api/roles", headers=headers).status_code == 403
    assert client.get("/api/audit-logs", headers=headers).status_code == 403
    assert client.get("/api/customers/export", headers=headers).status_code == 403


def test_read_permission_does_not_allow_write(client, login):
    headers = login("auditor")
    row = client.get("/api/customers", headers=headers).json()["items"][0]
    assert client.get(f"/api/customers/{row['id']}", headers=headers).status_code == 200
    assert (
        client.patch(
            f"/api/customers/{row['id']}", json=payload(row), headers=headers
        ).status_code
        == 403
    )
    assert (
        client.delete(
            f"/api/customers/{row['id']}?revision=1", headers=headers
        ).status_code
        == 403
    )


def test_idor_record_and_tenant_isolation(client, login):
    staff = find(User, username="staff")
    with SessionLocal() as db:
        other_record = db.scalar(
            select(Customer).where(
                Customer.tenant_id == staff.tenant_id, Customer.owner_id != staff.id
            )
        )
        foreign_record = db.scalar(
            select(Customer).where(Customer.tenant_id != staff.tenant_id)
        )
    for account in ["staff", "admin"]:
        headers = login(account)
        targets = [foreign_record.id] + (
            [other_record.id] if account == "staff" else []
        )
        for target in targets:
            assert (
                client.get(f"/api/customers/{target}", headers=headers).status_code
                == 404
            )
    headers = login("staff")
    target = {
        "name": "越权尝试",
        "industry": "企业服务",
        "contact": "",
        "status": "active",
        "department_id": staff.department_id,
        "owner_id": staff.id,
        "revision": 1,
    }
    assert (
        client.patch(
            f"/api/customers/{other_record.id}", json=target, headers=headers
        ).status_code
        == 404
    )


def test_create_and_transfer_scope_guard(client, login):
    headers = login("staff")
    owner = find(User, username="product")
    data = {
        "name": "越权创建",
        "industry": "企业服务",
        "contact": "",
        "status": "active",
        "department_id": owner.department_id,
        "owner_id": owner.id,
    }
    assert client.post("/api/customers", headers=headers, json=data).status_code == 403
    own = client.get("/api/customers", headers=headers).json()["items"][0]
    assert (
        client.patch(
            f"/api/customers/{own['id']}",
            headers=headers,
            json={**data, "revision": own["revision"]},
        ).status_code
        == 403
    )


def test_multirole_read_scope_cannot_expand_write(client, login):
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.username == "staff"))
        user.roles.append(
            db.scalar(
                select(Role).where(
                    Role.code == "auditor", Role.tenant_id == user.tenant_id
                )
            )
        )
        db.commit()
    headers = login("staff")
    rows = client.get("/api/customers", headers=headers).json()
    assert rows["total"] == 24
    other = next(r for r in rows["items"] if r["owner_id"] != user.id)
    assert (
        client.patch(
            f"/api/customers/{other['id']}", headers=headers, json=payload(other)
        ).status_code
        == 404
    )


def test_csv_export_scope_and_formula_escape(client, login):
    headers = login("manager")
    res = client.get("/api/customers/export", headers=headers)
    assert res.status_code == 200
    assert len(res.text.strip().splitlines()) == 17
    assert "隔离租户" not in res.text
    owner = find(User, username="manager")
    with SessionLocal() as db:
        db.add(
            Customer(
                tenant_id=owner.tenant_id,
                name="=1+1",
                industry="企业服务",
                contact="@malicious",
                department_id=owner.department_id,
                owner_id=owner.id,
            )
        )
        db.commit()
    content = client.get("/api/customers/export", headers=headers).text
    assert "'=1+1" in content and "'@malicious" in content


def test_optimistic_lock_prevents_lost_update(client, login):
    headers = login()
    row = client.get("/api/customers", headers=headers).json()["items"][0]
    updated = client.patch(
        f"/api/customers/{row['id']}",
        headers=headers,
        json={**payload(row), "name": "第一次更新"},
    )
    assert (
        updated.status_code == 200 and updated.json()["revision"] == row["revision"] + 1
    )
    assert (
        client.patch(
            f"/api/customers/{row['id']}",
            headers=headers,
            json={**payload(row), "name": "陈旧更新"},
        ).status_code
        == 409
    )
    assert (
        client.delete(
            f"/api/customers/{row['id']}?revision={row['revision']}", headers=headers
        ).status_code
        == 409
    )


def test_server_does_not_trust_tenant_or_role_fields(client, login):
    headers = login("staff")
    me = client.get("/api/auth/me", headers=headers).json()
    data = {
        "name": "篡改租户",
        "industry": "企业服务",
        "contact": "",
        "status": "active",
        "department_id": me["department_id"],
        "owner_id": me["id"],
        "tenant_id": 2,
    }
    assert client.post("/api/customers", headers=headers, json=data).status_code == 422
    assert (
        client.post(
            "/api/auth/login",
            json={
                "username": "staff",
                "password": "Sentinel@2026",
                "roles": ["super_admin"],
            },
        ).status_code
        == 422
    )


def test_role_change_effective_without_relogin(client, login):
    manager_headers = login("manager")
    admin_headers = login()
    role = next(
        r
        for r in client.get("/api/roles", headers=admin_headers).json()["items"]
        if r["code"] == "business_manager"
    )
    assert (
        client.get("/api/customers/export", headers=manager_headers).status_code == 200
    )
    export_id = next(
        p["id"] for p in role["permissions"] if p["code"] == "customers.export"
    )
    data = {
        k: role[k]
        for k in (
            "name",
            "code",
            "description",
            "data_scope",
            "custom_dept_ids",
            "permission_ids",
            "revision",
        )
    }
    data["permission_ids"].remove(export_id)
    assert (
        client.put(
            f"/api/roles/{role['id']}", headers=admin_headers, json=data
        ).status_code
        == 200
    )
    assert (
        client.get("/api/customers/export", headers=manager_headers).status_code == 403
    )
    assert (
        client.put(
            f"/api/roles/{role['id']}", headers=admin_headers, json=data
        ).status_code
        == 409
    )


def test_protected_roles_self_account_and_dept_cycle(client, login):
    headers = login()
    me = client.get("/api/auth/me", headers=headers).json()
    assert (
        client.delete(f"/api/roles/{me['roles'][0]['id']}", headers=headers).status_code
        == 409
    )
    assert (
        client.patch(
            f"/api/users/{me['id']}",
            headers=headers,
            json={
                "name": me["name"],
                "revision": me["revision"],
                "department_id": me["department_id"],
                "enabled": False,
                "role_ids": [me["roles"][0]["id"]],
            },
        ).status_code
        == 409
    )
    departments = client.get("/api/departments", headers=headers).json()["items"]
    root = next(d for d in departments if d["parent_id"] is None)
    child = next(d for d in departments if d["parent_id"] == root["id"])
    assert (
        client.patch(
            f"/api/departments/{root['id']}",
            headers=headers,
            json={"name": root["name"], "parent_id": child["id"]},
        ).status_code
        == 409
    )


def test_cross_tenant_assignments_rejected(client, login):
    headers = login()
    outside = find(User, username="tenant2")
    data = {
        "username": "newuser",
        "name": "新用户",
        "password": "strong-test-password",
        "department_id": outside.department_id,
        "role_ids": [outside.roles[0].id],
    }
    assert client.post("/api/users", headers=headers, json=data).status_code == 404
    data["department_id"] = find(User, username="admin").department_id
    assert client.post("/api/users", headers=headers, json=data).status_code == 422


def test_disable_user_revokes_existing_access(client, login):
    staff_headers = login("staff")
    admin_headers = login()
    user = find(User, username="staff")
    data = {
        "name": user.name,
        "department_id": user.department_id,
        "role_ids": [r.id for r in user.roles],
        "enabled": False,
        "revision": user.auth_version,
    }
    assert (
        client.patch(
            f"/api/users/{user.id}", headers=admin_headers, json=data
        ).status_code
        == 200
    )
    assert client.get("/api/auth/me", headers=staff_headers).status_code == 401


def test_refresh_rotation_replay_revokes_family(client, login):
    headers = login()
    old = client.cookies.get("sentinel_refresh")
    assert "HttpOnly" in client.post("/api/auth/refresh").headers["set-cookie"]
    new_res = client.post("/api/auth/refresh")
    assert new_res.status_code == 200
    new_headers = {"Authorization": "Bearer " + new_res.json()["access_token"]}
    assert client.get("/api/auth/me", headers=new_headers).status_code == 200
    replay = client.post(
        "/api/auth/refresh", headers={"Cookie": "sentinel_refresh=" + old}
    )
    assert replay.status_code == 401
    assert client.get("/api/auth/me", headers=new_headers).status_code == 401
    assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_refresh_origin_and_logout_revocation(client, login):
    headers = login()
    assert (
        client.post(
            "/api/auth/refresh", headers={"Origin": "https://evil.example"}
        ).status_code
        == 403
    )
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_password_change_revokes_all_sessions(client, login):
    first = login("staff")
    second = login("staff")
    assert (
        client.post(
            "/api/auth/password",
            headers=first,
            json={
                "old_password": "Sentinel@2026",
                "new_password": "new-strong-password",
            },
        ).status_code
        == 204
    )
    assert client.get("/api/auth/me", headers=first).status_code == 401
    assert client.get("/api/auth/me", headers=second).status_code == 401


def test_expired_forged_token_and_login_throttle(client):
    cfg = get_settings()
    claims = {
        "sub": "1",
        "sid": "fake",
        "ver": 1,
        "iat": datetime.now(timezone.utc) - timedelta(hours=1),
        "exp": datetime.now(timezone.utc) - timedelta(minutes=1),
        "iss": cfg.jwt_issuer,
        "aud": "sentinel-api",
        "type": "access",
    }
    for token in [
        "fake.jwt.token",
        jwt.encode(claims, cfg.jwt_secret, algorithm="HS256"),
    ]:
        assert (
            client.get(
                "/api/auth/me", headers={"Authorization": "Bearer " + token}
            ).status_code
            == 401
        )
    statuses = [
        client.post(
            "/api/auth/login",
            json={"username": "missing", "password": "wrong-password"},
        ).status_code
        for _ in range(7)
    ]
    assert statuses == [401] * 6 + [429]


def test_scope_aware_dashboard_and_audit_isolation(client, login):
    staff_headers = login("staff")
    assert (
        client.get("/api/dashboard", headers=staff_headers).json()["visible_customers"]
        == 4
    )
    client.get("/api/roles", headers=staff_headers)
    admin = login()
    logs = client.get("/api/audit-logs?result=denied", headers=admin).json()
    assert any(
        r["status"] == 403
        and r["actor_name"] == "周予安"
        and r["permission"] == "roles.read"
        for r in logs["items"]
    )
    isolated = login("tenant2")
    rows = client.get("/api/audit-logs", headers=isolated).json()["items"]
    assert all(r["actor_name"] == "隔离租户用户" for r in rows)


def test_authorization_lab_checks_real_scope(client, login):
    headers = login("staff")
    invisible = find(Customer, id=1)
    res = client.post(
        "/api/authorization/check",
        headers=headers,
        json={"permission_code": "customers.detail", "resource_id": invisible.id},
    )
    assert (
        res.status_code == 200
        and res.json()["api_allowed"] is True
        and res.json()["row_allowed"] is False
    )
    denied = client.post(
        "/api/authorization/check",
        headers=headers,
        json={"permission_code": "customers.delete", "resource_id": 1},
    ).json()
    assert (
        denied["allowed"] is False
        and denied["api_allowed"] is False
        and denied["row_allowed"] is None
    )


def test_sensitive_validation_and_logs(client):
    secret = "DO-NOT-LOG-THIS-PASSWORD"
    res = client.post(
        "/api/auth/login", json={"username": "!invalid", "password": secret}
    )
    assert res.status_code == 422 and secret not in res.text
    with SessionLocal() as db:
        rows = db.scalars(select(AuditLog)).all()
        assert secret not in str([r.__dict__ for r in rows])


def test_parameterized_search_and_empty_scope(client, login):
    headers = login("staff")
    assert (
        client.get(
            "/api/customers", params={"q": "%' OR 1=1 --"}, headers=headers
        ).json()["total"]
        == 0
    )
    assert (
        client.get(
            "/api/customers", params={"department_id": 99999}, headers=headers
        ).json()["total"]
        == 0
    )


def test_session_rotation_atomic_under_concurrency():
    store = get_store()
    store.set("session:family", json.dumps({"uid": 1, "ver": 1}), 60)
    store.set("refresh:old", "family", 60)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda n: store.rotate("old", f"new{n}", 60), range(2)))
    assert results.count("family") == 1
    assert store.get("session:family") is None  # replay revokes winning token's family
