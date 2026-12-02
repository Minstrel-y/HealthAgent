import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

import db
from routers import auth_router
from schemas import PhoneCodeRequest, PhoneLoginIn


class PhoneLoginTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_patch = patch.object(db, "DB_PATH", Path(self.tmp.name) / "test.db")
        self.db_patch.start()
        db.init_db()
        self.phone = "13800138000"

    def tearDown(self):
        self.db_patch.stop()
        self.tmp.cleanup()

    def test_code_login_creates_stable_user_and_cannot_replay(self):
        with patch.object(auth_router.logger, "warning") as log:
            sent = auth_router.send_phone_code(PhoneCodeRequest(phone=self.phone))
        code = log.call_args.args[2]
        self.assertEqual(sent["expires_in"], 300)
        self.assertRegex(code, r"^\d{6}$")

        token = auth_router.phone_login(PhoneLoginIn(phone=self.phone, code=code))
        self.assertEqual(token.role, "user")
        self.assertEqual(db.get_profile(token.username)["role"], "user")
        with self.assertRaises(HTTPException) as replay:
            auth_router.phone_login(PhoneLoginIn(phone=self.phone, code=code))
        self.assertEqual(replay.exception.status_code, 401)

        new_code, _ = db.issue_phone_code(self.phone)
        again = auth_router.phone_login(PhoneLoginIn(phone=self.phone, code=new_code))
        self.assertEqual(again.username, token.username)

    def test_cooldown_attempt_limit_and_expiry(self):
        code, _ = db.issue_phone_code(self.phone)
        self.assertIsNone(db.issue_phone_code(self.phone)[0])
        for _ in range(db.PHONE_CODE_MAX_ATTEMPTS):
            self.assertFalse(db.consume_phone_code(self.phone, "999999" if code != "999999" else "888888"))
        self.assertFalse(db.consume_phone_code(self.phone, code))

        code, _ = db.issue_phone_code(self.phone)
        conn = db.get_conn()
        try:
            conn.execute("UPDATE phone_codes SET expires_at = 0 WHERE phone = ?", (self.phone,))
            conn.commit()
        finally:
            conn.close()
        self.assertFalse(db.consume_phone_code(self.phone, code))

    def test_invalid_phone_is_rejected(self):
        with self.assertRaises(HTTPException) as error:
            auth_router.send_phone_code(PhoneCodeRequest(phone="123"))
        self.assertEqual(error.exception.status_code, 400)

    def test_http_flow(self):
        app = FastAPI()
        app.include_router(auth_router.router)
        client = TestClient(app)
        with patch.object(auth_router.logger, "warning") as log:
            sent = client.post("/api/auth/phone/send-code", json={"phone": self.phone})
        self.assertEqual(sent.status_code, 200)
        code = log.call_args.args[2]
        logged_in = client.post("/api/auth/phone/login", json={"phone": self.phone, "code": code})
        self.assertEqual(logged_in.status_code, 200)
        token = logged_in.json()["access_token"]
        profile = client.get("/api/auth/profile", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(profile.status_code, 200)
        self.assertEqual(profile.json()["role"], "user")
        self.assertEqual(client.get("/api/auth/wechat/qr").status_code, 404)


if __name__ == "__main__":
    unittest.main()
