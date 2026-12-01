"""鉴权：JWT 签发与校验，供路由依赖注入。

令牌带版本号 ver，每次请求查库校验 enabled / ver / must_change_password，
使禁用、改密、改角色能立即作废旧 token，而不必等待 7 天自然过期。
"""
import jwt
from datetime import datetime, timedelta
from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

import db
from config import JWT_ALG, JWT_EXPIRE_HOURS, JWT_SECRET

bearer = HTTPBearer(auto_error=True)

# 强制改密期间仍允许访问的接口：前端需要拿 profile 判断角色并跳到改密页，
# 若不豁免会形成「拿不到资料 → 跳登录 → 永远改不了密码」的死锁。
_PASSWORD_CHANGE_EXEMPT = (
    "/api/auth/profile",
    "/api/auth/me",
    "/api/auth/change-password",
)


def create_token(username: str, version: int = 0) -> str:
    payload = {
        "sub": username,
        "ver": version,
        "exp": datetime.utcnow() + timedelta(hours=JWT_EXPIRE_HOURS),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALG)


def current_user(request: Request, cred: HTTPAuthorizationCredentials = Depends(bearer)) -> str:
    try:
        payload = jwt.decode(cred.credentials, JWT_SECRET, algorithms=[JWT_ALG])
        user = payload.get("sub")
        if not user:
            raise ValueError("no sub")
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="登录已过期，请重新登录")
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="无效的身份凭证")

    row = db.get_credential(user)
    if row is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="账号不存在或登录已失效")
    if not row["enabled"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="账号已被停用，请联系管理员")
    if payload.get("ver") != row["token_version"]:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="身份凭证已失效，请重新登录")
    if row["must_change_password"] and request.url.path not in _PASSWORD_CHANGE_EXEMPT:
        raise HTTPException(status_code=428, detail="首次登录请先修改初始密码")
    return user
