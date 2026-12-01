"""医生 / 管理员 / 超级管理员工作台 API。

医生：只读患者体检原始记录 + 追加独立诊断。
管理员：读全部账号/记录 + 原始记录增删改；只读用户列表，不可变更角色。
超级管理员：账号开通、角色变更、启停、重置密码、查看审计；不碰体检数据本身。
普通用户：不能访问 staff/admin/super-admin API；可通过 /api/diagnoses/mine 查看自己的诊断。
"""
import secrets

from fastapi import APIRouter, Depends, HTTPException, Query

import db
import rules
from rbac import Actor, current_actor, require_roles, require_super_admin
from schemas import (
    ChangeRoleIn, CreateUserIn, DiagnosisIn, RecordIn, RecordUpdateIn, ResetPasswordOut, SetEnabledIn,
)
from routers.records_router import attach_metadata, clean_custom_metrics, clean_metrics

staff = APIRouter(prefix="/api/staff", tags=["staff"])
admin = APIRouter(prefix="/api/admin", tags=["admin"])
super_admin = APIRouter(prefix="/api/super-admin", tags=["super-admin"])
patient = APIRouter(prefix="/api", tags=["diagnoses"])


def _allowed_staff_record(record_id: int, actor: Actor) -> dict:
    record = db.get_record_global(record_id)
    if not record:
        raise HTTPException(404, "体检记录不存在")
    if actor.role == "doctor":
        row = db.get_user_row(record["username"])
        if not row or row["role"] != "user":
            raise HTTPException(404, "体检记录不存在")
    return record


@staff.get("/patients")
def list_patients(q: str = Query(default="", max_length=80),
                  actor: Actor = Depends(require_roles("doctor", "admin"))):
    return {"patients": db.list_staff_patients(role=actor.role, q=q)}


@staff.get("/patients/{username}/records")
def list_patient_records(username: str, actor: Actor = Depends(require_roles("doctor", "admin"))):
    target = db.get_user_row(username)
    if not target or (actor.role == "doctor" and target["role"] != "user"):
        raise HTTPException(404, "患者不存在")
    return {"username": username, "records": db.get_records(username)}


@staff.get("/records/{record_id}")
def staff_record(record_id: int, actor: Actor = Depends(require_roles("doctor", "admin"))):
    return _allowed_staff_record(record_id, actor)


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
                actor: Actor = Depends(require_roles("admin", "super_admin"))):
    """管理员 / 超级管理员只读用户列表；变更角色已收归 super_admin。"""
    return {"users": db.list_staff_patients(role="admin", q=q)}


# ---------------- 超级管理员：账号开通 / 角色 / 启停 / 重置密码 ----------------
@super_admin.get("/users")
def super_admin_users(q: str = Query(default="", max_length=80),
                      actor: Actor = Depends(require_super_admin)):
    """超级管理员专用账号列表：含启用状态，不再借用 admin 接口。"""
    return {"users": db.list_staff_patients(role="admin", q=q)}


@super_admin.get("/diagnoses")
def super_admin_diagnoses(limit: int = Query(default=200, ge=1, le=500),
                          actor: Actor = Depends(require_super_admin)):
    """超级管理员最高权限：查看全部医生诊断 / 批改记录。"""
    return {"items": db.list_all_diagnoses(limit)}


@super_admin.post("/users", status_code=201, response_model=ResetPasswordOut)
def create_user_account(body: CreateUserIn, actor: Actor = Depends(require_super_admin)):
    """后台开通账号：随机初始密码只在此响应明文返回一次，首次强制改密。"""
    initial = secrets.token_urlsafe(12)
    if not db.create_user(body.username, initial, role=body.role, must_change_password=True):
        raise HTTPException(400, "用户名已存在或无效")
    db.audit_events(actor.username, "super_admin.create_user", body.username)
    return ResetPasswordOut(username=body.username, initial_password=initial, must_change_password=True)


@super_admin.put("/users/{username}/role")
def change_user_role(username: str, body: ChangeRoleIn, actor: Actor = Depends(require_super_admin)):
    """变更角色。不能改自己；super_admin 只能由 --promote 产生，不接受降级以外的新增。"""
    if username == actor.username:
        raise HTTPException(400, "不能更改自身角色")
    target = db.get_user_row(username)
    if not target:
        raise HTTPException(404, "用户不存在")
    if not db.set_role(username, body.role):
        raise HTTPException(400, "操作失败")
    db.bump_token_version(username)  # 角色变更作废旧 token，立即生效
    db.audit_events(actor.username, "super_admin.change_role", username)
    return {"username": username, "role": body.role}


@super_admin.put("/users/{username}/enabled")
def set_user_enabled(username: str, body: SetEnabledIn, actor: Actor = Depends(require_super_admin)):
    """启用/禁用账号。不能禁用自己；不能禁用最后一个 super_admin。"""
    if username == actor.username:
        raise HTTPException(400, "不能停用自身账号")
    target = db.get_user_row(username)
    if not target:
        raise HTTPException(404, "用户不存在")
    if not body.enabled and target["role"] == "super_admin" and db.count_super_admins() <= 1:
        raise HTTPException(400, "不能停用最后一个超级管理员")
    if not db.set_enabled(actor.username, username, body.enabled):
        raise HTTPException(400, "操作失败")
    action = "super_admin.enable_user" if body.enabled else "super_admin.disable_user"
    db.audit_events(actor.username, action, username)
    return {"username": username, "enabled": body.enabled}


@super_admin.post("/users/{username}/reset-password", response_model=ResetPasswordOut)
def reset_user_password(username: str, actor: Actor = Depends(require_super_admin)):
    """重置密码：新随机密码明文只返回一次，强制改密并作废旧 token。"""
    target = db.get_user_row(username)
    if not target:
        raise HTTPException(404, "用户不存在")
    initial = secrets.token_urlsafe(12)
    if not db.set_password(username, initial, must_change_password=True):
        raise HTTPException(400, "操作失败")
    db.bump_token_version(username)
    db.audit_events(actor.username, "super_admin.reset_password", username)
    return ResetPasswordOut(username=username, initial_password=initial, must_change_password=True)


@super_admin.get("/audit-logs")
def super_admin_audit_logs(limit: int = Query(default=100, ge=1, le=200),
                           actor: Actor = Depends(require_super_admin)):
    conn = db.get_conn()
    try:
        rows = conn.execute(
            "SELECT id, actor_username, action, target_username, record_id, created_at "
            "FROM audit_logs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return {"items": [dict(r) for r in rows]}
    finally:
        conn.close()


@admin.post("/patients/{username}/records", status_code=201)
def admin_add_record(username: str, body: RecordIn,
                     actor: Actor = Depends(require_roles("admin"))):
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
    import llm
    record = _allowed_staff_record(record_id, actor)
    report = llm.generate_report(record["parsed_data"],
                                 build_history_text(db.get_records(record["username"])))
    db.update_report(record_id, report)
    db.audit_events(actor.username, "admin.generate_report", record["username"], record_id)
    return {"report": report}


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
