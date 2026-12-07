"""Read/denied-write smoke check against the running local demo, with log/audit correlation."""

import json
import sys
import time
from pathlib import Path
import httpx
from sqlalchemy import select

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "backend"))
from app.config import get_settings
from app.db import SessionLocal
from app.models import AuditLog

cfg = get_settings()
if cfg.app_env == "production" or not cfg.demo_password:
    raise SystemExit("This smoke check is only for the explicit local demo")
summary = {}
with httpx.Client(
    base_url="http://127.0.0.1:8000",
    headers={"Origin": "http://127.0.0.1:5173"},
    timeout=10,
) as client:
    ready = client.get("/ready")
    assert ready.status_code == 200
    summary["dependencies"] = ready.json()
    res = client.post(
        "/api/auth/login", json={"username": "staff", "password": cfg.demo_password}
    )
    assert res.status_code == 200
    staff = {"Authorization": "Bearer " + res.json()["access_token"]}
    visible = client.get("/api/customers", headers=staff)
    assert visible.status_code == 200 and visible.json()["total"] == 4
    assert client.get("/api/customers/1", headers=staff).status_code == 404
    assert client.get("/api/customers/2", headers=staff).status_code == 200
    blocked = client.delete("/api/customers/2?revision=1", headers=staff)
    assert blocked.status_code == 403
    request_id = blocked.headers["X-Request-ID"]
    assert client.get("/api/customers/export", headers=staff).status_code == 403
    admin_login = client.post(
        "/api/auth/login", json={"username": "admin", "password": cfg.demo_password}
    )
    assert admin_login.status_code == 200
    admin = {"Authorization": "Bearer " + admin_login.json()["access_token"]}
    created = client.get(
        "/api/customers", params={"q": "浏览器验收客户"}, headers=admin
    )
    assert created.status_code == 200 and created.json()["total"] == 1
    summary["browser_created_customer_persisted"] = True
    summary["staff_visible_customers"] = 4
    summary["foreign_detail_status"] = 404
    summary["own_detail_status"] = 200
    summary["own_delete_status"] = blocked.status_code
    summary["export_status"] = 403
    with SessionLocal() as db:
        row = db.scalar(select(AuditLog).where(AuditLog.request_id == request_id))
        assert row and row.status == 403 and row.permission == "customers.delete"
        summary["audit_request_id_correlated"] = True
    # A redirected Windows pipe can expose only part of its latest output chunk.
    # Bound the wait and make read-only health requests to drain that pipe; a
    # matching complete record is still required, never inferred from audit alone.
    for attempt in range(10):
        lines = (
            (root / "artifacts" / "api.stdout.jsonl")
            .read_text(encoding="utf-8")
            .splitlines(keepends=True)
        )
        logs = [
            json.loads(line) for line in lines if line.endswith("\n") and line.strip()
        ]
        if any(log["record"]["extra"].get("request_id") == request_id for log in logs):
            break
        assert client.get("/health").status_code == 200
        time.sleep(0.1)
    assert any(log["record"]["extra"].get("request_id") == request_id for log in logs)
    assert any(log["record"]["extra"].get("actor_name") == "周予安" for log in logs)
    assert "UnicodeEncodeError" not in (
        root / "artifacts" / "api.stderr.log"
    ).read_text(encoding="utf-8")
    summary["utf8_structured_log_correlated"] = True
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me", headers=admin).status_code == 401
    summary["logout_revokes_access"] = True
target = root / "artifacts" / "live-verification.json"
target.write_text(
    json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
)
print(json.dumps(summary, ensure_ascii=True))
