import unittest
from collections import Counter
from itertools import combinations
from unittest.mock import patch

from booking_tool import (AUDIT, BAY, BOOKINGS, ROOT, SLOTS, SOURCE, BookingRequest,
                          BookingTool, build_bookings, end, read, schedule, start)


class TestBooking(unittest.TestCase):
    def test_batch(self):
        reports = {}
        with patch("booking_tool.write", side_effect=reports.__setitem__), patch.object(
            BookingTool, "reserve", autospec=True, side_effect=BookingTool.reserve
        ) as reserve:
            build_bookings()
        source = {r["message_id"]: r for r in read(SOURCE, "message_id")}
        slots = {r["slot_id"]: r for r in read(SLOTS, "slot_id")}
        tags = {r["message id"]: r["message tag"] for r in
                read(ROOT / "result/openrouter_tagged_messages.csv", "message id")}
        booked = reports[BOOKINGS]
        self.assertEqual(Counter(c.args[1].message_id for c in reserve.call_args_list),
                         Counter(source.keys()))
        self.assertEqual(len({r["slot_id"] for r in booked}), len(source))
        for row in booked:
            mid = row["message_id"]
            msg = BookingRequest(**source[mid], tag=tags[mid])
            slot = slots[row["slot_id"]]
            self.assertEqual(slot["status"], "open")
            for key in slot.keys() - {"status"}:
                self.assertEqual(row[key], slot[key])
            self.assertGreaterEqual(start(row), msg.received_at)
            self.assertIn(row["slot_type"], msg.route()[1])
            if tags[mid] == "safety_urgent":
                self.assertEqual(row["slot_type"], BAY)
        for a, b in combinations(booked, 2):
            if a["technician_id"] == b["technician_id"] or a["bay_id"] == b["bay_id"]:
                self.assertTrue(end(a) <= start(b) or end(b) <= start(a))
        urgent = [r for r in booked if r["message_tag"] == "safety_urgent"]
        bays = sorted((s for s in slots.values() if s["slot_type"] == BAY), key=start)
        self.assertEqual([start(r) for r in urgent], [start(s) for s in bays[:len(urgent)]])
        checked = reports[AUDIT]
        self.assertEqual({r["message_id"] for r in checked},
                         {k for k, r in source.items() if r["hand_checked"] == "TRUE"})
        self.assertTrue(all(r["final_result"] == "match" for r in checked))

    def test_late_safety_displaces_lower_priority_across_days(self):
        slots = [next(s for s in read(SLOTS, "slot_id")
                      if s["slot_type"] == BAY and s["slot_date"].endswith(day))
                 for day in ("16", "17", "18")]
        requests = [BookingRequest(message_id=str(i), tag=tag, vehicle_alert_code="NONE",
                                   message_subject="Suspension", message_text="Clunk",
                                   service_center="Test", received_at=f"2026-11-16T0{i}:00")
                    for i, tag in enumerate(("routine", "soon", "safety_urgent"))]
        self.assertEqual(schedule(requests[:2], slots)[0]["slot_date"], "2026-11-16")
        result = schedule(requests, slots)
        self.assertEqual([r["message_id"] for r in result], ["2", "1", "0"])
        self.assertEqual([r["slot_id"] for r in result], [s["slot_id"] for s in slots])
        with self.assertRaises(ValueError):
            schedule(requests, slots[:2])
