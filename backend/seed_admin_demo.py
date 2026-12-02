"""为现有 admin/demo_ui 账号补管理员数据维护演示数据。重复运行不会新增记录。"""

import json

import db


MARKER = "【管理员演示样例 admin-v1】"


def _metrics(day: str, weight: float, sbp: int, dbp: int, glucose: float) -> dict:
    return {
        "sex": "male", "age": 32, "height": 175, "weight": weight,
        "bmi": round(weight / 1.75 ** 2, 2), "sbp": sbp, "dbp": dbp,
        "fast_glucose": glucose, "tg": 2.1, "tc": 5.8,
        "_check_type": "general", "_custom_metrics": [],
        "_exam_date": day, "_demo_seed": "admin-v1",
    }


def seed() -> str:
    db.init_db()
    admin = db.get_user_row("admin")
    patient = db.get_user_row("demo_ui")
    if not admin or admin["role"] != "admin" or not patient or patient["role"] != "user":
        raise RuntimeError("需要现有 admin 管理员和 demo_ui 普通用户账号；未写入数据")
    def existing(day: str):
        conn = db.get_conn()
        try:
            return conn.execute("SELECT id, parsed_json FROM records WHERE username=? AND raw_text LIKE ? LIMIT 1",
                                ("demo_ui", MARKER + "%" + day + "%")).fetchone()
        finally:
            conn.close()

    first = _metrics("2026-05-15", 80.0, 130, 82, 6.0)
    first_row = existing("2026-05-15")
    first_id = first_row["id"] if first_row else db.admin_create_record(
        "admin", "demo_ui", f"{MARKER} 第一份体检报告：2026-05-15；数值均为虚构。", first)
    second = _metrics("2026-11-15", 82.5, 138, 88, 6.3)
    second_row = existing("2026-11-15")
    second_id = second_row["id"] if second_row else db.admin_create_record(
        "admin", "demo_ui", f"{MARKER} 第二份体检报告：2026-11-15；数值均为虚构。", second)
    # 模拟管理员核对后修正识别值；保留真实的 admin.update_record 审计事件。
    corrected = dict(second)
    corrected["fast_glucose"] = 6.4
    if not second_row or json.loads(second_row["parsed_json"] or "{}").get("fast_glucose") != 6.4:
        db.admin_update_record(
            "admin", second_id,
            f"{MARKER} 第二份体检报告：2026-11-15。空腹血糖经人工核对修正为 6.4 mmol/L；全部为虚构样例。",
            corrected)
    if first_row and second_row:
        return "管理员演示数据已存在，未重复插入"
    return f"已为 demo_ui 补充管理员演示报告（#{first_id}、#{second_id}），产生新增与修正审计记录"


if __name__ == "__main__":
    print(seed())
