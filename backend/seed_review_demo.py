"""给本地现有 test/doctor 账号补充报告解读流程演示数据。

幂等：已存在本批次标记时不重复插入。只新增记录，不覆盖原有报告。
"""

import json
from datetime import datetime

import db


PATIENT = "test"
DOCTOR = "doctor"
MARKER = "【演示样例 review-v1】"

REPORTS = [
    ("2026-11-02", {"sex": "male", "age": 26, "height": 176, "weight": 78.5,
                    "sbp": 132, "dbp": 84, "fast_glucose": 6.1, "tg": 1.9,
                    "tc": 5.7, "ldl": 3.7, "hdl": 1.05, "alt": 42}),
    ("2026-11-17", {"sex": "male", "age": 26, "height": 176, "weight": 79.0,
                    "sbp": 140, "dbp": 90, "fast_glucose": 6.4, "tg": 2.1,
                    "tc": 6.0, "ldl": 4.0, "hdl": 0.98, "alt": 46}),
    ("2026-12-02", {"sex": "male", "age": 26, "height": 176, "weight": 79.5,
                    "sbp": 146, "dbp": 94, "fast_glucose": 6.7, "tg": 2.4,
                    "tc": 6.3, "ldl": 4.2, "hdl": 0.94, "alt": 48}),
]


def seed() -> str:
    db.init_db()
    conn = db.get_conn()
    try:
        conn.execute("BEGIN IMMEDIATE")
        patient = conn.execute("SELECT role FROM users WHERE username=?", (PATIENT,)).fetchone()
        doctor = conn.execute("SELECT role FROM users WHERE username=?", (DOCTOR,)).fetchone()
        if not patient or patient["role"] != "user" or not doctor or doctor["role"] != "doctor":
            raise RuntimeError("需要现有 test 普通用户和 doctor 医生账号；未写入任何数据")
        if conn.execute("SELECT 1 FROM records WHERE username=? AND raw_text LIKE ? LIMIT 1",
                        (PATIENT, MARKER + "%")).fetchone():
            conn.rollback()
            return "本批演示数据已存在，未重复插入"

        record_ids = []
        for day, values in REPORTS:
            metrics = dict(values)
            metrics["bmi"] = round(values["weight"] / (values["height"] / 100) ** 2, 2)
            metrics.update({"_check_type": "general", "_custom_metrics": [],
                            "_exam_date": day, "_demo_seed": "review-v1"})
            description = (f"{MARKER} {day} 体检：血压 {values['sbp']}/{values['dbp']} mmHg，"
                           f"空腹血糖 {values['fast_glucose']} mmol/L，LDL {values['ldl']} mmol/L。"
                           "全部数值均为虚构，仅供功能演示。")
            report = {"source": "local_rules", "risk_level": "medium",
                      "summary": "【演示数据】血压、空腹血糖及血脂变化供演示使用；不代表真实体检结果。",
                      "departments": []}
            cur = conn.execute("""
                INSERT INTO records(username, raw_text, parsed_json, report_json, record_time)
                VALUES (?, ?, ?, ?, ?)
            """, (PATIENT, description, json.dumps(metrics, ensure_ascii=False),
                  json.dumps(report, ensure_ascii=False), day + " 09:00:00"))
            record_ids.append(cur.lastrowid)

        questions = [
            (record_ids[0], "completed", "【演示】血压和血糖偏高，后续应怎样复查？", "【演示】偶有头晕，暂无明确慢性病诊断。", "2026-11-03 10:00:00"),
            (record_ids[1], "in_progress", "【演示】这次血脂和血压变化需要关注吗？", "【演示】近期工作较忙，作息不规律。", "2026-11-18 10:00:00"),
            (record_ids[2], "pending", "【演示】请解读最新报告，并建议复查安排。", "【演示】希望比较最近三次体检结果。", "2026-12-02 10:00:00"),
        ]
        request_ids = []
        for record_id, status, question, symptoms, created_at in questions:
            cur = conn.execute("""
                INSERT INTO review_requests(record_id, username, symptoms, question, status,
                                            doctor_username, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (record_id, PATIENT, symptoms, question, status,
                  DOCTOR if status != "pending" else None, created_at, created_at))
            request_ids.append(cur.lastrowid)

        diagnosis = conn.execute("""
            INSERT INTO diagnoses(record_id, doctor_username, title, impression, advice, follow_up, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (record_ids[0], DOCTOR, "【演示】模拟医生意见",
              "【演示意见】本次体检血压及空腹血糖偏高，需结合规范复测结果和病史评估。",
              "【演示意见】建议记录血压、保持规律作息，并在医疗机构复查；请勿依据样例自行诊断或调整用药。",
              "【演示】建议复查血压和空腹血糖。", "2026-11-04 10:00:00"))
        conn.execute("""
            UPDATE review_requests SET diagnosis_id=?, followup_exam=?, followup_date=?, updated_at=? WHERE id=?
        """, (diagnosis.lastrowid, "【演示】血压规范复测、空腹血糖复查", "2026-12-20",
              "2026-11-04 10:00:00", request_ids[0]))
        conn.execute("""
            INSERT INTO audit_logs(actor_username, action, target_username, created_at)
            VALUES (?, 'demo.seed_review_workflow', ?, ?)
        """, (DOCTOR, PATIENT, datetime.now().isoformat(timespec="seconds")))
        conn.commit()
        return f"已为 {PATIENT} 新增 {len(record_ids)} 份演示报告、{len(request_ids)} 条解读申请（待接单/处理中/已回复各1条）"
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    print(seed())
