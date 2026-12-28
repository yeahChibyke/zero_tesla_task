import csv
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from pydantic import ValidationError

from urgency import Urgency, classify_csv


class TestUrgency(unittest.TestCase):
    def test_codes(self):
        for code in ("ABS_w002", "EPAS_w202", "BRK_w003", "BRK_a001", "ESP_w003", "EPAS_a191"):
            result = Urgency(vehicle_alert_code=code, message_text="App login question")
            self.assertEqual(result.tag, "safety_urgent")
            self.assertIn("tow", result.fix)
        for code in ("ABS_w0021", "UI_a004", "UNKNOWN"):
            result = Urgency(vehicle_alert_code=code, message_text="Brake pedal sinks")
            self.assertEqual(result.tag, "soon")

    def test_thresholds(self):
        for message, expected in [
            ("No rush, the brake pedal feels soft.", "safety_urgent"),
            ("Steering feels odd when speed changes", "safety_urgent"),
            ("Car tugs at a stop sign", "safety_urgent"),
            ("Minor brake issue overnight", "safety_urgent"),
            ("Grinding when stopping at traffic lights", "safety_urgent"),
            ("ABS light came on", "safety_urgent"),
            ("The car pulls gently to the right", "safety_urgent"),
            ("Steering feels odd", "soon"),
            ("Brake inspection", "soon"),
            ("Wiper grinding every morning", "soon"),
            ("Door handle needs two pulls", "soon"),
            ("Suspension clunk. Brakes feel normal when I stop.", "soon"),
            ("URGENT! App login failed overnight!", "routine"),
        ]:
            with self.subTest(message=message):
                decision = Urgency(vehicle_alert_code=" none ", message_text=message)
                self.assertEqual(decision.tag, expected)
                self.assertIn({"soon": "scheduled", "routine": "Tesla Care",
                               "safety_urgent": "tow"}[expected], decision.fix)

    def test_validation(self):
        fields = dict(vehicle_alert_code="NONE", message_text="App login")
        for override in (dict(tag="soon"), dict(fix="ignore"), dict(vehicle_alert_code=" "),
                         dict(message_text="")):
            with self.assertRaises(ValidationError):
                Urgency(**(fields | override))
        with self.assertRaises(ValidationError):
            Urgency(**fields).tag = "soon"

    def test_csv_ignores_annotations(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "sample.csv"
            path.write_text("message_id,vehicle_alert_code,message_subject,message_text,hand_checked_safety_fault\n"
                            "1,NONE,Soft pedal,No rush,FALSE\n2,NONE,Account,Password reset,TRUE\n")
            rows = list(classify_csv(path))
            self.assertEqual([row["tag"] for row in rows], ["safety_urgent", "routine"])
            self.assertEqual(set(rows[0]), {"message_id", "tag", "fix"})

    def test_local_hand_checks(self):
        files = list(Path("doc").glob("Overnight Fault Message Batch*.csv"))
        if not files:
            self.skipTest("Private batch unavailable")
        for path in files:
            with path.open(encoding="utf-8-sig", newline="") as source:
                for row, decision in zip(csv.DictReader(source), classify_csv(path), strict=True):
                    if row["hand_checked_safety_fault"] == "TRUE":
                        self.assertEqual(decision["tag"], "safety_urgent", row["message_id"])
