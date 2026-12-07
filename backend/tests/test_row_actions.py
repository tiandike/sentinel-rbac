from sqlalchemy import select
from app.db import SessionLocal
from app.models import Role, User


def test_readonly_role_has_no_record_mutation_actions(client, login):
    rows = client.get("/api/customers", headers=login("auditor")).json()["items"]
    assert rows and all(
        row["allowed_actions"] == {"detail": True, "update": False, "delete": False}
        for row in rows
    )


def test_mixed_role_actions_follow_operation_specific_sql_scope(client, login):
    with SessionLocal() as db:
        staff = db.scalar(select(User).where(User.username == "staff"))
        staff.roles.append(
            db.scalar(
                select(Role).where(
                    Role.code == "auditor", Role.tenant_id == staff.tenant_id
                )
            )
        )
        staff_id = staff.id
        db.commit()
    rows = client.get("/api/customers?page_size=100", headers=login("staff")).json()[
        "items"
    ]
    assert len(rows) == 24
    assert all(
        row["allowed_actions"]["update"] == (row["owner_id"] == staff_id)
        for row in rows
    )
    assert all(row["allowed_actions"]["detail"] for row in rows)
    assert not any(row["allowed_actions"]["delete"] for row in rows)


def test_staff_record_actions_do_not_include_delete(client, login):
    headers = login("staff")
    rows = client.get("/api/customers", headers=headers).json()["items"]
    assert all(
        row["allowed_actions"] == {"detail": True, "update": True, "delete": False}
        for row in rows
    )
    assert (
        client.delete(
            f"/api/customers/{rows[0]['id']}?revision=1", headers=headers
        ).status_code
        == 403
    )
