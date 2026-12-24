# Service message urgency

A deterministic Pydantic v2 model for routing vehicle service messages. Use it for human-reviewed triage. A lower tag cannot establish that a vehicle is safe to drive. Review the original report and vehicle warnings before sending driving instructions. The rules can miss unfamiliar phrasing or misread negation and unrelated symptoms.

## Run locally

Use Python 3.10 or newer. Put a private CSV in `doc/` and run from the repository root.

```sh
python -m pip install .
python -m unittest -v
python -m urgency "doc/batch.csv" > decisions.csv
```

The input requires `message_id`, `vehicle_alert_code`, `message_subject` and `message_text`. The reader ignores other columns, including manual annotations. Output contains only `message_id`, `tag` and `fix`. CSV files are excluded from Git. The local regression test skips when the private batch is absent.

```python
from urgency import Urgency

message = Urgency(vehicle_alert_code="NONE", message_text="Steering feels odd at speed.")
assert message.tag == "safety_urgent"
print(message.fix)
```

The model is frozen. It rejects blank codes, blank bodies and extra inputs, including attempted tag or fix overrides. Both outputs are computed during serialization.

## Policy

| Tag | Assigned path |
| --- | --- |
| safety_urgent | Park as soon as safe and arrange a tow for inspection and repair |
| soon | Keep driving and attend the scheduled slot |
| routine | Refer to a Tesla Care representative |

Codes are trimmed and compared case-insensitively. ABS_w002, EPAS_w202, BRK_w003, BRK_a001, ESP_w003 and EPAS_a191 always trigger safety_urgent. Only an explicit NONE enables text escalation. Other codes stay in the two lower tiers even if the text describes a serious fault. Review such conflicts manually.

For NONE, the highest matching score across subject and body wins. Tone and repeated keywords add no points.

- **3** triggers safety_urgent. Strong evidence includes a sinking pedal, heavy steering, directional pulling or grinding at a stop.
- **2** indicates a less specific change involving a safety system. Speed, stopping, duration or recurrence adds one point. For example, “brakes feel different” scores 2 and “brakes feel different since yesterday” scores 3.
- **1** indicates a system mention alone. Scores 1 and 2 route to soon.
- **0** uses the standard lower-tier rule.

The lower-tier default is soon. Support topics such as account access, app login, phone keys and range questions route to routine unless a hardware or malfunction keyword also matches. These thresholds and support categories are heuristic choices. The hand checks cover positive examples only, so passing them does not measure false positives.
