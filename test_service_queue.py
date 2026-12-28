import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import service_queue as desk
from streamlit.testing.v1 import AppTest


class ServiceDeskTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = desk.historical()

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "test.db"
        token = patch.object(desk, "key", return_value=None)
        token.start()
        self.addCleanup(token.stop)
        self.now = datetime(2027, 1, 4, 6, 30)

    def add(self, text):
        return desk.submit(text, "", self.base, self.path, self.now)

    def test_calm_and_loud_live_cases(self):
        with patch.object(desk, "key", return_value="dummy"), patch.object(
            desk, "classify", return_value=("test", ["routine"])
        ):
            for text in ("Maybe check the steering please", "BRAKES FEEL WRONG!", "ABS_w002"):
                row = self.add(text)
                self.assertEqual(row["message_tag"], "safety_urgent")
                self.assertEqual(row["slot_date"], "2027-01-04")
                self.assertEqual(row["slot_type"], "service_center_bay")
        self.assertEqual(self.add("App login fails")["slot_type"], "support_callback")

    def test_displacement_and_attendance(self):
        early = self.add("Suspension knock")
        urgent = self.add("No rush, brake pedal is soft.")
        self.assertEqual(urgent["slot_id"], early["slot_id"])
        moved = desk.queue(self.base, self.path)[-2]
        self.assertEqual(moved["previous"]["slot_id"], early["slot_id"])
        desk.attend(early["message_id"], True, self.path)
        self.add("Steering pulls slightly")
        locked = desk.queue(self.base, self.path)[-3]
        self.assertTrue(locked["attended"])
        self.assertEqual(locked["slot_id"], moved["slot_id"])

    def test_concurrent_submissions(self):
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(self.add, ["Soft brake pedal"]*6))
        rows = desk.queue(self.base, self.path)
        for k in ("message_id", "slot_id"):
            self.assertEqual(len({r[k] for r in rows}), 306)
        self.assertEqual(rows, sorted(rows, key=lambda r: (r["received_at"], r["message_id"])))

    def test_late_report(self):
        self.now = self.now.replace(hour=22)
        row = self.add("Steering feels odd")
        self.assertTrue(row["overflow"])
        self.assertEqual(row["slot_date"], "2027-01-05")

    def test_dashboard(self):
        transaction = desk.transaction
        with patch.object(desk, "transaction", side_effect=lambda _: transaction(self.path)):
            app = AppTest.from_file(str(desk.ROOT / "app.py")).run()
            self.assertFalse(app.exception)
            mid = app.button[1].label
            app.checkbox[0].check().run()
            self.assertNotIn(mid, [x.label for x in app.button])
            app.text_input(key="search").input(mid).run()
            self.assertTrue(app.checkbox[0].value)
            app.checkbox[0].uncheck().run()
            app.text_input(key="search").input("MSG-00000").run()
            self.assertIn("No message", app.warning[0].value)
            app.text_input(key="search").input("").run()
            app.button[0].click().run()
            app.text_area[0].input("No rush, steering feels odd")
            app.button[-1].click().run()
            self.assertFalse(app.exception)
            self.assertIn("MSG-10301", [x.label for x in app.button])
