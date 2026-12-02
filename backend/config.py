"""全局配置：密钥、模型、数据库路径都从这里读。"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# 手动加载 backend/.env（存在才生效），这样不用依赖启动方式
_env_file = BASE_DIR / "backend" / ".env"
if _env_file.exists():
    for line in _env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

DASHSCOPE_API_KEY = os.environ.get("DASHSCOPE_API_KEY", "")
AI_PROVIDER = os.environ.get("AI_PROVIDER", "dashscope").lower()
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
DEEPSEEK_MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-flash")

# JWT
JWT_SECRET = os.environ.get("JWT_SECRET", "health-agent-dev-secret-change-me")
JWT_ALG = "HS256"
JWT_EXPIRE_HOURS = 24 * 7
APP_ENV = os.environ.get("APP_ENV", "development").strip().lower()
CORS_ORIGINS = [origin.strip() for origin in os.environ.get("CORS_ORIGINS", "").split(",") if origin.strip()]
PHONE_LOGIN_ENABLED = APP_ENV != "production"  # 当前仅实现终端打印验证码，生产环境禁用
OPERATOR_NAME = os.environ.get("OPERATOR_NAME", "").strip()
PRIVACY_POLICY_URL = os.environ.get("PRIVACY_POLICY_URL", "").strip()


def validate_runtime_config():
    if APP_ENV not in ("development", "test", "production"):
        raise RuntimeError("APP_ENV 只能是 development、test 或 production")
    if APP_ENV != "production":
        return
    if JWT_SECRET == "health-agent-dev-secret-change-me" or len(JWT_SECRET.encode()) < 32:
        raise RuntimeError("生产环境必须配置至少 32 字节的随机 JWT_SECRET")
    if "*" in CORS_ORIGINS:
        raise RuntimeError("生产环境 CORS_ORIGINS 不能使用通配符")
    if os.environ.get("ALLOW_PRIVILEGED_SELF_REGISTER") == "1":
        raise RuntimeError("生产环境不能开放医生或管理员自主注册")
    if not OPERATOR_NAME or not PRIVACY_POLICY_URL.startswith("https://"):
        raise RuntimeError("生产环境必须配置 OPERATOR_NAME 和 HTTPS 的 PRIVACY_POLICY_URL")

DB_PATH = Path(os.environ.get("DB_PATH", str(BASE_DIR / "backend" / "health.db"))).expanduser()

FRONTEND_DIST = BASE_DIR / "frontend" / "dist"

# 头像等上传文件的存放目录（通过 /uploads 静态访问）
UPLOAD_DIR = Path(os.environ.get("UPLOAD_DIR", str(BASE_DIR / "backend" / "uploads"))).expanduser()
AVATAR_DIR = UPLOAD_DIR / "avatars"
AVATAR_DIR.mkdir(parents=True, exist_ok=True)

# 文本模型候选（按优先级）：实测同一 Key 下 qwen-turbo 常被限流，qwen-plus 更稳
MODEL_CANDIDATES = ["qwen-plus", "qwen-turbo", "qwen-max"]

# 视觉模型（按可用顺序尝试）
VL_MODELS = ["qwen3-vl-plus", "qwen-vl-max-latest", "qwen2.5-vl-72b-instruct"]
