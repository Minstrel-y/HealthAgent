"""医生/管理员工作台 API。

医生：只读患者体检原始记录 + 追加独立诊断。
管理员：读全部账号/记录 + 原始记录增删改；不可填写医生诊断。
普通用户：不能访问 staff/admin API；可通过 /api/diagnoses/mine 查看自己的诊断。
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from typing import Literal
from datetime import date
from pydantic import Field

import db
import rules
import refs
import report_service
from consent import require_ai_consent, require_health_consent
from rbac import Actor, current_actor, require_roles
from schemas import DiagnosisIn, RecordIn, RecordUpdateIn
from routers.records_router import attach_metadata, clean_custom_metrics, clean_metrics

staff = APIRouter(prefix="/api/staff", tags=["staff"])
admin = APIRouter(prefix="/api/admin", tags=["admin"])
patient = APIRouter(prefix="/api", tags=["diagnoses"])


def _with_reference_ranges(record: dict) -> dict:
    """Attach the applicable numeric/report range for each displayed result."""
    result = dict(record)
    parsed = result.get("parsed_data") or {}
    sex = parsed.get("sex", "unknown")
    if sex in ("男", "男性", "M", "m"):
        sex = "male"
    elif sex in ("女", "女性", "F", "f"):
        sex = "female"
    report_ranges = parsed.get("_metric_references") or {}
    ranges = {}
    for key, value in parsed.items():
        if key.startswith("_") or key in refs.NON_METRIC_KEYS or not isinstance(value, (int, float)):
            continue
        report_range = str(report_ranges.get(key) or "").strip()
        if report_range:
            ranges[key] = report_range
            continue
        if key not in refs.METRICS:
            ranges[key] = "原报告未提供参考范围"
            continue
        low, high = refs._range_for(key, sex, parsed)
        unit = refs.METRICS[key].get("unit", "")
        if low is not None and high is not None:
            ranges[key] = f"{low:g}～{high:g}{' ' + unit if unit else ''}"
        elif low is not None:
            ranges[key] = f"≥{low:g}{' ' + unit if unit else ''}"
        elif high is not None:
            ranges[key] = f"≤{high:g}{' ' + unit if unit else ''}"
        else:
            ranges[key] = "原报告未提供参考范围"
    result["reference_ranges"] = ranges
    return result


def _allowed_staff_record(record_id: int, actor: Actor) -> dict:
    record = db.get_record_global(record_id)
    if not record:
        raise HTTPException(404, "体检记录不存在")
    if actor.role == "doctor":
        row = db.get_user_row(record["username"])
        if not row or row["role"] != "user" or not db.doctor_can_access_patient(actor.username, record["username"]):
            raise HTTPException(404, "体检记录不存在")
    return record


@staff.get("/patients")
def list_patients(q: str = Query(default="", max_length=80),
                  actor: Actor = Depends(require_roles("doctor", "admin"))):
    patients = (db.list_staff_patients(role="admin", q=q) if actor.role == "admin"
                else db.list_doctor_patients(actor.username, q=q))
    return {"patients": patients}


@staff.get("/patients/{username}/records")
def list_patient_records(username: str, actor: Actor = Depends(require_roles("doctor", "admin"))):
    target = db.get_user_row(username)
    if not target or (actor.role == "doctor" and
                      (target["role"] != "user" or not db.doctor_can_access_patient(actor.username, username))):
        raise HTTPException(404, "患者不存在")
    return {"username": username, "records": [_with_reference_ranges(row) for row in db.get_records(username)]}


@staff.get("/records/{record_id}")
def staff_record(record_id: int, actor: Actor = Depends(require_roles("doctor", "admin"))):
    record = _with_reference_ranges(_allowed_staff_record(record_id, actor))
    record["ai_review"] = db.record_ai_review(record_id)
    record["ai_review_history"] = db.record_ai_review_history(record_id)
    return record


class AIReviewIn(BaseModel):
    decision: Literal["accepted", "revised", "rejected"]
    conclusion: str = Field(min_length=2, max_length=4000)
    advice: str = Field(default="", max_length=4000)
    note: str = Field(default="", max_length=2000)


@staff.post("/records/{record_id}/ai-review", status_code=201)
def staff_review_ai_report(record_id: int, body: AIReviewIn,
                           actor: Actor = Depends(require_roles("doctor"))):
    _allowed_staff_record(record_id, actor)
    if len(body.conclusion.strip()) < 2:
        raise HTTPException(400, "医生审核结论至少填写2个字")
    try:
        review_id = db.save_record_ai_review(record_id, actor.username, {
            **body.model_dump(), "conclusion": body.conclusion.strip(),
            "advice": body.advice.strip(), "note": body.note.strip()
        })
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"id": review_id, "record_id": record_id, "status": body.decision}


@staff.get("/records/{record_id}/insights")
def staff_insights(record_id: int, actor: Actor = Depends(require_roles("doctor", "admin"))):
    record = _allowed_staff_record(record_id, actor)
    return rules.build_insights(record["parsed_data"])


@staff.get("/records/{record_id}/diagnoses")
def staff_diagnoses(record_id: int, actor: Actor = Depends(require_roles("doctor", "admin"))):
    _allowed_staff_record(record_id, actor)
    return {"diagnoses": db.list_diagnoses_for_record(record_id)}


@staff.post("/records/{record_id}/diagnoses", status_code=201)
def staff_add_diagnosis(record_id: int, body: DiagnosisIn,
                        actor: Actor = Depends(require_roles("doctor"))):
    record = _allowed_staff_record(record_id, actor)
    diagnosis_id = db.add_diagnosis(record_id, actor.username, body.model_dump())
    db.audit_events(actor.username, "doctor.add_diagnosis", record["username"], record_id)
    return {"id": diagnosis_id, "record_id": record_id, "doctor_username": actor.username}


@patient.get("/diagnoses/mine")
def my_diagnoses(actor: Actor = Depends(current_actor)):
    return {"diagnoses": db.list_my_diagnoses(actor.username)}


@admin.get("/users")
def admin_users(q: str = Query(default="", max_length=80),
                role: Literal["", "user", "doctor", "admin"] = "",
                page: int = Query(default=1, ge=1),
                page_size: int = Query(default=20, ge=1, le=100),
                actor: Actor = Depends(require_roles("admin"))):
    return db.list_managed_users(q=q, role=role, limit=page_size, offset=(page - 1) * page_size)


@admin.delete("/users/{username}")
def admin_remove_user(username: str, actor: Actor = Depends(require_roles("admin"))):
    try:
        result = db.admin_delete_user(actor.username, username)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if not result:
        raise HTTPException(404, "用户不存在")
    return result


class ChangeRole(BaseModel):
    role: Literal["user", "doctor", "admin"]


class ReviewRequestIn(BaseModel):
    record_id: int
    symptoms: str = Field(default="", max_length=1000)
    question: str = Field(min_length=2, max_length=1000)


class ReviewCompleteIn(DiagnosisIn):
    followup_exam: str = Field(default="", max_length=200)
    followup_date: date | None = None


class FollowupDoneIn(BaseModel):
    done: bool


@patient.post("/review-requests", status_code=201)
def request_review(body: ReviewRequestIn, actor: Actor = Depends(require_roles("user"))):
    require_health_consent(actor.username)
    if len(body.question.strip()) < 2:
        raise HTTPException(400, "咨询问题至少填写2个字")
    try:
        request_id = db.create_review_request(actor.username, body.record_id,
                                              body.symptoms.strip(), body.question.strip())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"id": request_id, "status": "pending"}


@patient.get("/review-requests/mine")
def my_review_requests(actor: Actor = Depends(require_roles("user"))):
    return {"requests": db.list_review_requests(username=actor.username)}


@patient.put("/review-requests/{request_id}/followup")
def update_followup(request_id: int, body: FollowupDoneIn,
                    actor: Actor = Depends(require_roles("user"))):
    if not db.set_review_followup_done(request_id, actor.username, body.done):
        raise HTTPException(404, "复查待办不存在")
    return {"ok": True, "done": body.done}


@staff.get("/review-requests")
def staff_review_requests(status: Literal["", "pending", "in_progress", "completed"] = "",
                          actor: Actor = Depends(require_roles("doctor"))):
    requests = db.list_review_requests(status=status, doctor_username=actor.username)
    return {"requests": requests}


@staff.post("/review-requests/{request_id}/claim")
def staff_claim_review(request_id: int, actor: Actor = Depends(require_roles("doctor"))):
    if not db.claim_review_request(request_id, actor.username):
        raise HTTPException(409, "申请已被接单或已处理，请刷新列表")
    return {"ok": True, "status": "in_progress"}


@staff.post("/review-requests/{request_id}/complete")
def staff_complete_review(request_id: int, body: ReviewCompleteIn,
                          actor: Actor = Depends(require_roles("doctor"))):
    if any(len(getattr(body, key).strip()) < 2 for key in ("title", "impression", "advice")):
        raise HTTPException(400, "诊断标题、临床评估和建议均至少填写2个字")
    if body.followup_date and body.followup_date < date.today():
        raise HTTPException(400, "复查日期不能早于今天")
    if body.followup_date and not body.followup_exam.strip():
        raise HTTPException(400, "设置复查日期时请填写复查项目")
    try:
        diagnosis_id = db.complete_review_request(request_id, actor.username, body.model_dump(mode="json"))
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"ok": True, "diagnosis_id": diagnosis_id, "status": "completed"}


@admin.put("/users/{username}/role")
def admin_change_role(username: str, body: ChangeRole,
                      actor: Actor = Depends(require_roles("admin"))):
    if not db.admin_set_role(actor.username, username, body.role):
        raise HTTPException(400, "操作失败：不能更改自身角色，或用户不存在")
    return {"username": username, "role": body.role}


@admin.post("/patients/{username}/records", status_code=201)
def admin_add_record(username: str, body: RecordIn,
                     actor: Actor = Depends(require_roles("admin"))):
    require_health_consent(username)
    metrics = clean_metrics((body.metrics or {}).model_dump())
    custom = clean_custom_metrics(body.custom_metrics)
    if not metrics and not custom and not body.extra_text.strip():
        raise HTTPException(400, "请至少填写一项有效检查信息")
    data = attach_metadata(metrics, body.check_type, custom, body.lab_system)
    raw = body.raw_text.strip() or body.extra_text.strip() or "（管理员补充录入）"
    try:
        record_id = db.admin_create_record(actor.username, username, raw, data)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    return {"record_id": record_id, "needs_report": True}


@admin.put("/records/{record_id}")
def admin_edit_record(record_id: int, body: RecordUpdateIn,
                      actor: Actor = Depends(require_roles("admin"))):
    old = _allowed_staff_record(record_id, actor)
    require_health_consent(old["username"])
    metrics = clean_metrics(body.metrics)
    data = attach_metadata(
        metrics,
        body.check_type or old["parsed_data"].get("_check_type", "general"),
        body.custom_metrics if body.custom_metrics is not None else old["parsed_data"].get("_custom_metrics", []),
        body.lab_system if body.lab_system is not None else old["parsed_data"].get("_lab_system"),
    )
    if not metrics and not data["_custom_metrics"]:
        raise HTTPException(400, "至少保留一项有效体检指标")
    raw = body.raw_text.strip() or old["raw_text"]
    db.admin_update_record(actor.username, record_id, raw, data)
    # 旧 AI 解读已经失效，因此清除；避免给患者展示与新数据不匹配的报告。
    return {"ok": True, "record_id": record_id, "needs_report": True}


@admin.delete("/records/{record_id}")
def admin_remove_record(record_id: int, actor: Actor = Depends(require_roles("admin"))):
    if not db.admin_delete_record(actor.username, record_id):
        raise HTTPException(404, "体检记录不存在")
    return {"ok": True}


@admin.post("/records/{record_id}/report")
def admin_regen_report(record_id: int, actor: Actor = Depends(require_roles("admin"))):
    """手动触发再生成，避免管理员每次保存都阻塞等待模型。"""
    from parser import build_history_text
    record = _allowed_staff_record(record_id, actor)
    require_ai_consent(record["username"])
    report, error = report_service.generate_report(
        record["parsed_data"], build_history_text(db.get_records(record["username"])))
    db.update_report(record_id, report)
    db.audit_events(actor.username, "admin.generate_report" if not error else "admin.generate_local_report",
                    record["username"], record_id)
    return {"report": report, "report_error": error}


@admin.get("/audit-logs")
def admin_audit_logs(limit: int = Query(default=100, ge=1, le=200),
                     actor: Actor = Depends(require_roles("admin"))):
    conn = db.get_conn()
    try:
        rows = conn.execute(
            "SELECT id, actor_username, action, target_username, record_id, created_at "
            "FROM audit_logs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return {"items": [dict(row) for row in rows]}
    finally:
        conn.close()
