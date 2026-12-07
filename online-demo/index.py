"""Private server-to-server adapter; the unchanged FastAPI app enforces all permissions.

Cloudflare stores each visitor's DB and refresh-session state. Vercel only computes
one native request against a restored snapshot; /tmp is never the source of truth.
"""
import asyncio
import base64
import hmac
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import time

import httpx
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))
# Local source checkout and packaged deployment have different layouts.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
DB_PATH = Path(tempfile.gettempdir()) / f"sentinel-demo-{os.getpid()}.sqlite3"
os.environ.update(
    APP_ENV="development", DATABASE_URL=f"sqlite:///{DB_PATH.as_posix()}",
    CACHE_BACKEND="memory", COOKIE_SECURE="true", DEMO_PASSWORD="Sentinel@2026",
    LOG_LEVEL="WARNING",
)
from app.cache import get_store  # noqa: E402
from app.db import Base, engine  # noqa: E402
from app.main import app as native_app  # noqa: E402
from app.seed import seed  # noqa: E402

app = FastAPI(docs_url=None, openapi_url=None, redoc_url=None)
LOCK = threading.Lock()
MAX_DB = 1_000_000
SEED_SNAPSHOT = None


class NativeRequest(BaseModel):
    method: str
    path: str = Field(max_length=2048)
    headers: dict[str, str] = Field(default_factory=dict)
    body_base64: str = Field(default="", max_length=350_000)


class Envelope(BaseModel):
    request: NativeRequest
    database_base64: str | None = Field(default=None, max_length=1_400_000)
    cache: dict = Field(default_factory=dict)


async def native_request(request):
    allowed_headers = {"authorization", "cookie", "content-type", "origin"}
    headers = {k.lower(): v for k, v in request.headers.items() if k.lower() in allowed_headers}
    transport = httpx.ASGITransport(app=native_app, client=("demo-browser", 0))
    async with httpx.AsyncClient(transport=transport, base_url="https://sentinel.internal") as client:
        response = await client.request(
            request.method, request.path, headers=headers,
            content=base64.b64decode(request.body_base64, validate=True),
        )
    # Expose the actual runtime without claiming MySQL/Redis production deployment.
    if request.path == "/ready" and response.status_code == 200:
        data = response.json()
        data.update(environment="public-demo", session_store="durable-object")
        response = httpx.Response(200, json=data)
    return response


def restore(raw):
    engine.dispose()
    DB_PATH.write_bytes(raw)


@app.post("/gateway")
def gateway(envelope: Envelope, x_demo_key: str = Header(default="")):
    key = os.environ.get("DEMO_GATEWAY_KEY", "")
    if not key or not hmac.compare_digest(key, x_demo_key):
        raise HTTPException(403, "Private demo gateway")
    request = envelope.request
    if request.method not in {"GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"} or not (
        request.path.startswith("/api/") or request.path in {"/ready", "/health"}
    ) or "#" in request.path or "\\" in request.path:
        raise HTTPException(400, "Unsupported request")
    # A process-wide lock covers restore, API execution, audit and snapshot. It also
    # serializes different ASGI event loops, preventing cross-visitor state leakage.
    with LOCK:
        global SEED_SNAPSHOT
        try:
            if SEED_SNAPSHOT is None:
                restore(b"")
                Base.metadata.create_all(engine)
                seed()
                engine.dispose()
                SEED_SNAPSHOT = DB_PATH.read_bytes()
            raw = base64.b64decode(envelope.database_base64, validate=True) if envelope.database_base64 else SEED_SNAPSHOT
            if len(raw) > MAX_DB or not raw.startswith(b"SQLite format 3\x00"):
                raise ValueError("Invalid database")
            restore(raw)
            get_store().data = {k: v for k, v in envelope.cache.items() if len(v) == 2 and v[1] > time.time()}
            response = asyncio.run(native_request(request))
            engine.dispose()
            # Keep the synthetic workspace bounded; no real audit records are stored here.
            with sqlite3.connect(DB_PATH) as connection:
                connection.execute("DELETE FROM audit_logs WHERE id NOT IN (SELECT id FROM audit_logs ORDER BY id DESC LIMIT 500)")
            snapshot = DB_PATH.read_bytes()
            if len(snapshot) > MAX_DB:
                raise HTTPException(413, "Demo workspace full; restart the demo")
            return {
                "database_base64": base64.b64encode(snapshot).decode(),
                "cache": {k: v for k, v in get_store().data.items() if v[1] > time.time()},
                "response": {
                    "status": response.status_code,
                    "headers": [(k, v) for k, v in response.headers.multi_items() if k in {
                        "content-type", "content-disposition", "set-cookie", "x-request-id",
                    }],
                    "body_base64": base64.b64encode(response.content).decode(),
                },
            }
        except (ValueError, TypeError, KeyError) as error:
            raise HTTPException(400, "Invalid demo envelope") from error
        finally:
            engine.dispose()
            get_store().data = {}
