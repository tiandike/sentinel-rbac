import json
import secrets
from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from .cache import digest, get_store
from .config import get_settings
from .db import get_db
from .errors import fail
from .models import User
from .presenters import profile_out
from .schemas import Login, PasswordChange
from .security import (
    DUMMY_HASH,
    create_session,
    current_user,
    issue_access,
    passwords,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["认证与会话"])
COOKIE = "sentinel_refresh"


def set_cookie(response, token):
    response.set_cookie(
        COOKIE,
        token,
        max_age=get_settings().refresh_days * 86400,
        httponly=True,
        secure=get_settings().cookie_secure,
        samesite="strict",
        path="/api/auth",
    )


def check_origin(request):
    # Refresh/logout rely on HttpOnly cookie: require an allowed browser Origin.
    origin = request.headers.get("origin")
    if origin not in get_settings().cors_origins:
        fail(403, "ORIGIN_DENIED", "请求来源不受信任")


@router.post("/login")
def login(
    body: Login, request: Request, response: Response, db: Session = Depends(get_db)
):
    if request.headers.get("origin"):
        check_origin(request)
    ip = request.client.host if request.client else "unknown"
    if get_store().hit("login-ip:" + digest(ip), 600) > 60:
        fail(429, "LOGIN_RATE_LIMIT", "当前来源登录尝试过于频繁，请稍后重试")
    key = "login:" + digest(ip + ":" + body.username.lower())
    if get_store().hit(key, 600) > 6:
        fail(429, "LOGIN_RATE_LIMIT", "登录尝试过于频繁，请十分钟后重试")
    user = db.scalar(select(User).where(User.username == body.username))
    valid = verify_password(body.password, user.password_hash if user else DUMMY_HASH)
    if not user or not valid or not user.enabled:
        fail(401, "BAD_CREDENTIALS", "账号或密码错误，或账号已停用")
    get_store().delete(key)
    request.state.actor = {
        "id": user.id,
        "name": user.name,
        "tenant_id": user.tenant_id,
    }
    sid, refresh = create_session(user)
    set_cookie(response, refresh)
    return {
        "access_token": issue_access(user, sid),
        "token_type": "bearer",
        "expires_in": get_settings().access_minutes * 60,
        "user": profile_out(user),
    }


@router.post("/refresh")
def refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    check_origin(request)
    old = request.cookies.get(COOKIE)
    if not old or len(old) > 200:
        fail(401, "INVALID_REFRESH", "登录已过期")
    new = secrets.token_urlsafe(48)
    sid = get_store().rotate(
        digest(old), digest(new), get_settings().refresh_days * 86400
    )
    if not sid:
        fail(401, "INVALID_REFRESH", "刷新凭证无效或已被使用，请重新登录")
    raw = get_store().get("session:" + sid)
    session = json.loads(raw) if raw else None
    user = db.get(User, session["uid"]) if session else None
    if not user or not user.enabled or user.auth_version != session["ver"]:
        get_store().delete("session:" + sid)
        fail(401, "SESSION_REVOKED", "账号状态已变更，请重新登录")
    request.state.actor = {
        "id": user.id,
        "name": user.name,
        "tenant_id": user.tenant_id,
    }
    set_cookie(response, new)
    return {
        "access_token": issue_access(user, sid),
        "token_type": "bearer",
        "expires_in": get_settings().access_minutes * 60,
        "user": profile_out(user),
    }


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    check_origin(request)
    refresh = request.cookies.get(COOKIE)
    if refresh:
        sid = get_store().get("refresh:" + digest(refresh)) or get_store().get(
            "used:" + digest(refresh)
        )
        if sid:
            raw = get_store().get("session:" + sid)
            session = json.loads(raw) if raw else None
            user = db.get(User, session["uid"]) if session else None
            if user:
                request.state.actor = {
                    "id": user.id,
                    "name": user.name,
                    "tenant_id": user.tenant_id,
                }
            get_store().delete("session:" + sid)
        get_store().delete("refresh:" + digest(refresh))
    response.delete_cookie(COOKIE, path="/api/auth")


@router.get("/me")
def me(user=Depends(current_user)):
    return profile_out(user)


@router.post("/password", status_code=204)
def change_password(
    body: PasswordChange, user=Depends(current_user), db: Session = Depends(get_db)
):
    if not verify_password(body.old_password, user.password_hash):
        fail(400, "BAD_PASSWORD", "原密码不正确")
    if body.old_password == body.new_password:
        fail(400, "PASSWORD_UNCHANGED", "新密码不能与原密码相同")
    user.password_hash = passwords.hash(body.new_password)
    user.auth_version += 1
    db.commit()
