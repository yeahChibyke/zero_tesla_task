"""Service message triage. Run python -m urgency INPUT.csv to write decisions to stdout."""

import argparse
import csv
import re
import sys
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints, computed_field

Tag = Literal["safety_urgent", "soon", "routine"]
Fix = Literal[
    "Park as soon as it is safe and arrange a tow for inspection and repair.",
    "Keep driving and come in at the scheduled slot.",
    "Refer to a Tesla Care representative.",
]
SAFETY_CODES = frozenset({
    "ABS_W002", "EPAS_W202", "BRK_W003", "BRK_A001", "ESP_W003", "EPAS_A191",
})
Nonempty = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]

SYSTEM = r"\b(?:brak(?:es?|ing)|pedal|steering|abs|stability control)\b"
SEVERE = (
    r"\b(?:soft(?:er)?|spongy|sinks?|sinking|floor|grabby|grabs?|fail(?:ed)?|fails|failure|"
    r"lost|loss|unresponsive|heavy|heavier|stiff|locks?|loose|shimmy|wobbl\w*|"
    r"shudder\w*|grind\w*|scrap\w*|pull\w*|tug\w*|drift\w*|catches|"
    r"press (?:harder|further)|not working|won't work|went long|goes (?:a bit )?long)\b"
)
STOP = r"\b(?:stops?|stopping|stopped|slow(?:ing)? down|halt|junctions?|(?:red|traffic) lights?|traffic signs?)\b"
CHANGE = (
    r"\b(?:odd|off|different|uneven|weird|strange|changed|issue[s]?|problem[s]?|"
    r"noise|noisy|squeak\w*|vibrat\w*|delayed|sluggish|weak|worse|light(?:er)?)\b"
)
CONTEXT = (
    rf"{STOP}|\b(?:speed\w*|accelerat\w*|decelerat\w*|mph|km/h|ramps?|downhill|"
    r"overnight|since|yesterday|lately|repeatedly|every|weeks?|days?|months?|mornings?|"
    r"last night|few times|hours?)\b"
)
SUPPORT = r"\b(?:app|account|login|password|phone key|range|seat memory|delivery screen)\b"
HARDWARE = r"\b(?:wipers?|suspension|charg\w*|tyres?|tires?|heater|coolant|rattle|clunk|stuck|broken|reboot\w*|frozen|flicker\w*)\b"


def safety_score(text: str) -> int:
    """Use the strongest symptom, with one contextual point for ambiguous changes."""
    if re.search(r"\b(?:can't|cannot|unable to) (?:stop|steer|brake)\b", text):
        return 3
    if re.search(
        r"\b(?:car|vehicle|wheel) (?:pull|tug|drift)\w*\b.{0,30}\b(?:left|right|one side)\b",
        text,
    ):
        return 3
    score = 0
    for part in re.split(r"[.!?;\n]+", text):
        if re.search(STOP, part) and re.search(r"\b(?:grind|scrap|pull|tug|drift)\w*\b", part):
            return 3
        if not re.search(SYSTEM, part):
            continue
        score = max(score, 1)
        part = re.sub(r"\bno (?:abs |brake |steering )?(?:warning|alert|fault|light)s?\b", "", part)
        if re.search(SEVERE, part) or re.search(
            rf"{SYSTEM} (?:system |assist )?\b(?:warning|alert|fault)\b|\babs light\b", part
        ):
            return 3
        if re.search(CHANGE, part):
            score = 2
    return score + int(score == 2 and bool(re.search(CONTEXT, text)))


class Urgency(BaseModel):
    """Only source fields are accepted. Both outputs are read-only."""

    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)
    vehicle_alert_code: Nonempty
    message_subject: str = ""
    message_text: Nonempty

    @computed_field
    @property
    def tag(self) -> Tag:
        code = self.vehicle_alert_code.upper()
        if code in SAFETY_CODES:
            return "safety_urgent"
        text = f"{self.message_subject}\n{self.message_text}".lower().replace("’", "'")
        if code == "NONE":
            score = safety_score(text)
            if score >= 3:
                return "safety_urgent"
            if score:
                return "soon"
        return "routine" if re.search(SUPPORT, text) and not re.search(HARDWARE, text) else "soon"

    @computed_field
    @property
    def fix(self) -> Fix:
        return fix_for(self.tag)


def fix_for(tag: Tag) -> Fix:
    if tag == "safety_urgent":
        return "Park as soon as it is safe and arrange a tow for inspection and repair."
    if tag == "soon":
        return "Keep driving and come in at the scheduled slot."
    return "Refer to a Tesla Care representative."


def classify_csv(path: Path):
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.DictReader(source)
        required = {"message_id", *Urgency.model_fields}
        if missing := required.difference(rows.fieldnames or []):
            raise ValueError(f"Missing columns: {sorted(missing)}")
        for row in rows:
            model = Urgency.model_validate({k: row[k] for k in Urgency.model_fields})
            yield {"message_id": row["message_id"], **model.model_dump(include={"tag", "fix"})}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    writer = csv.DictWriter(sys.stdout, fieldnames=["message_id", "tag", "fix"])
    writer.writeheader()
    writer.writerows(classify_csv(args.input))
