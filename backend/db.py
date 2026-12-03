"""数据层：SQLite。所有 SQL 参数化，避免注入。"""
import hashlib
import hmac
import json
import secrets
import sqlite3
import time
from datetime import datetime

from config import DB_PATH, JWT_SECRET


def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def _add_column_if_missing(conn, table: str, column: str, decl: str):
    cols = [r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")


def init_db():
    conn = get_conn()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            username   TEXT UNIQUE NOT NULL,
            pwd_hash   TEXT NOT NULL,
            salt       TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS records (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            username    TEXT NOT NULL,
            raw_text    TEXT,
            parsed_json TEXT,
            report_json TEXT,
            record_time TEXT NOT NULL
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_records_user ON records(username, record_time)")

    # ---- 用户个人资料（头像、昵称、性别生日、字号偏好、微信身份）----
    _add_column_if_missing(conn, "users", "nickname", "TEXT")
    _add_column_if_missing(conn, "users", "avatar", "TEXT")
    _add_column_if_missing(conn, "users", "sex", "TEXT")
    _add_column_if_missing(conn, "users", "birthday", "TEXT")
    _add_column_if_missing(conn, "users", "font_scale", "REAL")
    _add_column_if_missing(conn, "users", "wechat_openid", "TEXT")
    _add_column_if_missing(conn, "users", "phone", "TEXT")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_phone ON users(phone) WHERE phone IS NOT NULL")
    # RBAC：旧账号默认普通用户；不会清空任何现有数据
    _add_column_if_missing(conn, "users", "role", "TEXT NOT NULL DEFAULT 'user'")
    _add_column_if_missing(conn, "users", "health_consent_at", "TEXT")
    _add_column_if_missing(conn, "users", "ai_consent_at", "TEXT")
    _add_column_if_missing(conn, "users", "token_version", "INTEGER NOT NULL DEFAULT 0")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS diagnoses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            record_id INTEGER NOT NULL REFERENCES records(id) ON DELETE CASCADE,
            doctor_username TEXT NOT NULL,
            title TEXT NOT NULL,
            impression TEXT NOT NULL,
            advice TEXT NOT NULL,
            follow_up TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_diagnoses_record ON diagnoses(record_id, created_at)")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS record_ai_reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            record_id INTEGER NOT NULL REFERENCES records(id) ON DELETE CASCADE,
            doctor_username TEXT NOT NULL,
            decision TEXT NOT NULL CHECK(decision IN ('accepted','revised','rejected')),
            conclusion TEXT NOT NULL,
            advice TEXT NOT NULL DEFAULT '',
            note TEXT NOT NULL DEFAULT '',
            report_hash TEXT NOT NULL,
            report_snapshot TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_record_ai_reviews_record ON record_ai_reviews(record_id, id DESC)")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS review_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            record_id INTEGER NOT NULL REFERENCES records(id) ON DELETE CASCADE,
            username TEXT NOT NULL,
            symptoms TEXT NOT NULL DEFAULT '',
            question TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            doctor_username TEXT,
            diagnosis_id INTEGER REFERENCES diagnoses(id) ON DELETE SET NULL,
            followup_exam TEXT NOT NULL DEFAULT '',
            followup_date TEXT,
            followup_done INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_review_status ON review_requests(status, created_at)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_review_user ON review_requests(username, created_at)")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            actor_username TEXT NOT NULL,
            action TEXT NOT NULL,
            target_username TEXT,
            record_id INTEGER,
            created_at TEXT NOT NULL
        )
    """)

    # ---- 微信扫码会话：二维码 -> 轮询 -> 登录 ----
    conn.execute("""
        CREATE TABLE IF NOT EXISTS wechat_sessions (
            ticket     TEXT PRIMARY KEY,
            status     TEXT NOT NULL,
            username   TEXT,
            openid     TEXT,
            created_at TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS phone_codes (
            phone TEXT PRIMARY KEY,
            code_hash TEXT NOT NULL,
            expires_at INTEGER NOT NULL,
            sent_at INTEGER NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS login_attempts (
            identity_hash TEXT PRIMARY KEY,
            attempts INTEGER NOT NULL,
            first_failed_at INTEGER NOT NULL,
            locked_until INTEGER NOT NULL DEFAULT 0
        )
    """)
    conn.commit()
    conn.close()


# ------------------------------------------------------------------ 个人资料
def get_user_row(username: str):
    conn = get_conn()
    try:
        return conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    finally:
        conn.close()


def get_profile(username: str) -> dict:
    row = get_user_row(username)
    return {
        "username": username,
        "role": (row["role"] if row and row["role"] else "user"),
        "nickname": (row["nickname"] if row and row["nickname"] else username),
        "avatar": (row["avatar"] if row and row["avatar"] else ""),
        "sex": (row["sex"] if row and row["sex"] else "unknown"),
        "birthday": (row["birthday"] if row and row["birthday"] else ""),
        "font_scale": (row["font_scale"] if row and row["font_scale"] else 1.0),
        "created_at": (row["created_at"] if row else ""),
        "health_consent_at": (row["health_consent_at"] if row else None),
        "ai_consent_at": (row["ai_consent_at"] if row else None),
    }


def user_has_consent(username: str, kind: str) -> bool:
    if kind not in ("health", "ai"):
        return False
    row = get_user_row(username)
    return bool(row and row[f"{kind}_consent_at"])


def update_user_consents(username: str, health: bool, ai: bool) -> dict:
    if ai and not health:
        raise ValueError("同意外部 AI 处理前须先同意体检数据处理")
    now = datetime.now().isoformat(timespec="seconds")
    conn = get_conn()
    try:
        row = conn.execute("SELECT health_consent_at, ai_consent_at FROM users WHERE username=?", (username,)).fetchone()
        if not row:
            raise ValueError("账号不存在")
        conn.execute("""
            UPDATE users SET health_consent_at=?, ai_consent_at=? WHERE username=?
        """, (row["health_consent_at"] or now if health else None,
              row["ai_consent_at"] or now if ai else None, username))
        conn.commit()
        return get_profile(username)
    finally:
        conn.close()


_PROFILE_FIELDS = ("nickname", "avatar", "sex", "birthday", "font_scale")


def update_profile(username: str, patch: dict) -> dict:
    sets, values = [], []
    for k in _PROFILE_FIELDS:
        if k in patch and patch[k] is not None:
            sets.append(f"{k} = ?")
            values.append(patch[k])
    if sets:
        values.append(username)
        conn = get_conn()
        try:
            conn.execute(f"UPDATE users SET {', '.join(sets)} WHERE username = ?", values)
            conn.commit()
        finally:
            conn.close()
    return get_profile(username)


def get_user_by_openid(openid: str):
    if not openid:
        return None
    conn = get_conn()
    try:
        return conn.execute("SELECT * FROM users WHERE wechat_openid = ?", (openid,)).fetchone()
    finally:
        conn.close()


ITERATIONS = 200_000


def hash_password(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), ITERATIONS).hex()


def create_user(username: str, password: str, openid: str = "", role: str = "user") -> bool:
    username = (username or "").strip()
    if not username or not password or role not in ("user", "doctor", "admin"):
        return False
    salt = secrets.token_hex(16)
    conn = get_conn()
    try:
        conn.execute(
            "INSERT INTO users (username, pwd_hash, salt, created_at, wechat_openid, role) VALUES (?, ?, ?, ?, ?, ?)",
            (username, hash_password(password, salt), salt,
             datetime.now().strftime("%Y-%m-%d %H:%M:%S"), openid or None, role),
        )
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()


# ------------------------------------------------------------ 手机验证码登录
PHONE_CODE_TTL = 300
PHONE_CODE_COOLDOWN = 60
PHONE_CODE_MAX_ATTEMPTS = 5


def _phone_code_hash(phone: str, code: str) -> str:
    return hmac.new(JWT_SECRET.encode(), f"{phone}:{code}".encode(), hashlib.sha256).hexdigest()


def issue_phone_code(phone: str) -> tuple[str | None, int]:
    """返回本地演示验证码；冷却期内返回剩余秒数。"""
    now = int(time.time())
    conn = get_conn()
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT sent_at FROM phone_codes WHERE phone = ?", (phone,)).fetchone()
        if row and now - row["sent_at"] < PHONE_CODE_COOLDOWN:
            conn.commit()
            return None, PHONE_CODE_COOLDOWN - (now - row["sent_at"])
        code = f"{secrets.randbelow(1_000_000):06d}"
        conn.execute("""
            INSERT INTO phone_codes (phone, code_hash, expires_at, sent_at, attempts)
            VALUES (?, ?, ?, ?, 0)
            ON CONFLICT(phone) DO UPDATE SET code_hash=excluded.code_hash,
                expires_at=excluded.expires_at, sent_at=excluded.sent_at, attempts=0
        """, (phone, _phone_code_hash(phone, code), now + PHONE_CODE_TTL, now))
        conn.commit()
        return code, 0
    finally:
        conn.close()


def consume_phone_code(phone: str, code: str) -> bool:
    """验证码限次且只使用一次；验证和删除在同一事务中完成。"""
    now = int(time.time())
    conn = get_conn()
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT code_hash, expires_at, attempts FROM phone_codes WHERE phone = ?", (phone,)).fetchone()
        if not row:
            conn.commit()
            return False
        if row["expires_at"] <= now or row["attempts"] >= PHONE_CODE_MAX_ATTEMPTS:
            conn.execute("DELETE FROM phone_codes WHERE phone = ?", (phone,))
            conn.commit()
            return False
        if not hmac.compare_digest(row["code_hash"], _phone_code_hash(phone, code)):
            conn.execute("UPDATE phone_codes SET attempts = attempts + 1 WHERE phone = ?", (phone,))
            conn.commit()
            return False
        conn.execute("DELETE FROM phone_codes WHERE phone = ?", (phone,))
        conn.commit()
        return True
    finally:
        conn.close()


def ensure_phone_user(phone: str) -> str:
    """同一手机号固定映射到一个普通用户，不与旧用户名账号混用。"""
    conn = get_conn()
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT username FROM users WHERE phone = ?", (phone,)).fetchone()
        if row:
            conn.commit()
            return row["username"]
        username = "phone_" + secrets.token_hex(8)
        salt = secrets.token_hex(16)
        conn.execute("""
            INSERT INTO users (username, pwd_hash, salt, created_at, phone, nickname, role)
            VALUES (?, ?, ?, ?, ?, ?, 'user')
        """, (username, hash_password(secrets.token_urlsafe(32), salt), salt,
              datetime.now().strftime("%Y-%m-%d %H:%M:%S"), phone, "手机用户" + phone[-4:]))
        conn.commit()
        return username
    finally:
        conn.close()


# ------------------------------------------------------------ 微信扫码会话
TICKET_TTL_SECONDS = 300  # 二维码 5 分钟内有效


def create_wechat_session() -> str:
    ticket = secrets.token_urlsafe(16)
    conn = get_conn()
    try:
        conn.execute(
            "INSERT INTO wechat_sessions (ticket, status, created_at) VALUES (?, 'pending', ?)",
            (ticket, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        )
        conn.commit()
    finally:
        conn.close()
    return ticket


def get_wechat_session(ticket: str):
    row = None
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM wechat_sessions WHERE ticket = ?", (ticket,)).fetchone()
    finally:
        conn.close()
    if not row:
        return None
    created = datetime.strptime(row["created_at"], "%Y-%m-%d %H:%M:%S")
    age = (datetime.now() - created).total_seconds()
    d = {"ticket": row["ticket"], "status": row["status"], "username": row["username"], "age": age}
    if d["status"] == "pending" and age > TICKET_TTL_SECONDS:
        d["status"] = "expired"
    return d


def confirm_wechat_session(ticket: str, username: str, openid: str = "") -> bool:
    conn = get_conn()
    try:
        cur = conn.execute(
            "UPDATE wechat_sessions SET status='confirmed', username=?, openid=? WHERE ticket=? AND status='pending'",
            (username, openid or None, ticket),
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def ensure_openid_user(openid: str, nickname: str = "", avatar: str = ""):
    """微信身份首次登录时创建账号（随机内部密码，无法用于密码登录）。"""
    row = get_user_by_openid(openid)
    if row:
        return row["username"]
    username = "wx_" + openid[-10:].lower()
    if get_user_row(username):
        username = "wx_" + secrets.token_hex(4)
    if not create_user(username, secrets.token_urlsafe(16), openid=openid):
        return None
    patch = {}
    if nickname:
        patch["nickname"] = nickname
    if avatar:
        patch["avatar"] = avatar
    if patch:
        update_profile(username, patch)
    return username


def verify_user(username: str, password: str) -> bool:
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT pwd_hash, salt FROM users WHERE username = ?", ((username or "").strip(),)
        ).fetchone()
        if row is None:
            return False
        return hmac.compare_digest(row["pwd_hash"], hash_password(password or "", row["salt"]))
    finally:
        conn.close()


LOGIN_WINDOW_SECONDS = 15 * 60
LOGIN_MAX_ATTEMPTS = 5


def _login_identity(username: str) -> str:
    return hmac.new(JWT_SECRET.encode(), username.strip().lower().encode(), hashlib.sha256).hexdigest()


def login_retry_after(username: str) -> int:
    now = int(time.time())
    conn = get_conn()
    try:
        row = conn.execute("SELECT locked_until FROM login_attempts WHERE identity_hash=?",
                           (_login_identity(username),)).fetchone()
        return max(0, row["locked_until"] - now) if row else 0
    finally:
        conn.close()


def record_login_failure(username: str) -> None:
    now = int(time.time())
    key = _login_identity(username)
    conn = get_conn()
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT attempts, first_failed_at FROM login_attempts WHERE identity_hash=?", (key,)).fetchone()
        attempts = row["attempts"] + 1 if row and now - row["first_failed_at"] < LOGIN_WINDOW_SECONDS else 1
        first = row["first_failed_at"] if row and now - row["first_failed_at"] < LOGIN_WINDOW_SECONDS else now
        locked_until = now + LOGIN_WINDOW_SECONDS if attempts >= LOGIN_MAX_ATTEMPTS else 0
        conn.execute("""
            INSERT INTO login_attempts(identity_hash, attempts, first_failed_at, locked_until)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(identity_hash) DO UPDATE SET attempts=excluded.attempts,
                first_failed_at=excluded.first_failed_at, locked_until=excluded.locked_until
        """, (key, attempts, first, locked_until))
        conn.commit()
    finally:
        conn.close()


def clear_login_failures(username: str) -> None:
    conn = get_conn()
    try:
        conn.execute("DELETE FROM login_attempts WHERE identity_hash=?", (_login_identity(username),))
        conn.commit()
    finally:
        conn.close()


def change_user_password(username: str, current_password: str, new_password: str) -> bool:
    conn = get_conn()
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT pwd_hash, salt FROM users WHERE username=?", (username,)).fetchone()
        if not row or not hmac.compare_digest(row["pwd_hash"], hash_password(current_password, row["salt"])):
            conn.rollback()
            return False
        salt = secrets.token_hex(16)
        conn.execute("""
            UPDATE users SET pwd_hash=?, salt=?, token_version=token_version+1 WHERE username=?
        """, (hash_password(new_password, salt), salt, username))
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def insert_record(username: str, raw_text: str, parsed: dict) -> int:
    conn = get_conn()
    try:
        cur = conn.execute(
            "INSERT INTO records (username, raw_text, parsed_json, record_time) VALUES (?, ?, ?, ?)",
            (username, raw_text, json.dumps(parsed or {}, ensure_ascii=False),
             datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def update_report(record_id: int, report: dict):
    conn = get_conn()
    try:
        conn.execute("UPDATE records SET report_json = ? WHERE id = ?",
                     (json.dumps(report, ensure_ascii=False), record_id))
        conn.commit()
    finally:
        conn.close()


def update_record(username: str, record_id: int, raw_text: str, parsed: dict) -> bool:
    """更新一条记录的结构化指标与原文；只允许本人操作，返回是否命中。"""
    conn = get_conn()
    try:
        cur = conn.execute(
            "UPDATE records SET raw_text = ?, parsed_json = ? WHERE id = ? AND username = ?",
            (raw_text, json.dumps(parsed or {}, ensure_ascii=False), record_id, username),
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def delete_record(username: str, record_id: int) -> bool:
    """删除一条记录；只允许本人操作，返回是否命中。"""
    conn = get_conn()
    try:
        cur = conn.execute(
            "DELETE FROM records WHERE id = ? AND username = ?", (record_id, username)
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def _row_to_dict(r) -> dict:
    try:
        parsed = json.loads(r["parsed_json"]) if r["parsed_json"] else {}
    except (ValueError, TypeError):
        parsed = {}
    try:
        report = json.loads(r["report_json"]) if r["report_json"] else None
    except (ValueError, TypeError):
        report = None
    return {
        "id": r["id"],
        "record_time": r["record_time"],
        "raw_text": r["raw_text"],
        "parsed_data": parsed,
        "report": report,
    }


def get_records(username: str) -> list:
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT id, record_time, raw_text, parsed_json, report_json FROM records "
            "WHERE username = ? ORDER BY record_time ASC", (username,)
        ).fetchall()
    finally:
        conn.close()
    return [_row_to_dict(r) for r in rows]


def get_record(username: str, record_id: int):
    conn = get_conn()
    try:
        r = conn.execute(
            "SELECT id, record_time, raw_text, parsed_json, report_json FROM records "
            "WHERE username = ? AND id = ?", (username, record_id)
        ).fetchone()
    finally:
        conn.close()
    return _row_to_dict(r) if r else None


# ------------------------------------------------------------------ RBAC / 医生工作台

def list_staff_patients(role: str = "doctor", q: str = "", limit: int = 100) -> list:
    """医生只查看患者角色；管理员可查看所有账号（含医护人员）。"""
    limit = max(1, min(int(limit), 100))
    conn = get_conn()
    try:
        sql = "SELECT username, nickname, role, sex, created_at FROM users WHERE 1=1"
        args = []
        if role != "admin":
            sql += " AND role = 'user'"
        if q:
            sql += " AND (username LIKE ? OR nickname LIKE ?)"
            args.extend([f"%{q}%", f"%{q}%"])
        sql += " ORDER BY created_at DESC, id DESC LIMIT ?"
        args.append(limit)
        return [dict(r) for r in conn.execute(sql, args).fetchall()]
    finally:
        conn.close()


def doctor_can_access_patient(doctor_username: str, patient_username: str) -> bool:
    # 医生工作台的患者档案面向全部普通用户；申请记录只负责诊断回复流程。
    row = get_user_row(patient_username)
    return bool(row and row["role"] == "user")


def list_doctor_patients(doctor_username: str, q: str = "", limit: int = 100) -> list:
    conn = get_conn()
    try:
        sql = """
            SELECT u.username, u.nickname, u.role, u.sex, u.created_at
            FROM users u WHERE u.role='user'
        """
        args = []
        if q:
            sql += " AND (u.username LIKE ? OR u.nickname LIKE ?)"
            args.extend([f"%{q}%"] * 2)
        sql += " ORDER BY u.created_at DESC, u.id DESC LIMIT ?"
        args.append(max(1, min(limit, 100)))
        return [dict(row) for row in conn.execute(sql, args).fetchall()]
    finally:
        conn.close()


def list_managed_users(q: str = "", role: str = "", limit: int = 20, offset: int = 0) -> dict:
    """管理员账号列表及概览；只返回管理页面需要的非敏感字段。"""
    where = " WHERE 1=1"
    args = []
    if q:
        where += " AND (u.username LIKE ? OR u.nickname LIKE ? OR u.phone LIKE ?)"
        args.extend([f"%{q}%"] * 3)
    if role:
        where += " AND u.role=?"
        args.append(role)
    conn = get_conn()
    try:
        total = conn.execute("SELECT COUNT(*) FROM users u" + where, args).fetchone()[0]
        rows = conn.execute("""
            SELECT u.username, u.nickname, u.role, u.phone, u.created_at,
                   COUNT(r.id) AS record_count, MAX(r.record_time) AS latest_record_time
            FROM users u LEFT JOIN records r ON r.username=u.username
        """ + where + " GROUP BY u.id ORDER BY u.created_at DESC, u.id DESC LIMIT ? OFFSET ?",
            [*args, limit, offset]).fetchall()
        counts = {r["role"]: r["n"] for r in conn.execute(
            "SELECT role, COUNT(*) AS n FROM users GROUP BY role").fetchall()}
        return {"users": [dict(r) for r in rows], "total": total,
                "stats": {"total": sum(counts.values()), "user": counts.get("user", 0),
                          "doctor": counts.get("doctor", 0), "admin": counts.get("admin", 0)}}
    finally:
        conn.close()


def admin_delete_user(actor: str, username: str) -> dict | None:
    """原子删除账号与其体检数据；保留审计记录。"""
    if actor == username:
        raise ValueError("不能删除当前登录的管理员账号")
    conn = get_conn()
    try:
        conn.execute("BEGIN IMMEDIATE")
        target = conn.execute("SELECT username, phone FROM users WHERE username=?", (username,)).fetchone()
        if not target:
            conn.rollback()
            return None
        record_count = conn.execute("SELECT COUNT(*) FROM records WHERE username=?", (username,)).fetchone()[0]
        diagnosis_count = conn.execute("""
            SELECT COUNT(*) FROM diagnoses WHERE record_id IN
            (SELECT id FROM records WHERE username=?)
        """, (username,)).fetchone()[0]
        conn.execute("DELETE FROM records WHERE username=?", (username,))
        conn.execute("DELETE FROM review_requests WHERE username=?", (username,))
        conn.execute("DELETE FROM wechat_sessions WHERE username=?", (username,))
        if target["phone"]:
            conn.execute("DELETE FROM phone_codes WHERE phone=?", (target["phone"],))
        conn.execute("DELETE FROM users WHERE username=?", (username,))
        conn.execute("""
            INSERT INTO audit_logs(actor_username, action, target_username, created_at)
            VALUES (?, 'admin.delete_user', ?, ?)
        """, (actor, username, datetime.now().isoformat(timespec="seconds")))
        conn.commit()
        return {"username": username, "deleted_records": record_count,
                "deleted_diagnoses": diagnosis_count}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_record_global(record_id: int):
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT username, id, record_time, raw_text, parsed_json, report_json "
            "FROM records WHERE id = ?", (record_id,)
        ).fetchone()
        return ({"username": row["username"], **_row_to_dict(row)}) if row else None
    finally:
        conn.close()


def list_diagnoses_for_record(record_id: int) -> list:
    conn = get_conn()
    try:
        return [dict(r) for r in conn.execute(
            "SELECT id, record_id, doctor_username, title, impression, advice, follow_up, created_at "
            "FROM diagnoses WHERE record_id=? ORDER BY id DESC", (record_id,)
        ).fetchall()]
    finally:
        conn.close()


def record_ai_review(record_id: int) -> dict | None:
    conn = get_conn()
    try:
        row = conn.execute("""
            SELECT v.*, r.report_json FROM record_ai_reviews v
            JOIN records r ON r.id=v.record_id
            WHERE v.record_id=? ORDER BY v.id DESC LIMIT 1
        """, (record_id,)).fetchone()
        if not row:
            return None
        item = dict(row)
        current_report = json.loads(item.pop("report_json") or "null")
        item["report_snapshot"] = json.loads(item["report_snapshot"] or "null")
        current_hash = hashlib.sha256(json.dumps(current_report, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        item["status"] = "stale" if current_hash != item["report_hash"] else item["decision"]
        return item
    finally:
        conn.close()


def record_ai_review_history(record_id: int) -> list:
    conn = get_conn()
    try:
        row = conn.execute("SELECT report_json FROM records WHERE id=?", (record_id,)).fetchone()
        if not row:
            return []
        current_report = json.loads(row["report_json"] or "null")
        current_hash = hashlib.sha256(json.dumps(current_report, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        rows = conn.execute("""
            SELECT id, doctor_username, decision, conclusion, advice, note, report_hash, created_at
            FROM record_ai_reviews WHERE record_id=? ORDER BY id DESC
        """, (record_id,)).fetchall()
        return [{**dict(item), "status": "stale" if item["report_hash"] != current_hash else item["decision"]}
                for item in rows]
    finally:
        conn.close()


def save_record_ai_review(record_id: int, doctor_username: str, data: dict) -> int:
    conn = get_conn()
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT report_json FROM records WHERE id=?", (record_id,)).fetchone()
        if not row:
            raise ValueError("体检记录不存在")
        report = json.loads(row["report_json"] or "null")
        if not report:
            raise ValueError("该报告尚无 AI 评定，暂不能审核")
        snapshot = json.dumps(report, ensure_ascii=False, sort_keys=True)
        report_hash = hashlib.sha256(snapshot.encode()).hexdigest()
        now = datetime.now().isoformat(timespec="seconds")
        cur = conn.execute("""
            INSERT INTO record_ai_reviews(record_id, doctor_username, decision, conclusion, advice,
                                          note, report_hash, report_snapshot, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (record_id, doctor_username, data["decision"], data["conclusion"],
              data.get("advice", ""), data.get("note", ""), report_hash, snapshot, now))
        conn.execute("""
            INSERT INTO audit_logs(actor_username, action, target_username, record_id, created_at)
            SELECT ?, ?, username, id, ? FROM records WHERE id=?
        """, (doctor_username, f"doctor.ai_review.{data['decision']}", now, record_id))
        conn.commit()
        return cur.lastrowid
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def add_diagnosis(record_id: int, doctor_username: str, data: dict) -> int:
    conn = get_conn()
    try:
        if not conn.execute("SELECT 1 FROM records WHERE id=?", (record_id,)).fetchone():
            raise ValueError("记录不存在")
        cur = conn.execute("""
            INSERT INTO diagnoses(record_id, doctor_username, title, impression, advice, follow_up, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (record_id, doctor_username, data["title"], data["impression"],
              data["advice"], data.get("follow_up", ""), datetime.now().isoformat(timespec="seconds")))
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def list_my_diagnoses(username: str) -> list:
    conn = get_conn()
    try:
        return [dict(r) for r in conn.execute("""
            SELECT d.id, d.record_id, d.doctor_username, d.title, d.impression,
                   d.advice, d.follow_up, d.created_at, r.record_time
            FROM diagnoses d JOIN records r ON r.id = d.record_id
            WHERE r.username=? ORDER BY d.id DESC
        """, (username,)).fetchall()]
    finally:
        conn.close()


def create_review_request(username: str, record_id: int, symptoms: str, question: str) -> int:
    conn = get_conn()
    try:
        conn.execute("BEGIN IMMEDIATE")
        if not conn.execute("SELECT 1 FROM records WHERE id=? AND username=?", (record_id, username)).fetchone():
            raise ValueError("体检报告不存在")
        if conn.execute("""
            SELECT 1 FROM review_requests WHERE record_id=? AND username=? AND status IN ('pending','in_progress')
        """, (record_id, username)).fetchone():
            raise ValueError("该报告已有待处理的解读申请")
        now = datetime.now().isoformat(timespec="seconds")
        cur = conn.execute("""
            INSERT INTO review_requests(record_id, username, symptoms, question, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (record_id, username, symptoms, question, now, now))
        conn.commit()
        return cur.lastrowid
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def list_review_requests(username: str | None = None, status: str = "", doctor_username: str | None = None) -> list:
    conn = get_conn()
    try:
        where, args = [], []
        if username:
            where.append("q.username=?")
            args.append(username)
        if status:
            where.append("q.status=?")
            args.append(status)
        if doctor_username:
            where.append("(q.status='pending' OR q.doctor_username=?)")
            args.append(doctor_username)
        sql = """
            SELECT q.*, r.record_time, r.parsed_json, u.nickname,
                   d.title, d.impression, d.advice, d.follow_up, d.created_at AS replied_at
            FROM review_requests q
            JOIN records r ON r.id=q.record_id
            LEFT JOIN users u ON u.username=q.username
            LEFT JOIN diagnoses d ON d.id=q.diagnosis_id
        """
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY q.created_at DESC, q.id DESC"
        rows = conn.execute(sql, args).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            parsed = json.loads(item.pop("parsed_json") or "{}")
            item["parsed_data"] = ({"_exam_date": parsed.get("_exam_date")}
                                   if doctor_username and item["status"] == "pending" else parsed)
            if doctor_username and item["status"] == "pending":
                item["symptoms"] = ""
                item["question"] = ""
            result.append(item)
        return result
    finally:
        conn.close()


def claim_review_request(request_id: int, doctor_username: str) -> bool:
    conn = get_conn()
    try:
        now = datetime.now().isoformat(timespec="seconds")
        cur = conn.execute("""
            UPDATE review_requests SET status='in_progress', doctor_username=?, updated_at=?
            WHERE id=? AND status='pending'
        """, (doctor_username, now, request_id))
        if cur.rowcount:
            conn.execute("""
                INSERT INTO audit_logs(actor_username, action, target_username, record_id, created_at)
                SELECT ?, 'doctor.claim_review', username, record_id, ? FROM review_requests WHERE id=?
            """, (doctor_username, now, request_id))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def complete_review_request(request_id: int, doctor_username: str, data: dict) -> int:
    conn = get_conn()
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM review_requests WHERE id=?", (request_id,)).fetchone()
        if not row or row["status"] != "in_progress" or row["doctor_username"] != doctor_username:
            raise ValueError("申请不存在、已处理，或尚未由当前医生接单")
        now = datetime.now().isoformat(timespec="seconds")
        cur = conn.execute("""
            INSERT INTO diagnoses(record_id, doctor_username, title, impression, advice, follow_up, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (row["record_id"], doctor_username, data["title"], data["impression"],
              data["advice"], data.get("follow_up", ""), now))
        conn.execute("""
            UPDATE review_requests SET status='completed', diagnosis_id=?, followup_exam=?,
                followup_date=?, updated_at=? WHERE id=?
        """, (cur.lastrowid, data.get("followup_exam", ""), data.get("followup_date"), now, request_id))
        conn.execute("""
            INSERT INTO audit_logs(actor_username, action, target_username, record_id, created_at)
            VALUES (?, 'doctor.complete_review', ?, ?, ?)
        """, (doctor_username, row["username"], row["record_id"], now))
        conn.commit()
        return cur.lastrowid
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def set_review_followup_done(request_id: int, username: str, done: bool) -> bool:
    conn = get_conn()
    try:
        cur = conn.execute("""
            UPDATE review_requests SET followup_done=?, updated_at=?
            WHERE id=? AND username=? AND status='completed' AND followup_exam<>''
        """, (int(done), datetime.now().isoformat(timespec="seconds"), request_id, username))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def audit_events(actor: str, action: str, target_username: str | None = None, record_id: int | None = None):
    conn = get_conn()
    try:
        conn.execute("""
            INSERT INTO audit_logs(actor_username, action, target_username, record_id, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, (actor, action, target_username, record_id, datetime.now().isoformat(timespec="seconds")))
        conn.commit()
    finally:
        conn.close()


def admin_update_record(actor: str, record_id: int, raw_text: str, parsed: dict) -> bool:
    """单个事务保存修改与审计，不能绕过授权直接对外暴露。"""
    conn = get_conn()
    try:
        row = conn.execute("SELECT username FROM records WHERE id=?", (record_id,)).fetchone()
        if not row:
            return False
        conn.execute("""
            UPDATE records SET raw_text=?, parsed_json=?, report_json=NULL WHERE id=?
        """, (raw_text, json.dumps(parsed, ensure_ascii=False), record_id))
        conn.execute("""
            INSERT INTO audit_logs(actor_username, action, target_username, record_id, created_at)
            VALUES (?, 'admin.update_record', ?, ?, ?)
        """, (actor, row["username"], record_id, datetime.now().isoformat(timespec="seconds")))
        conn.commit()
        return True
    finally:
        conn.close()


def admin_delete_record(actor: str, record_id: int) -> bool:
    conn = get_conn()
    try:
        row = conn.execute("SELECT username FROM records WHERE id=?", (record_id,)).fetchone()
        if not row:
            return False
        conn.execute("DELETE FROM records WHERE id=?", (record_id,))
        conn.execute("""
            INSERT INTO audit_logs(actor_username, action, target_username, record_id, created_at)
            VALUES (?, 'admin.delete_record', ?, ?, ?)
        """, (actor, row["username"], record_id, datetime.now().isoformat(timespec="seconds")))
        conn.commit()
        return True
    finally:
        conn.close()


def admin_create_record(actor: str, username: str, raw_text: str, parsed: dict) -> int:
    conn = get_conn()
    try:
        if not conn.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
            raise ValueError("用户不存在")
        cur = conn.execute("""
            INSERT INTO records(username, raw_text, parsed_json, record_time)
            VALUES (?, ?, ?, ?)
        """, (username, raw_text, json.dumps(parsed, ensure_ascii=False),
              datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        rid = cur.lastrowid
        conn.execute("""
            INSERT INTO audit_logs(actor_username, action, target_username, record_id, created_at)
            VALUES (?, 'admin.create_record', ?, ?, ?)
        """, (actor, username, rid, datetime.now().isoformat(timespec="seconds")))
        conn.commit()
        return rid
    finally:
        conn.close()


def admin_set_role(actor: str, username: str, role: str) -> bool:
    if role not in ("user", "doctor", "admin") or actor == username:
        return False
    conn = get_conn()
    try:
        cur = conn.execute("UPDATE users SET role=?, token_version=token_version+1 WHERE username=?", (role, username))
        if cur.rowcount:
            conn.execute("""
                INSERT INTO audit_logs(actor_username, action, target_username, created_at)
                VALUES (?, 'admin.change_role', ?, ?)
            """, (actor, username, datetime.now().isoformat(timespec="seconds")))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()
