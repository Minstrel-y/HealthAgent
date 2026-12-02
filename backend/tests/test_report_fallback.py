import asyncio
import io
import unittest
from unittest.mock import patch

from fastapi import HTTPException, UploadFile

import llm
import report_service
from rbac import Actor
from routers import analysis_router, records_router, staff_router
from schemas import QuestionIn


class ReportFallbackTests(unittest.TestCase):
    def setUp(self):
        self.parsed = {"sex": "female", "hgb": 103, "wbc": 12.8, "_custom_metrics": []}

    def test_model_failure_produces_labeled_rule_report(self):
        with patch.object(report_service.llm, "generate_report", side_effect=RuntimeError("Arrearage")):
            report, error = report_service.generate_report(self.parsed, "")
        self.assertEqual(report["source"], "local_rules")
        self.assertIn("本地规则", error)
        self.assertIn("血红蛋白 HGB：偏低", report["departments"][0]["comment"])
        self.assertNotIn("Arrearage", str(report))

    def test_successful_model_report_is_labeled_ai(self):
        with patch.object(report_service.llm, "generate_report", return_value={"summary": "解读", "departments": []}):
            report, error = report_service.generate_report(self.parsed, "")
        self.assertIsNone(error)
        self.assertEqual(report["source"], "ai")

    def test_admin_and_patient_regeneration_save_fallback(self):
        record = {"id": 15, "username": "patient", "parsed_data": self.parsed}
        fallback = report_service._local_report(self.parsed)
        with patch.object(staff_router.db, "get_record_global", return_value=record), \
             patch.object(staff_router.db, "get_record", return_value=record), \
             patch.object(staff_router.db, "get_records", return_value=[record]), \
             patch.object(staff_router.db, "update_report") as save, \
             patch.object(staff_router.db, "audit_events") as audit, \
             patch.object(staff_router, "require_ai_consent"), \
             patch.object(records_router, "require_ai_consent"), \
             patch.object(records_router, "build_history_text", return_value=""), \
             patch("parser.build_history_text", return_value=""), \
             patch.object(staff_router.report_service, "generate_report", return_value=(fallback, "AI 服务暂不可用")):
            admin_result = staff_router.admin_regen_report(15, Actor("admin", "admin"))
            patient_result = records_router.gen_report(15, "patient", Actor("patient", "user"))
        self.assertEqual(admin_result["report"]["source"], "local_rules")
        self.assertEqual(patient_result["report"]["source"], "local_rules")
        self.assertEqual(save.call_count, 2)
        audit.assert_called_once_with("admin", "admin.generate_local_report", "patient", 15)

    def test_other_model_failures_are_service_unavailable(self):
        with patch.object(analysis_router, "require_ai_consent"), \
             patch.object(analysis_router.db, "get_records", return_value=[{"parsed_data": self.parsed}]), \
             patch.object(analysis_router, "build_history_text", return_value=""), \
             patch.object(llm, "trend_summary", side_effect=llm.LLMError("Arrearage")):
            with self.assertRaises(HTTPException) as trend_error:
                analysis_router.trend_analysis("patient")
        self.assertEqual(trend_error.exception.status_code, 503)

        with patch.object(analysis_router, "require_ai_consent"), \
             patch.object(analysis_router.db, "get_records", return_value=[]), \
             patch.object(llm, "ask_question", side_effect=llm.LLMError("Arrearage")):
            with self.assertRaises(HTTPException) as chat_error:
                analysis_router.chat(QuestionIn(question="你好"), "patient")
        self.assertEqual(chat_error.exception.status_code, 503)

        upload = UploadFile(file=io.BytesIO(b"\x89PNG\r\n\x1a\n"), filename="sample.png")
        with patch.object(records_router, "require_health_consent"), \
             patch.object(records_router, "require_ai_consent"), \
             patch.object(llm, "ocr_image_base64", side_effect=llm.LLMError("Arrearage")):
            with self.assertRaises(HTTPException) as image_error:
                asyncio.run(records_router.parse_file(upload, "patient"))
        self.assertEqual(image_error.exception.status_code, 503)


if __name__ == "__main__":
    unittest.main()
