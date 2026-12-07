from .authorization import SCOPES, permission_codes


def permission_out(p):
    return {
        "id": p.id,
        "code": p.code,
        "name": p.name,
        "group": p.group,
        "path": p.path,
        "method": p.method,
    }


def role_out(r):
    return {
        "id": r.id,
        "name": r.name,
        "code": r.code,
        "description": r.description,
        "data_scope": r.data_scope,
        "scope_label": SCOPES.get(r.data_scope, "未知"),
        "custom_dept_ids": r.custom_dept_ids,
        "built_in": r.built_in,
        "revision": r.revision,
        "permission_ids": [p.id for p in r.permissions],
        "permissions": [permission_out(p) for p in r.permissions],
    }


def user_out(u):
    return {
        "id": u.id,
        "username": u.username,
        "name": u.name,
        "department_id": u.department_id,
        "department_name": u.department.name,
        "enabled": u.enabled,
        "revision": u.auth_version,
        "roles": [
            {
                "id": r.id,
                "name": r.name,
                "code": r.code,
                "data_scope": r.data_scope,
                "scope_label": SCOPES.get(r.data_scope, "未知"),
            }
            for r in u.roles
        ],
        "created_at": u.created_at.isoformat(),
    }


def profile_out(u):
    return {
        **user_out(u),
        "tenant_id": u.tenant_id,
        "tenant_name": u.tenant.name,
        "permissions": permission_codes(u),
        "unrestricted_permissions": sorted(
            {
                permission.code
                for role in u.roles
                if role.tenant_id == u.tenant_id and role.data_scope == "ALL"
                for permission in role.permissions
            }
        ),
        "policy_version": u.tenant.policy_version,
    }


def customer_out(c):
    return {
        "id": c.id,
        "name": c.name,
        "industry": c.industry,
        "contact": c.contact,
        "status": c.status,
        "department_id": c.department_id,
        "department_name": c.department.name,
        "owner_id": c.owner_id,
        "owner_name": c.owner.name,
        "revision": c.revision,
        "created_at": c.created_at.isoformat(),
    }
