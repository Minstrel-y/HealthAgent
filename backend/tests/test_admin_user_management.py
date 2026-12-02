import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

import auth
import db
from routers import staff_router


class AdminUserManagementTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_patch = patch.object(db, "DB_PATH", Path(self.temp.name) / "users.db")
        self.db_patch.start()
        db.init_db()
        db.create_user("root", "password", role="admin")
        db.create_user("patient", "password")
        db.create_user("doctor", "password", role="doctor")
        self.record_id = db.insert_record("patient", "体检", {"sbp": 140})
        db.add_diagnosis(self.record_id, "doctor", {
            "title": "复查", "impression": "需评估", "advice": "复测", "follow_up": "门诊"})
        app = FastAPI()
        app.include_router(staff_router.admin)
        self.client = TestClient(app)
        self.admin_headers = {"Authorization": f"Bearer {auth.create_token('root')}"}
        self.user_headers = {"Authorization": f"Bearer {auth.create_token('patient')}"}

    def tearDown(self):
        self.db_patch.stop()
        self.temp.cleanup()

    def test_list_filter_and_delete_cascade_with_audit(self):
        listing = self.client.get("/api/admin/users", params={"role": "user", "q": "patient"},
                                  headers=self.admin_headers)
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.json()["total"], 1)
        self.assertEqual(listing.json()["users"][0]["record_count"], 1)

        deleted = self.client.delete("/api/admin/users/patient", headers=self.admin_headers)
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(deleted.json()["deleted_records"], 1)
        self.assertEqual(deleted.json()["deleted_diagnoses"], 1)
        self.assertIsNone(db.get_user_row("patient"))
        self.assertIsNone(db.get_record_global(self.record_id))
        conn = db.get_conn()
        try:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM diagnoses").fetchone()[0], 0)
            event = conn.execute("SELECT action, target_username FROM audit_logs ORDER BY id DESC LIMIT 1").fetchone()
            self.assertEqual(tuple(event), ("admin.delete_user", "patient"))
        finally:
            conn.close()

    def test_self_delete_and_non_admin_forbidden(self):
        self.assertEqual(self.client.delete("/api/admin/users/root", headers=self.admin_headers).status_code, 400)
        self.assertEqual(self.client.delete("/api/admin/users/doctor", headers=self.user_headers).status_code, 403)
        self.assertIsNotNone(db.get_user_row("root"))
        self.assertIsNotNone(db.get_user_row("doctor"))


if __name__ == "__main__":
    unittest.main()
