from pydantic import BaseModel, ConfigDict, Field
from typing import Any, Literal


class RegisterIn(BaseModel):
    username: str
    password: str
    role: Literal["user", "doctor", "admin"] = "user"


class LoginIn(BaseModel):
    username: str
    password: str
    role: Literal["user", "doctor", "admin"] = "user"


class PhoneCodeRequest(BaseModel):
    phone: str


class PhoneLoginIn(BaseModel):
    phone: str
    code: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str
    role: Literal["user", "doctor", "admin"] = "user"


class MetricsIn(BaseModel):
    """录入的结构化指标，全部可选：做多少项目就发多少，没做的不要填。

    extra="allow"：指标库以后新增的项目（前端表单自动多出来的输入框）也能带过来，
    不会因为模型没声明字段就被静默丢弃；真正入库前由 clean_metrics 按指标库过滤。
    """
    model_config = ConfigDict(extra="allow")

    sex: str | None = None
    age: int | None = None
    height: float | None = None
    weight: float | None = None
    bmi: float | None = None
    sbp: float | None = None
    dbp: float | None = None
    fast_glucose: float | None = None
    tg: float | None = None
    non_hdl: float | None = None
    alt: float | None = None
    uric_acid: float | None = None
    creatinine: float | None = None


class RecordIn(BaseModel):
    raw_text: str = Field(default="", max_length=100000)
    extra_text: str = Field(default="", max_length=100000)
    metrics: MetricsIn | None = None
    check_type: str = "general"
    lab_system: str | None = None
    metric_references: dict[str, str] = Field(default_factory=dict, max_length=100)
    custom_metrics: list[dict[str, Any]] = Field(default_factory=list, max_length=200)
    exam_date: str | None = None  # 实际体检日期 YYYY-MM-DD；缺失时趋势使用录入日期


class ProfileIn(BaseModel):
    """个人资料：全部可选，传什么改什么。"""
    nickname: str | None = Field(default=None, max_length=80)
    avatar: str | None = None
    sex: str | None = None          # male / female / unknown
    birthday: str | None = None     # YYYY-MM-DD
    font_scale: float | None = None # 0.85 ~ 1.4


class ConsentIn(BaseModel):
    health_data: bool
    external_ai: bool


class PasswordChangeIn(BaseModel):
    current_password: str
    new_password: str


class QuestionIn(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    record_id: int | None = None
    history: list[dict[str, Any]] = Field(default_factory=list, max_length=20)


class RecordUpdateIn(BaseModel):
    """修改已有记录：结构化指标全量覆盖，原文可选。"""
    raw_text: str = Field(default="", max_length=100000)
    metrics: dict[str, Any] = Field(default_factory=dict)
    check_type: str | None = None
    lab_system: str | None = None
    metric_references: dict[str, str] | None = None
    custom_metrics: list[dict[str, Any]] | None = Field(default=None, max_length=200)
    exam_date: str | None = None


class DiagnosisIn(BaseModel):
    # 医生签署的是独立临床意见，不会覆盖体检数据
    title: str = Field(min_length=2, max_length=120)
    impression: str = Field(min_length=2, max_length=4000)
    advice: str = Field(min_length=2, max_length=4000)
    follow_up: str = Field(default="", max_length=2000)
