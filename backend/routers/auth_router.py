import logging
import re
import secrets

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

import db
from auth import create_token, current_user
from config import AI_PROVIDER, APP_ENV, AVATAR_DIR, OPERATOR_NAME, PHONE_LOGIN_ENABLED, PRIVACY_POLICY_URL
from schemas import ConsentIn, LoginIn, PasswordChangeIn, PhoneCodeRequest, PhoneLoginIn, ProfileIn, RegisterIn, TokenOut
from rbac import Actor, current_actor, validate_registration_role, verify_login_role

router = APIRouter(prefix="/api/auth", tags=["auth"])
logger = logging.getLogger("uvicorn.error")

AVATAR_MAX_BYTES = 3 * 1024 * 1024  # 头像最多 3MB
ALLOWED_IMG = {"image/png", "image/jpeg", "image/jpg", "image/webp", "image/gif"}


@router.post("/register", response_model=TokenOut)
def register(body: RegisterIn):
    username = (body.username or "").strip()
    if not re.fullmatch(r"\w{3,32}", username):
        raise HTTPException(400, "账号需为 3–32 位中文、字母、数字或下划线")
    min_password = 10 if APP_ENV == "production" else 6
    if len(body.password or "") < min_password:
        raise HTTPException(400, f"密码至少 {min_password} 位")
    role = validate_registration_role(body.role)
    if not db.create_user(username, body.password, role=role):
        raise HTTPException(400, "用户名已存在")
    return TokenOut(access_token=create_token(username), username=username, role=role)


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn):
    username = (body.username or "").strip()
    retry_after = db.login_retry_after(username)
    if retry_after:
        raise HTTPException(429, f"登录尝试过多，请 {retry_after} 秒后重试")
    if not db.verify_user(username, body.password):
        db.record_login_failure(username)
        raise HTTPException(401, "账号或密码错误")
    try:
        verified_role = verify_login_role(username, body.role)
    except HTTPException:
        db.record_login_failure(username)
        raise
    db.clear_login_failures(username)
    return TokenOut(access_token=create_token(username), username=username, role=verified_role)


def _valid_phone(phone: str) -> bool:
    return bool(re.fullmatch(r"1[3-9]\d{9}", phone or ""))


@router.post("/phone/send-code")
def send_phone_code(body: PhoneCodeRequest):
    """本地演示：验证码只打印到后端终端，不调用短信服务。"""
    if not PHONE_LOGIN_ENABLED:
        raise HTTPException(503, "手机号登录尚未接入正式短信服务")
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
    if not PHONE_LOGIN_ENABLED:
        raise HTTPException(503, "手机号登录尚未接入正式短信服务")
    if not _valid_phone(body.phone) or not re.fullmatch(r"\d{6}", body.code or ""):
        raise HTTPException(400, "请输入有效的手机号和 6 位验证码")
    if not db.consume_phone_code(body.phone, body.code):
        raise HTTPException(401, "验证码错误或已过期，请重新获取")
    username = db.ensure_phone_user(body.phone)
    return TokenOut(access_token=create_token(username), username=username, role="user")


@router.get("/methods")
def auth_methods():
    return {"account": True, "phone": PHONE_LOGIN_ENABLED, "ai_provider": AI_PROVIDER,
            "operator_name": OPERATOR_NAME, "privacy_policy_url": PRIVACY_POLICY_URL}


@router.get("/me")
def me(username: str = Depends(current_user)):
    return {"username": username, **db.get_profile(username)}


# ------------------------------------------------------------- 个人资料
@router.get("/profile")
def get_profile(username: str = Depends(current_user)):
    return db.get_profile(username)


@router.put("/consents")
def update_consents(body: ConsentIn, actor: Actor = Depends(current_actor)):
    try:
        return db.update_user_consents(actor.username, body.health_data, body.external_ai)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.put("/password")
def change_password(body: PasswordChangeIn, username: str = Depends(current_user)):
    if len(body.new_password) < 10:
        raise HTTPException(400, "新密码至少 10 位")
    if body.new_password == body.current_password:
        raise HTTPException(400, "新密码不能与旧密码相同")
    if not db.change_user_password(username, body.current_password, body.new_password):
        raise HTTPException(400, "当前密码错误")
    return {"ok": True, "message": "密码已修改，请重新登录"}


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
    data = await file.read(AVATAR_MAX_BYTES + 1)
    if len(data) > AVATAR_MAX_BYTES:
        raise HTTPException(400, "图片不能超过 3MB")
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        ext = "png"
    elif data.startswith(b"\xff\xd8\xff"):
        ext = "jpg"
    elif data.startswith((b"GIF87a", b"GIF89a")):
        ext = "gif"
    elif data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        ext = "webp"
    else:
        raise HTTPException(400, "图片文件内容无效")
    name = f"{secrets.token_hex(16)}.{ext}"
    (AVATAR_DIR / name).write_bytes(data)
    url = f"/uploads/avatars/{name}"
    db.update_profile(username, {"avatar": url})
    return {"avatar": url}
