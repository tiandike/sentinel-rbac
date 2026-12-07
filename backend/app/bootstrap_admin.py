"""Interactive bootstrap for an empty deployment. No demo accounts or sample records."""

import argparse
import getpass
from sqlalchemy import select
from .db import SessionLocal
from .models import Department, Permission, Role, Tenant, User
from .schemas import UserCreate
from .security import passwords
from .seed import PERMISSIONS


def bootstrap(tenant_name, username, name, password):
    # Reuse password/account validation, without passing a plaintext password through argv.
    validated = UserCreate(
        username=username, name=name, password=password, department_id=1, role_ids=[1]
    )
    with SessionLocal() as db:
        if db.scalar(select(Tenant.id).limit(1)):
            raise RuntimeError("Bootstrap is only allowed on an empty database")
        tenant = Tenant(name=tenant_name)
        db.add(tenant)
        db.flush()
        dept = Department(tenant_id=tenant.id, name=tenant_name)
        db.add(dept)
        db.flush()
        permissions = [
            Permission(code=c, name=n, group=g, path=p, method=m)
            for c, n, g, p, m in PERMISSIONS
        ]
        role = Role(
            tenant_id=tenant.id,
            name="超级管理员",
            code="super_admin",
            description="系统保护角色",
            data_scope="ALL",
            built_in=True,
            permissions=permissions,
        )
        db.add(
            User(
                tenant_id=tenant.id,
                department_id=dept.id,
                username=validated.username,
                name=validated.name,
                password_hash=passwords.hash(validated.password),
                roles=[role],
            )
        )
        db.commit()
    print("Created enterprise and protected administrator. No demo data was inserted.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Create the first enterprise administrator in an empty database"
    )
    parser.add_argument("--tenant", required=True)
    parser.add_argument("--username", required=True)
    parser.add_argument("--name", required=True)
    args = parser.parse_args()
    password = getpass.getpass("Initial password (10+ characters): ")
    confirm = getpass.getpass("Confirm password: ")
    if password != confirm:
        raise SystemExit("Passwords do not match")
    if not 2 <= len(args.tenant.strip()) <= 80:
        raise SystemExit("Enterprise name must contain 2–80 characters")
    bootstrap(args.tenant.strip(), args.username, args.name, password)
