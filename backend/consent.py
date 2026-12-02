"""健康信息及外部 AI 处理的独立同意检查。"""

from fastapi import HTTPException

import db


def require_health_consent(username: str) -> None:
    if not db.user_has_consent(username, "health"):
        raise HTTPException(403, "请先在个人设置中同意体检数据处理，再使用此功能")


def require_ai_consent(username: str) -> None:
    require_health_consent(username)
    if not db.user_has_consent(username, "ai"):
        raise HTTPException(403, "请先在个人设置中单独同意外部 AI 处理，再使用此功能")
