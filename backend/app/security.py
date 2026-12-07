import json
import secrets
import uuid
from datetime import datetime, timedelta, timezone
import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from sqlalchemy.orm import Session
from .cache import digest, get_store
from .config import get_settings
from .db import get_db
from .errors import fail
from .models import User

passwords = PasswordHash.recommended()
bearer = HTTPBearer(auto_error=False)
DUMMY_HASH = passwords.hash("unusable-dummy-password")


def verify_password(raw, hashed):
    try:
        return passwords.verify(raw, hashed)
    except Exception:
        return False


def issue_access(user, sid):
    cfg = get_settings()
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {
            "sub": str(user.id),
            "sid": sid,
            "ver": user.auth_version,
            "iat": now,
            "exp": now + timedelta(minutes=cfg.access_minutes),
            "iss": cfg.jwt_issuer,
            "aud": "sentinel-api",
            "type": "access",
        },
        cfg.jwt_secret,
        algorithm="HS256",
    )


def create_session(user):
    sid, refresh = uuid.uuid4().hex, secrets.token_urlsafe(48)
    ttl = get_settings().refresh_days * 86400
    store = get_store()
    store.set(
        "session:" + sid, json.dumps({"uid": user.id, "ver": user.auth_version}), ttl
    )
    store.set("refresh:" + digest(refresh), sid, ttl)
    return sid, refresh


def current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
):
    if not credentials:
        fail(401, "UNAUTHENTICATED", "请先登录")
    cfg = get_settings()
    try:
        claims = jwt.decode(
            credentials.credentials,
            cfg.jwt_secret,
            algorithms=["HS256"],
            audience="sentinel-api",
            issuer=cfg.jwt_issuer,
            options={"require": ["sub", "sid", "ver", "exp", "iat", "type"]},
        )
        if claims["type"] != "access":
            raise ValueError()
        uid = int(claims["sub"])
        raw = get_store().get("session:" + claims["sid"])
        session = json.loads(raw) if raw else None
        if not session or session["uid"] != uid or session["ver"] != claims["ver"]:
            fail(401, "SESSION_REVOKED", "登录已失效，请重新登录")
    except (jwt.PyJWTError, ValueError, KeyError, TypeError):
        fail(401, "INVALID_TOKEN", "登录凭证无效或已过期")
    user = db.get(User, uid)
    if not user or not user.enabled or user.auth_version != claims["ver"]:
        fail(401, "SESSION_REVOKED", "账号状态已变更，请重新登录")
    request.state.actor = {
        "id": user.id,
        "name": user.name,
        "tenant_id": user.tenant_id,
    }
    request.state.sid = claims["sid"]
    return user
