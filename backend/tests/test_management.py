import re
import pytest
from fastapi.routing import APIRoute
from pydantic import ValidationError
from sqlalchemy import select
from app.config import Settings
from app.db import SessionLocal
from app.routes_admin import router as admin_router
from app.routes_business import router as business_router
from app.models import Permission, Role, User
from app.seed import PERMISSIONS
from test_authorization import find


def role_payload(**overrides):
    return {
        "name": "验收角色",
        "code": "review_reader",
        "description": "测试授权",
        "data_scope": "SELF",
        "custom_dept_ids": [],
        "permission_ids": [],
        **overrides,
    }


def test_complete_management_flow(client, login):
    headers = login()
    read = find(Permission, code="customers.read")
    created = client.post(
        "/api/roles", headers=headers, json=role_payload(permission_ids=[read.id])
    )
    assert created.status_code == 201
    role_id = created.json()["id"]
    admin = find(User, username="admin")
    user = client.post(
        "/api/users",
        headers=headers,
        json={
            "username": "new_reviewer",
            "name": "验收同事",
            "password": "StrongPassword@2026",
            "department_id": admin.department_id,
            "role_ids": [role_id],
        },
    )
    assert user.status_code == 201
    assert client.delete(f"/api/roles/{role_id}", headers=headers).status_code == 409
    member = client.post(
        "/api/auth/login",
        json={"username": "new_reviewer", "password": "StrongPassword@2026"},
    )
    assert member.status_code == 200
    member_headers = {"Authorization": "Bearer " + member.json()["access_token"]}
    assert client.get("/api/customers", headers=member_headers).json()["total"] == 0
    assert client.get("/api/roles", headers=member_headers).status_code == 403
    empty = client.post(
        "/api/roles", headers=headers, json=role_payload(code="empty_role")
    )
    assert empty.status_code == 201
    assert (
        client.delete(f"/api/roles/{empty.json()['id']}", headers=headers).status_code
        == 204
    )


def test_restricted_admin_cannot_delegate_larger_data_scope(client, login):
    with SessionLocal() as db:
        actor = db.scalar(select(User).where(User.username == "staff"))
        codes = ["roles.create", "customers.read"]
        grants = db.scalars(select(Permission).where(Permission.code.in_(codes))).all()
        # Separate ALL administrative grant + SELF business grant.
        actor.roles.append(
            Role(
                tenant_id=actor.tenant_id,
                name="有限授权管理员",
                code="limited_admin",
                data_scope="ALL",
                permissions=[p for p in grants if p.code == "roles.create"],
            )
        )
        db.commit()
    headers = login("staff")
    permission = find(Permission, code="customers.read")
    res = client.post(
        "/api/roles",
        headers=headers,
        json=role_payload(data_scope="ALL", permission_ids=[permission.id]),
    )
    assert res.status_code == 403 and res.json()["error"]["code"] == "DELEGATION_DENIED"


def test_user_creation_respects_operation_scope(client, login):
    with SessionLocal() as db:
        actor = db.scalar(select(User).where(User.username == "staff"))
        grant = db.scalar(select(Permission).where(Permission.code == "users.create"))
        actor.roles.append(
            Role(
                tenant_id=actor.tenant_id,
                name="部门人事",
                code="limited_people",
                data_scope="DEPT",
                permissions=[grant],
            )
        )
        db.commit()
    headers = login("staff")
    other = find(User, username="product")
    data = {
        "username": "scope_break",
        "name": "范围测试",
        "password": "StrongPassword@2026",
        "department_id": other.department_id,
        "role_ids": [actor.roles[0].id],
    }
    res = client.post("/api/users", headers=headers, json=data)
    assert res.status_code == 403 and res.json()["error"]["code"] == "DATA_SCOPE_DENIED"


def test_user_department_move_requires_customer_transfer(client, login):
    headers = login()
    user = find(User, username="staff")
    other = find(User, username="product")
    data = {
        "revision": user.auth_version,
        "name": user.name,
        "department_id": other.department_id,
        "role_ids": [r.id for r in user.roles],
        "enabled": True,
    }
    res = client.patch(f"/api/users/{user.id}", headers=headers, json=data)
    assert (
        res.status_code == 409 and res.json()["error"]["code"] == "USER_HAS_CUSTOMERS"
    )


def test_empty_and_foreign_custom_scope_are_rejected(client, login):
    headers = login()
    assert (
        client.post(
            "/api/roles", headers=headers, json=role_payload(data_scope="CUSTOM")
        ).status_code
        == 422
    )
    outside = find(User, username="tenant2")
    assert (
        client.post(
            "/api/roles",
            headers=headers,
            json=role_payload(
                data_scope="CUSTOM", custom_dept_ids=[outside.department_id]
            ),
        ).status_code
        == 422
    )


def test_password_spaces_preserved_and_usernames_normalized(client, login):
    headers = login()
    admin = find(User, username="admin")
    role = find(Role, code="business_staff")
    secret = "  PasswordWithSpaces@2026  "
    res = client.post(
        "/api/users",
        headers=headers,
        json={
            "username": "MixedCase",
            "name": "空格密码",
            "password": secret,
            "department_id": admin.department_id,
            "role_ids": [role.id],
        },
    )
    assert res.status_code == 201 and res.json()["username"] == "mixedcase"
    assert (
        client.post(
            "/api/auth/login", json={"username": "MIXEDCASE", "password": secret}
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/auth/login",
            json={"username": "mixedcase", "password": secret.strip()},
        ).status_code
        == 401
    )


def test_every_business_route_has_registered_method_and_guard():
    registered = {(path, method) for _, _, _, path, method in PERMISSIONS}
    checked = set()
    # Inspect the owning routers: newer FastAPI lazily wraps included routers on app.routes.
    for route in [*admin_router.routes, *business_router.routes]:
        if (
            not isinstance(route, APIRoute)
            or not route.path.startswith("/api/")
            or route.path.startswith("/api/auth/")
            or route.path == "/api/authorization/check"
        ):
            continue
        pattern = re.sub(r"\{[^}]+\}", ":id", route.path)
        for method in route.methods:
            assert (pattern, method) in registered, (
                f"Missing permission: {method} {pattern}"
            )
            checked.add((pattern, method))
        assert any(
            d.call.__name__ == "dependency" for d in route.dependant.dependencies
        ), f"Missing server guard: {route.path}"
    assert checked == registered and len(checked) == 20


def test_production_rejects_development_backends():
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            cache_backend="memory",
            cookie_secure=True,
            jwt_secret="x" * 48,
            demo_password=None,
        )
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            cache_backend="redis",
            database_url="sqlite:///test.db",
            cookie_secure=True,
            jwt_secret="x" * 48,
            demo_password=None,
        )


def test_login_origin_guard_and_standard_errors(client):
    assert (
        client.post(
            "/api/auth/login",
            headers={"Origin": "https://evil.example"},
            json={"username": "admin", "password": "Sentinel@2026"},
        ).status_code
        == 403
    )
    res = client.get("/api/does-not-exist")
    assert res.status_code == 404 and "request_id" in res.json()["error"]


def test_department_create_rename_delete(client, login):
    headers = login()
    res = client.post(
        "/api/departments",
        headers=headers,
        json={
            "name": "验收空部门",
            "parent_id": find(User, username="admin").department_id,
        },
    )
    assert res.status_code == 201
    item_id = res.json()["id"]
    assert (
        client.patch(
            f"/api/departments/{item_id}",
            headers=headers,
            json={"name": "验收部门更名", "parent_id": None},
        ).status_code
        == 200
    )
    assert (
        client.delete(f"/api/departments/{item_id}", headers=headers).status_code == 204
    )


def test_empty_database_bootstrap_has_no_demo_data(client):
    from app.bootstrap_admin import bootstrap
    from app.db import Base, engine
    from app.models import Customer
    from sqlalchemy import func

    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    bootstrap("正式验收企业", "first_admin", "首次管理员", "UniquePassword@2026")
    res = client.post(
        "/api/auth/login",
        json={"username": "first_admin", "password": "UniquePassword@2026"},
    )
    assert res.status_code == 200
    assert len(res.json()["user"]["permissions"]) == 20
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(User)) == 1
        assert db.scalar(select(func.count()).select_from(Customer)) == 0
    with pytest.raises(RuntimeError):
        bootstrap("重复企业", "second_admin", "重复管理员", "AnotherPassword@2026")
