from datetime import datetime
import logging
import re

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

import db
from auth import create_token, current_user
from config import AVATAR_DIR
from schemas import LoginIn, PhoneCodeRequest, PhoneLoginIn, ProfileIn, RegisterIn, TokenOut
from rbac import validate_registration_role, verify_login_role

router = APIRouter(prefix="/api/auth", tags=["auth"])
logger = logging.getLogger("uvicorn.error")

AVATAR_MAX_BYTES = 3 * 1024 * 1024  # 头像最多 3MB
ALLOWED_IMG = {"image/png", "image/jpeg", "image/jpg", "image/webp", "image/gif"}


@router.post("/register", response_model=TokenOut)
def register(body: RegisterIn):
    username = (body.username or "").strip()
    if not username or len(body.password or "") < 6:
        raise HTTPException(400, "用户名不能为空，密码至少 6 位")
    role = validate_registration_role(body.role)
    if not db.create_user(username, body.password, role=role):
        raise HTTPException(400, "用户名已存在")
    return TokenOut(access_token=create_token(username), username=username, role=role)


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn):
    username = (body.username or "").strip()
    if not db.verify_user(username, body.password):
        raise HTTPException(401, "账号或密码错误")
    verified_role = verify_login_role(username, body.role)
    return TokenOut(access_token=create_token(username), username=username, role=verified_role)


def _valid_phone(phone: str) -> bool:
    return bool(re.fullmatch(r"1[3-9]\d{9}", phone or ""))


@router.post("/phone/send-code")
def send_phone_code(body: PhoneCodeRequest):
    """本地演示：验证码只打印到后端终端，不调用短信服务。"""
    if not _valid_phone(body.phone):
        raise HTTPException(400, "请输入有效的 11 位手机号")
    code, retry_after = db.issue_phone_code(body.phone)
    if not code:
        raise HTTPException(429, f"发送过于频繁，请 {retry_after} 秒后重试")
    masked = body.phone[:3] + "****" + body.phone[-4:]
    logger.warning("[本地短信验证码] 手机号 %s，验证码 %s，5 分钟内有效", masked, code)
    return {"expires_in": db.PHONE_CODE_TTL, "retry_after": db.PHONE_CODE_COOLDOWN}


@router.post("/phone/login", response_model=TokenOut)
def phone_login(body: PhoneLoginIn):
    if not _valid_phone(body.phone) or not re.fullmatch(r"\d{6}", body.code or ""):
        raise HTTPException(400, "请输入有效的手机号和 6 位验证码")
    if not db.consume_phone_code(body.phone, body.code):
        raise HTTPException(401, "验证码错误或已过期，请重新获取")
    username = db.ensure_phone_user(body.phone)
    return TokenOut(access_token=create_token(username), username=username, role="user")


@router.get("/me")
def me(username: str = Depends(current_user)):
    return {"username": username, **db.get_profile(username)}


# ------------------------------------------------------------- 个人资料
@router.get("/profile")
def get_profile(username: str = Depends(current_user)):
    return db.get_profile(username)


@router.put("/profile")
def update_profile(body: ProfileIn, username: str = Depends(current_user)):
    patch = {k: v for k, v in body.model_dump().items() if v is not None}
    if "sex" in patch and patch["sex"] not in ("male", "female", "unknown"):
        raise HTTPException(400, "性别只能是 male / female / unknown")
    if "font_scale" in patch:
        patch["font_scale"] = max(0.85, min(1.4, float(patch["font_scale"])))
    return db.update_profile(username, patch)


@router.post("/avatar")
async def upload_avatar(file: UploadFile = File(...), username: str = Depends(current_user)):
    """上传头像，返回可访问 URL。"""
    if file.content_type not in ALLOWED_IMG:
        raise HTTPException(400, "仅支持 png / jpg / webp / gif 图片")
    data = await file.read()
    if len(data) > AVATAR_MAX_BYTES:
        raise HTTPException(400, "图片不能超过 3MB")

    ext = (file.filename or "avatar.png").rsplit(".", 1)[-1].lower()
    if ext not in ("png", "jpg", "jpeg", "webp", "gif"):
        ext = "png"
    stamp = datetime.now().strftime("%Y%m%d%H%M%S")
    name = f"{username}_{stamp}.{ext}"
    (AVATAR_DIR / name).write_bytes(data)
    url = f"/uploads/avatars/{name}"
    db.update_profile(username, {"avatar": url})
    return {"avatar": url}
