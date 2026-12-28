"""Build the local booking schedule from saved model decisions, without API calls."""
import csv
import re
from itertools import combinations
from collections import Counter
from datetime import datetime, timedelta

from pydantic import BaseModel

from tag_messages import ROOT, SOURCE
from urgency import Tag

SLOTS = ROOT / "doc/Open Service Slots, Week of 16-21 November 2026.csv"
BOOKINGS = ROOT / "bookings/booking_slots.csv"
AUDIT = ROOT / "match_and_miss/match_and_miss.csv"
BAY = "service_center_bay"
MOBILE = "mobile_service_visit"
REMOTE = "remote_ota_or_diagnostic"
CALL = "support_callback"
RESOURCES = {BAY: r"BAY-\d+", MOBILE: r"MOBILE-VAN-\d+", REMOTE: "REMOTE-DESK", CALL: "REMOTE-DESK"}
PRIORITY = {"safety_urgent": 0, "soon": 1, "routine": 2}


def read(path, key):
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if len({r[key] for r in rows}) != len(rows) or any(not r[key] for r in rows):
        raise ValueError(f"Missing or duplicate {key} in {path}")
    return rows


def write(path, rows):
    path.parent.mkdir(exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


class BookingRequest(BaseModel):
    message_id: str
    received_at: datetime
    message_subject: str
    message_text: str
    vehicle_alert_code: str
    service_center: str
    tag: Tag

    def route(self):
        if self.tag == "safety_urgent":
            return "Safety inspection", (BAY,)
        subject = self.message_subject.lower()
        text = subject + " " + self.message_text.lower()
        if re.search(r"\b(wipers?|washer|rain sensor|door handle|tyre pressure)\b", text):
            return "Mobile hardware inspection", (MOBILE, BAY)
        if re.search(r"charg(?:e|ing) (port|door|flap)", text):
            return "Charge port inspection", (MOBILE, BAY)
        if re.search(r"account|delivery screen|login|log me|logging me|password", subject):
            return "Account or setup support", (CALL,)
        if re.search(r"range|charging question|charging stopped|app |in app", subject):
            return "Remote support or diagnostics", (REMOTE, CALL)
        if re.search(r"phone key|key card|charging|seat memory", subject) and "screen" not in subject:
            return "Vehicle access, charging or settings check", (REMOTE, CALL, BAY)
        if self.vehicle_alert_code.startswith("UI_") or re.search(r"\bscreen|camera|app ", subject):
            return "Software or display diagnosis", (REMOTE, BAY)
        return "Workshop inspection", (BAY,)

    def book(self, tool):
        reason, types = self.route()
        return tool.reserve(self, reason, types)


def start(slot):
    return datetime.fromisoformat(slot["slot_date"] + "T" + slot["slot_start_time"])


def end(slot):
    return start(slot) + timedelta(minutes=int(slot["duration_minutes"]))


class BookingTool:
    def __init__(self, slots, requests):
        self.demand = Counter(frozenset(m.route()[1]) for m in requests)
        self.resources = {}
        busy = {}
        for s in sorted(slots, key=lambda row: (start(row), row["slot_id"])):
            if s["status"] != "open":
                continue
            if (not re.fullmatch(RESOURCES[s["slot_type"]], s["bay_id"])
                    or not s["technician_id"] or end(s) <= start(s)):
                raise ValueError(f"Invalid resource or duration for {s['slot_id']}")
            # Simultaneous options at REMOTE-DESK represent one usable time.
            key = (s["bay_id"], start(s), end(s))
            for resource in (s["bay_id"], s["technician_id"]):
                if resource in busy and busy[resource] > start(s):
                    if resource != "REMOTE-DESK" or key not in self.resources:
                        raise ValueError(f"Conflicting inventory at {s['slot_id']}")
                busy[resource] = end(s)
            self.resources.setdefault(key, []).append(s)
        self.options = {key: frozenset(s["slot_type"] for s in group)
                        for key, group in self.resources.items()}
        self.capacity = Counter(self.options.values())
        self.subsets = [set(group) for n in range(1, len(RESOURCES)+1)
                        for group in combinations(RESOURCES, n)]

    def can_spare(self, options):
        # For each combination of service types, preserve enough distinct
        # resources for every remaining job restricted to that combination.
        for subset in self.subsets:
            need = sum(n for kinds, n in self.demand.items() if kinds <= subset)
            have = sum(n for kinds, n in self.capacity.items() if kinds & subset)
            if need > have - bool(options & subset):
                return False
        return True

    def reserve(self, msg, reason, types):
        self.demand[frozenset(types)] -= 1
        candidates = [(start(s), types.index(s["slot_type"]), s["slot_id"], key, s)
                      for key, group in self.resources.items() for s in group
                      if s["slot_type"] in types and start(s) >= msg.received_at]
        for _, _, _, key, slot in sorted(candidates):
            if self.can_spare(self.options[key]):
                self.capacity[self.options[key]] -= 1
                del self.resources[key]
                return dict(message_id=msg.message_id, message_tag=msg.tag,
                            vehicle_alert_code=msg.vehicle_alert_code,
                            message_subject=msg.message_subject, requested_center=msg.service_center,
                            received_at=msg.received_at.isoformat(), service_reason=reason,
                            **{k: v for k, v in slot.items() if k != "status"},
                            slot_end=end(slot).isoformat(), booking_status="allocated")
        raise ValueError(f"No compatible slot for {msg.message_id} ({reason})")


def schedule(requests, slots):
    # Rebuild from the open inventory so later safety arrivals displace lower tiers.
    tool = BookingTool(slots, requests)
    ordered = sorted(requests, key=lambda m: (PRIORITY[m.tag], m.received_at, m.message_id))
    return [msg.book(tool) for msg in ordered]


def audit(messages, decisions, predictions, bookings):
    checked = []
    for row in messages:
        if row["hand_checked"] != "TRUE":
            continue
        mid = row["message_id"]
        expected = row["hand_checked_safety_fault"] == "TRUE"
        final = decisions[mid]["message tag"]
        raw = predictions[mid]["raw tag"]
        checked.append(dict(message_id=mid, hand_checked=row["hand_checked"],
                            hand_checked_safety_fault=row["hand_checked_safety_fault"],
                            vehicle_alert_code=row["vehicle_alert_code"], raw_tag=raw,
                            raw_result="match" if (raw == "safety_urgent") == expected else "miss",
                            final_tag=final,
                            final_result="match" if (final == "safety_urgent") == expected else "miss",
                            model=predictions[mid]["model"], slot_id=bookings[mid]["slot_id"],
                            slot_date=bookings[mid]["slot_date"], message_subject=row["message_subject"],
                            message_text=row["message_text"]))
    for stage in ("raw", "final"):
        matches = sum(r[stage + "_result"] == "match" for r in checked)
        for record in checked:
            record.update({stage + "_matches": matches, stage + "_misses": len(checked) - matches,
                           stage + "_checked_accuracy_pct": f"{100*matches/len(checked):.2f}"})
    return checked


def build_bookings():
    messages = read(SOURCE, "message_id")
    def index(name):
        return {r["message id"]: r for r in read(ROOT / "result" / name, "message id")}
    decisions = index("openrouter_tagged_messages.csv")
    predictions = index("openrouter_predictions.csv")
    if set(decisions) != set(predictions) or set(decisions) != {r["message_id"] for r in messages}:
        raise ValueError("Message IDs differ between input files")
    requests = []
    for row in messages:
        decision = decisions[row["message_id"]]
        if (decision["message text"], decision["vehicle alert code"]) != (
                row["message_text"], row["vehicle_alert_code"]):
            raise ValueError("Stale predictions for " + row["message_id"])
        requests.append(BookingRequest(**row, tag=decision["message tag"]))
    booked = schedule(requests, read(SLOTS, "slot_id"))
    checked = audit(messages, decisions, predictions, {b["message_id"]: b for b in booked})
    write(BOOKINGS, booked)
    write(AUDIT, checked)
    print(len(booked), Counter(r["slot_type"] for r in booked))
    print("Checked", len(checked), Counter((r["raw_result"], r["final_result"]) for r in checked))


if __name__ == "__main__":
    build_bookings()
