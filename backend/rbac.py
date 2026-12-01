"""基于 JWT 的数据库实时 RBAC。

安全边界：前端选中的角色不是权限，后端每个请求都根据数据库查询角色；
账号开通/角色变更只能由 super_admin 在后台发起，已对外关闭公开注册。
"""
from dataclasses import dataclass
from typing import Callable

from fastapi import Depends, HTTPException

import db
from auth import current_user

ROLES = ("user", "doctor", "admin", "super_admin")


@dataclass(frozen=True)
class Actor:
    username: str
    role: str


def current_actor(username: str = Depends(current_user)) -> Actor:
    row = db.get_user_row(username)
    if row is None:
        raise HTTPException(status_code=401, detail="账号不存在或登录已失效")
    role = row["role"] or "user"
    if role not in ROLES:
        raise HTTPException(status_code=403, detail="无效账号角色")
    return Actor(username=username, role=role)


def require_roles(*allowed_roles: str) -> Callable:
    def _guard(actor: Actor = Depends(current_actor)) -> Actor:
        if actor.role not in allowed_roles:
            raise HTTPException(status_code=403, detail="当前角色无权操作")
        return actor
    return _guard


def require_super_admin(actor: Actor = Depends(current_actor)) -> Actor:
    """仅超级管理员可用——账号开通、角色变更、启停、重置密码。"""
    if actor.role != "super_admin":
        raise HTTPException(status_code=403, detail="仅超级管理员可执行此操作")
    return actor
