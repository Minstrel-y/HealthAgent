import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

import auth
import config
import db
from routers import analysis_router, auth_router, records_router, staff_router


class ConsentSecurityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_patch = patch.object(db, "DB_PATH", Path(self.temp.name) / "consent.db")
        self.db_patch.start()
        db.init_db()
        db.create_user("alice", "oldpassword123")
        db.create_user("doctor", "doctorpassword123", role="doctor")
        self.app = FastAPI()
        self.app.include_router(auth_router.router)
        self.app.include_router(records_router.router)
        self.app.include_router(analysis_router.router)
        self.app.include_router(staff_router.staff)
        self.client = TestClient(self.app)

    def tearDown(self):
        self.db_patch.stop()
        self.temp.cleanup()

    def headers(self, username):
        return {"Authorization": f"Bearer {auth.create_token(username)}"}

    def test_health_consent_required_and_local_mode_avoids_model(self):
        headers = self.headers("alice")
        data = {"metrics": {"sbp": 128}, "raw_text": "收缩压128"}
        self.assertEqual(self.client.post("/api/records", json=data, headers=headers).status_code, 403)
        saved = self.client.put("/api/auth/consents", json={"health_data": True, "external_ai": False}, headers=headers)
        self.assertEqual(saved.status_code, 200)
        with patch.object(records_router.report_service, "generate_report") as model:
            created = self.client.post("/api/records", json=data, headers=headers)
        self.assertEqual(created.status_code, 200)
        self.assertEqual(created.json()["report"]["source"], "local_rules")
        model.assert_not_called()
        self.assertEqual(self.client.post("/api/chat", json={"question": "你好"}, headers=headers).status_code, 403)
        self.assertEqual(self.client.post("/api/records/1/report", headers=headers).status_code, 403)

    def test_deleted_and_old_password_tokens_fail(self):
        old_headers = self.headers("alice")
        changed = self.client.put("/api/auth/password", json={"current_password": "oldpassword123",
                                                          "new_password": "newpassword456"}, headers=old_headers)
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(self.client.get("/api/auth/profile", headers=old_headers).status_code, 401)
        self.assertTrue(db.verify_user("alice", "newpassword456"))
        new_headers = self.headers("alice")
        conn = db.get_conn()
        try:
            conn.execute("DELETE FROM users WHERE username='alice'")
            conn.commit()
        finally:
            conn.close()
        self.assertEqual(self.client.get("/api/auth/profile", headers=new_headers).status_code, 401)

    def test_doctor_can_browse_all_patient_records(self):
        db.update_user_consents("alice", health=True, ai=False)
        db.insert_record("alice", "体检", {"sbp": 128})
        patients = self.client.get("/api/staff/patients", headers=self.headers("doctor")).json()["patients"]
        self.assertEqual([item["username"] for item in patients], ["alice"])
        self.assertEqual(self.client.get("/api/staff/patients/alice/records",
                                         headers=self.headers("doctor")).status_code, 200)
        self.assertEqual(len(self.client.get("/api/staff/patients/alice/records",
                                             headers=self.headers("doctor")).json()["records"]), 1)

    def test_production_config_rejects_unsafe_defaults(self):
        with patch.object(config, "APP_ENV", "production"):
            with self.assertRaises(RuntimeError):
                config.validate_runtime_config()

    def test_login_attempts_lock_account_temporarily(self):
        for _ in range(db.LOGIN_MAX_ATTEMPTS):
            response = self.client.post("/api/auth/login", json={"username": "alice", "password": "wrong"})
            self.assertEqual(response.status_code, 401)
        blocked = self.client.post("/api/auth/login", json={"username": "alice", "password": "oldpassword123"})
        self.assertEqual(blocked.status_code, 429)
        self.assertGreater(db.login_retry_after("alice"), 0)
        db.clear_login_failures("alice")
        self.assertEqual(self.client.post("/api/auth/login", json={"username": "alice",
                           "password": "oldpassword123"}).status_code, 200)

    def test_invalid_avatar_bytes_rejected(self):
        response = self.client.post("/api/auth/avatar", headers=self.headers("alice"),
                                    files={"file": ("fake.png", b"not an image", "image/png")})
        self.assertEqual(response.status_code, 400)

    def test_production_disables_console_phone_code(self):
        with patch.object(auth_router, "PHONE_LOGIN_ENABLED", False):
            response = self.client.post("/api/auth/phone/send-code", json={"phone": "13800138000"})
        self.assertEqual(response.status_code, 503)


if __name__ == "__main__":
    unittest.main()
