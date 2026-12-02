import unittest

from chronic_service import build_chronic_tracking


def record(day, **metrics):
    return {"record_time": f"{day} 09:00:00", "parsed_data": {"_exam_date": day, **metrics}}


def domain(result, key):
    return next(item for item in result["domains"] if item["key"] == key)


class ChronicTrendTest(unittest.TestCase):
    def test_repeated_pressure_and_three_point_outlook(self):
        result = build_chronic_tracking([
            record("2025-01-01", sbp=132, dbp=84),
            record("2025-04-01", sbp=142, dbp=91),
            record("2025-07-01", sbp=150, dbp=94),
        ])
        pressure = domain(result, "blood_pressure")
        self.assertEqual(pressure["status"], "attention")
        self.assertIn("持续上升", pressure["outlook"])
        self.assertEqual(pressure["metrics"][0]["count"], 3)

    def test_same_day_does_not_count_as_repeat(self):
        result = build_chronic_tracking([
            record("2025-01-01", fast_glucose=6.2),
            {"record_time": "2025-01-01 15:00:00", "parsed_data": {"fast_glucose": 7.2}},
        ])
        glucose = domain(result, "glucose")
        self.assertEqual(result["record_days"], 1)
        self.assertEqual(glucose["metrics"][0]["count"], 1)
        self.assertIn("不足3个不同日期", glucose["outlook"])

    def test_exam_date_overrides_upload_date(self):
        result = build_chronic_tracking([
            {"record_time": "2026-12-01 09:00:00", "parsed_data": {"_exam_date": "2024-01-01", "bmi": 23}},
            {"record_time": "2026-12-01 10:00:00", "parsed_data": {"_exam_date": "2025-01-01", "bmi": 25}},
            {"record_time": "2026-12-01 11:00:00", "parsed_data": {"_exam_date": "2026-01-01", "bmi": 28}},
        ])
        self.assertEqual(result["record_days"], 3)
        self.assertEqual(result["unknown_exam_dates"], 0)
        self.assertIn("持续上升", domain(result, "weight")["outlook"])

    def test_unknown_exam_dates_prevent_prediction(self):
        records = [{"record_time": f"2025-0{i}-01 09:00:00", "parsed_data": {"bmi": 23 + i}}
                   for i in (1, 3, 5)]
        result = build_chronic_tracking(records)
        self.assertIn("缺少实际体检日期", domain(result, "weight")["outlook"])

    def test_falling_hdl_is_worse(self):
        result = build_chronic_tracking([
            record("2025-01-01", hdl=1.3),
            record("2025-04-01", hdl=1.1),
            record("2025-07-01", hdl=0.9),
        ])
        lipid = domain(result, "lipid")
        self.assertEqual(lipid["status"], "attention")
        self.assertIn("需关注", lipid["outlook"])

    def test_missing_metrics_and_minor(self):
        result = build_chronic_tracking([record("2025-01-01", alt=42)])
        self.assertTrue(all(item["status"] == "insufficient" for item in result["domains"]))
        minor = build_chronic_tracking([record("2025-01-01", age=16, bmi=27)])
        self.assertFalse(minor["supported"])


if __name__ == "__main__":
    unittest.main()
