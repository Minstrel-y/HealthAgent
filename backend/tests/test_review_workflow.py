import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

import auth
import db
from routers import staff_router


class ReviewWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_patch = patch.object(db, "DB_PATH", Path(self.temp.name) / "review.db")
        self.db_patch.start()
        db.init_db()
        for username, role in (("alice", "user"), ("bob", "user"), ("doctor1", "doctor"), ("doctor2", "doctor")):
            db.create_user(username, "password", role=role)
        db.update_user_consents("alice", health=True, ai=False)
        db.update_user_consents("bob", health=True, ai=False)
        self.record_id = db.insert_record("alice", "体检报告", {"sbp": 145})
        app = FastAPI()
        app.include_router(staff_router.staff)
        app.include_router(staff_router.patient)
        self.client = TestClient(app)

    def tearDown(self):
        self.db_patch.stop()
        self.temp.cleanup()

    def headers(self, username):
        return {"Authorization": f"Bearer {auth.create_token(username)}"}

    def test_request_claim_reply_and_followup(self):
        path = "/api/review-requests"
        body = {"record_id": self.record_id, "question": "请解读血压变化", "symptoms": "偶尔头晕"}
        self.assertEqual(self.client.post(path, json=body, headers=self.headers("bob")).status_code, 400)
        created = self.client.post(path, json=body, headers=self.headers("alice"))
        self.assertEqual(created.status_code, 201)
        request_id = created.json()["id"]
        pending = self.client.get("/api/staff/review-requests", headers=self.headers("doctor2")).json()["requests"][0]
        self.assertEqual(pending["parsed_data"], {"_exam_date": None})
        self.assertEqual(pending["question"], "")
        self.assertEqual(self.client.post(path, json=body, headers=self.headers("alice")).status_code, 400)
        self.assertEqual(self.client.get(path + "/mine", headers=self.headers("bob")).json()["requests"], [])

        patient_path = "/api/staff/patients/alice/records"
        self.assertEqual(self.client.get(patient_path, headers=self.headers("doctor1")).status_code, 200)
        self.assertEqual(self.client.get(f"/api/staff/records/{self.record_id}", headers=self.headers("doctor1")).status_code, 200)

        claim = f"/api/staff/review-requests/{request_id}/claim"
        self.assertEqual(self.client.post(claim, headers=self.headers("doctor1")).status_code, 200)
        self.assertEqual(self.client.post(claim, headers=self.headers("doctor2")).status_code, 409)
        self.assertEqual(self.client.get("/api/staff/review-requests", headers=self.headers("doctor2")).json()["requests"], [])
        mine_for_doctor = self.client.get("/api/staff/review-requests", headers=self.headers("doctor1")).json()["requests"][0]
        self.assertEqual(mine_for_doctor["question"], body["question"])
        self.assertEqual(self.client.get(patient_path, headers=self.headers("doctor1")).status_code, 200)
        self.assertEqual(self.client.get(patient_path, headers=self.headers("doctor2")).status_code, 200)
        reply = {"title": "血压复查", "impression": "体检血压偏高，需规范复测", "advice": "记录家庭血压并就诊评估",
                 "follow_up": "按计划复查", "followup_exam": "血压复测", "followup_date": "2099-01-01"}
        complete = f"/api/staff/review-requests/{request_id}/complete"
        self.assertEqual(self.client.post(complete, json=reply, headers=self.headers("doctor2")).status_code, 409)
        self.assertEqual(self.client.post(complete, json=reply, headers=self.headers("doctor1")).status_code, 200)
        self.assertEqual(self.client.post(complete, json=reply, headers=self.headers("doctor1")).status_code, 409)
        mine = self.client.get(path + "/mine", headers=self.headers("alice")).json()["requests"][0]
        self.assertEqual(mine["status"], "completed")
        self.assertEqual(mine["followup_exam"], "血压复测")
        self.assertEqual(mine["title"], "血压复查")

        followup = f"/api/review-requests/{request_id}/followup"
        self.assertEqual(self.client.put(followup, json={"done": True}, headers=self.headers("bob")).status_code, 404)
        self.assertEqual(self.client.put(followup, json={"done": True}, headers=self.headers("alice")).status_code, 200)
        self.assertEqual(self.client.get(path + "/mine", headers=self.headers("alice")).json()["requests"][0]["followup_done"], 1)

    def test_patient_remains_visible_after_consent_withdrawal(self):
        created = self.client.post("/api/review-requests", json={"record_id": self.record_id,
                                   "question": "请看这份报告"}, headers=self.headers("alice"))
        request_id = created.json()["id"]
        self.assertEqual(self.client.post(f"/api/staff/review-requests/{request_id}/claim",
                         headers=self.headers("doctor1")).status_code, 200)
        db.update_user_consents("alice", health=False, ai=False)
        self.assertEqual(self.client.get(f"/api/staff/records/{self.record_id}",
                         headers=self.headers("doctor1")).status_code, 200)
        patients = self.client.get("/api/staff/patients", headers=self.headers("doctor1")).json()["patients"]
        self.assertIn("alice", [item["username"] for item in patients])


if __name__ == "__main__":
    unittest.main()
