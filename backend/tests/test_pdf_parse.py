import asyncio
import io
import unittest
from unittest.mock import patch

import pymupdf
from fastapi import HTTPException, UploadFile

import llm
from routers import records_router


def make_pdf(text=None):
    with pymupdf.open() as doc:
        page = doc.new_page()
        if text:
            page.insert_text((72, 72), text)
        return doc.tobytes()


def parse_pdf(data):
    upload = UploadFile(file=io.BytesIO(data), filename="report.pdf")
    with patch.object(records_router, "require_health_consent"), patch.object(records_router, "require_ai_consent"):
        return asyncio.run(records_router.parse_file(upload, "patient"))


class PdfParseTests(unittest.TestCase):
    def test_text_pdf_parses_without_vision_service(self):
        pdf = make_pdf("ALT: 36 U/L; TG: 2.1 mmol/L")
        with patch.object(llm, "ocr_image_base64", side_effect=llm.LLMError("unavailable")) as vision:
            result = parse_pdf(pdf)
        self.assertEqual(result["source"], "pdf_text_local")
        self.assertEqual(result["metrics"]["alt"], 36)
        self.assertEqual(result["metrics"]["tg"], 2.1)
        vision.assert_not_called()

    def test_scanned_pdf_reports_vision_outage(self):
        pdf = make_pdf()
        with patch.object(llm, "ocr_image_base64", side_effect=llm.LLMError("unavailable")):
            with self.assertRaises(HTTPException) as error:
                parse_pdf(pdf)
        self.assertEqual(error.exception.status_code, 503)


if __name__ == "__main__":
    unittest.main()
