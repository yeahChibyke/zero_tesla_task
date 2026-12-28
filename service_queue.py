"""Local service desk. Source bookings are immutable. SQLite serializes live changes."""
import json
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta

from dotenv import dotenv_values

from booking_tool import (BOOKINGS, PRIORITY, SLOTS, BookingRequest, BookingTool,
                          read, start)
from openrouter_client import OUTPUT, classify, enforce
from tag_messages import ROOT, SOURCE
from urgency import SAFETY_CODES, Urgency, fix_for

DB = ROOT / ".service-desk/queue.sqlite3"
URGENT = "safety_urgent"
CODE = re.compile(r"\b[A-Z]+_[aw]\d{3}\b", re.I)


def key():
    return os.getenv("OPENROUTER_KEY") or dotenv_values(ROOT / ".env").get("OPENROUTER_KEY")


def historical():
    tags = {r["message id"]: r for r in read(OUTPUT, "message id")}
    bookings = {r["message_id"]: r for r in read(BOOKINGS, "message_id")}
    messages = read(SOURCE, "message_id")
    if {r["message_id"] for r in messages} != tags.keys() or tags.keys() != bookings.keys():
        raise ValueError("Inconsistent message IDs")
    requests = []
    for row in messages:
        mid = row["message_id"]
        tag = tags[mid]["message tag"]
        if bookings[mid]["message_tag"] != tag or tags[mid]["message text"] != row["message_text"]:
            raise ValueError(f"Stale booking or tag for {mid}")
        requests.append(BookingRequest(**row, tag=tag))
    # The export has no change log. Compare against a reproducible, unprioritized schedule.
    slots = read(SLOTS, "slot_id")
    tool = BookingTool(slots, requests)
    first = min(s["slot_date"] for s in slots if s["status"] == "open")
    baseline = {m.message_id: m.book(tool) for m in sorted(
        requests, key=lambda m: (m.received_at, m.message_id))}
    result = []
    for row in messages:
        mid = row["message_id"]
        b, old = bookings[mid], baseline[mid]
        overflow = b["message_tag"] == URGENT and b["slot_date"] > first
        later = b["message_tag"] != URGENT and start(b) > start(old)
        result.append({**row, **b, "live": False, "overflow": overflow,
                       "previous": old if later else None, "fix": tags[mid]["fix path"]})
    return result


def triage(text, code=""):
    found = CODE.findall(text)
    code = next((v for v in found if v.upper() in SAFETY_CODES), code.strip() or
                (found[0] if found else "NONE"))
    msg = Urgency(vehicle_alert_code=code, message_text=text)
    model, raw = "Local rules", msg.tag
    token = key()
    if token:
        try:
            model, (raw,) = classify([msg], token, timeout=20)
        except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError):
            model, raw = "Local rules", msg.tag
    tag = enforce(msg, raw)
    # Live intake uses a conservative safety floor even for understated complaints.
    complaint = re.sub(
        r"\b(?:brakes?|steering|pedal)\s+(?:is |are |feel |feels |work |works )*"
        r"(?:completely |perfectly )?(?:fine|normal|normally|unchanged|ok)\b", "", text.lower())
    if re.search(r"\b(?:brakes?|braking|steering|steer|pedal)\b", complaint):
        tag = URGENT
    return msg, tag, model, raw


def projected_slots(now, original):
    """Date-shift the supplied timetable for planning only, never claim live capacity."""
    days = sorted({s["slot_date"] for s in original})
    for offset in range(7):
        day = now.date() + timedelta(days=offset)
        if day.isoformat() in days:
            continue  # The historical inventory is already reserved.
        template = days[day.weekday() % len(days)]
        for slot in original:
            if slot["slot_date"] == template and slot["status"] == "open":
                item = dict(slot, slot_date=day.isoformat(),
                            slot_id=f"PLAN-{day:%Y%m%d}-{slot['slot_id']}")
                if start(item) >= now:
                    yield item


@contextmanager
def transaction(path):
    path.parent.mkdir(exist_ok=True)
    db = sqlite3.connect(path, timeout=10)
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS live (id TEXT PRIMARY KEY, slot TEXT UNIQUE, body TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS attended (id TEXT PRIMARY KEY)")
            yield db
    finally:
        db.close()


def load_live(db):
    return [json.loads(body) for body, in db.execute("SELECT body FROM live")]


def done_ids(db):
    return {mid for mid, in db.execute("SELECT id FROM attended")}


def queue(base, path=DB):
    with transaction(path) as db:
        done = done_ids(db)
        rows = base + load_live(db)
    return sorted([dict(r, attended=r["message_id"] in done) for r in rows],
                  key=lambda r: (r["received_at"], r["message_id"]))


def attend(mid, done, path=DB):
    with transaction(path) as db:
        db.execute("INSERT OR IGNORE INTO attended VALUES (?)" if done else
                   "DELETE FROM attended WHERE id=?", (mid,))


def allocate(rows, done, now):
    fixed = [r for r in rows if r.get("slot_id") and
             (r["message_id"] in done or start(r) < now)]
    blocked = {(r["bay_id"], start(r)) for r in fixed}
    slots = [s for s in projected_slots(now, read(SLOTS, "slot_id"))
             if (s["bay_id"], start(s)) not in blocked]
    pending = sorted((r for r in rows if r not in fixed and r["message_id"] not in done),
                     key=lambda r: (PRIORITY[r["message_tag"]], r["received_at"], r["message_id"]))
    requests = [BookingRequest(**r, tag=r["message_tag"]) for r in pending]
    tool = BookingTool(slots, requests)
    for row, request in zip(pending, requests):
        try:
            booking = request.book(tool)
        except ValueError as exc:
            raise ValueError("No compatible capacity in the planning window. Existing slots unchanged.") from exc
        if row.get("slot_id") and start(booking) > start(row):
            row["previous"] = {k: row[k] for k in ("slot_id", "slot_date", "slot_start_time")}
        row.update(booking)
        row["overflow"] = request.tag == URGENT and booking["slot_date"] > row["received_at"][:10]


def submit(text, code, base, path=DB, now=None):
    msg, tag, model, raw = triage(text, code)
    with transaction(path) as db:
        rows = load_live(db)
        now = now or datetime.now()
        number = max(int(r["message_id"].split("-")[1]) for r in base + rows) + 1
        new = dict(message_id=f"MSG-{number}", received_at=now.isoformat(),
                   message_subject=" ".join(msg.message_text.split())[:100],
                   message_text=msg.message_text, message_tag=tag, raw_tag=raw,
                   model=model, vehicle_alert_code=msg.vehicle_alert_code, fix=fix_for(tag),
                   service_center="Unassigned", previous=None, live=True)
        rows.append(new)
        allocate(rows, done_ids(db), now)
        # Replace in one transaction so slot moves cannot transiently collide.
        db.execute("DELETE FROM live")
        db.executemany("INSERT INTO live VALUES (?, ?, ?)",
                       [(r["message_id"], r["slot_id"], json.dumps(r)) for r in rows])
    return new
