"""Run python3 tag_messages.py to regenerate the overnight triage report."""

import csv
from pathlib import Path

from urgency import Urgency

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "doc" / "Overnight Fault Message Batch (16 November 2026).csv"
REPORT = ROOT / "result" / "tagged_messages.csv"
HEADER = ("message id", "vehicle alert code", "message text", "message tag", "fix path")


def main() -> None:
    tagged = []
    with SOURCE.open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            decision = Urgency(
                vehicle_alert_code=row["vehicle_alert_code"],
                message_subject=row["message_subject"],
                message_text=row["message_text"],
            )
            tagged.append((
                row["message_id"], row["vehicle_alert_code"], row["message_text"],
                decision.tag, decision.fix,
            ))

    REPORT.parent.mkdir(exist_ok=True)
    with REPORT.open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(HEADER)
        writer.writerows(tagged)
    print(f"Wrote {len(tagged)} messages to {REPORT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
