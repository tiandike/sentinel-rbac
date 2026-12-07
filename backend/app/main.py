import sys
import time
import uuid
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from loguru import logger
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as StarletteHTTPException
from .cache import get_store
from .config import get_settings
from .db import SessionLocal
from .models import AuditLog
from .routes_admin import router as admin_router
from .routes_auth import router as auth_router
from .routes_business import router as business_router

cfg = get_settings()
if hasattr(sys.stdout, "reconfigure"):
    # Windows pipes may default to GBK, which cannot encode JSON log metadata/icons.
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
logger.remove()
logger.add(
    sys.stdout, serialize=True, level=cfg.log_level, backtrace=False, diagnose=False
)
app = FastAPI(
    title="Sentinel · 企业权限平台",
    version="1.5.0",
    description="Casbin 接口鉴权、SQL 数据范围与租户隔离。所有管理及业务接口默认拒绝。",
    docs_url="/docs" if cfg.app_env != "production" else None,
    openapi_url="/openapi.json" if cfg.app_env != "production" else None,
    redoc_url=None,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=cfg.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["X-Request-ID"],
)


def error_response(request, status, code, message, **extra):
    return JSONResponse(
        status_code=status,
        content={
            "error": {
                "code": code,
                "message": message,
                "request_id": getattr(request.state, "request_id", ""),
                **extra,
            }
        },
    )


@app.exception_handler(HTTPException)
@app.exception_handler(StarletteHTTPException)
async def http_error(request, exc):
    detail = (
        exc.detail
        if isinstance(exc.detail, dict)
        else {"code": "HTTP_ERROR", "message": str(exc.detail)}
    )
    return error_response(request, exc.status_code, detail["code"], detail["message"])


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    # Never echo input values: validation bodies may contain passwords.
    fields = [
        {"field": ".".join(str(x) for x in e["loc"]), "message": e["msg"]}
        for e in exc.errors()
    ]
    return error_response(
        request, 422, "VALIDATION_ERROR", "输入内容不符合要求", fields=fields
    )


@app.exception_handler(IntegrityError)
async def integrity_error(request, exc):
    return error_response(request, 409, "CONFLICT", "记录已存在或仍被其他数据引用")


def write_audit(values):
    with SessionLocal() as db:
        db.add(AuditLog(**values))
        db.commit()


@app.middleware("http")
async def request_context(request: Request, call_next):
    started = time.perf_counter()
    request.state.request_id = uuid.uuid4().hex
    try:
        response = await call_next(request)
    except Exception as exc:
        # Exception class only: database errors can contain credentials in parameters.
        logger.bind(
            request_id=request.state.request_id, error_type=type(exc).__name__
        ).error("request_failed")
        response = error_response(
            request, 500, "INTERNAL_ERROR", "服务暂时异常，请凭请求编号联系管理员"
        )
    elapsed = round((time.perf_counter() - started) * 1000)
    response.headers["X-Request-ID"] = request.state.request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    actor = getattr(request.state, "actor", {})
    values = dict(
        tenant_id=actor.get("tenant_id"),
        actor_id=actor.get("id"),
        actor_name=actor.get("name", "anonymous"),
        method=request.method,
        path=request.url.path[:240],
        status=response.status_code,
        request_id=request.state.request_id,
        ip=(request.client.host if request.client else "unknown")[:64],
        duration_ms=elapsed,
        permission=getattr(request.state, "permission", ""),
    )
    logger.bind(**values).info("http_request")
    if request.url.path.startswith("/api/") and request.url.path not in {
        "/api/audit-logs",
        "/api/auth/me",
    }:
        try:
            await run_in_threadpool(write_audit, values)
        except Exception as exc:
            logger.bind(
                request_id=request.state.request_id, error_type=type(exc).__name__
            ).error("audit_persistence_failed")
    return response


@app.get("/health", tags=["健康检查"])
def health():
    return {"status": "ok", "version": "1.5.0"}


@app.get("/ready", tags=["健康检查"])
def ready():
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
        get_store().ping()
    except Exception:
        return JSONResponse(status_code=503, content={"status": "not_ready"})
    return {
        "status": "ready",
        "database": "sqlite-development"
        if cfg.database_url.startswith("sqlite")
        else "mysql",
        "session_store": cfg.cache_backend,
        "environment": cfg.app_env,
    }


app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(business_router)
