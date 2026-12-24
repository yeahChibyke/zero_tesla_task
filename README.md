# Tesla overnight fault triage

The [16 November 2026 batch](doc/Overnight%20Fault%20Message%20Batch%20%2816%20November%202026%29.csv) contains 300 service messages. In 140 of them, the vehicle alert code is `NONE`. One driver says there’s no rush, then describes a brake pedal that sinks on an off-ramp. The [Pydantic model](urgency.py) flags that message as `safety_urgent` because of the sinking pedal.

Each message gets one tag and one fixed response. Callers cannot override either field.

| Tag | Response | Messages |
| --- | --- | ---: |
| `safety_urgent` | Park as soon as it is safe and arrange a tow for inspection and repair. | 105 |
| `soon` | Keep driving and come in at the scheduled slot. | 163 |
| `routine` | Refer to a Tesla Care representative. | 32 |

## Run the batch

With Python 3.10 or later, run these commands from the project directory.

```sh
python3 -m pip install .
python3 -m urgency "doc/Overnight Fault Message Batch (16 November 2026).csv" > decisions.csv
```

Open `decisions.csv` to see each message’s `message_id`, `tag` and `fix` in the original row order. Use `message_id` to look up the corresponding report in the source CSV.

## How the model decides

**Six codes always trigger `safety_urgent`.** They are `ABS_w002`, `EPAS_w202`, `BRK_w003`, `BRK_a001`, `ESP_w003` and `EPAS_a191`. The model ignores capitalization and surrounding spaces. A blank code fails validation.

**Only `NONE` triggers safety scoring.** The model checks the subject and body for symptoms. A strong symptom scores 3 immediately. A vague change scores 2 and gains one point if the message also mentions driving conditions, duration or recurrence. Tone and repeated keywords add no points.

| Example with `NONE` | Score | Tag |
| --- | ---: | --- |
| “I need help with my app login.” | 0 | `routine` |
| “The wiper grinds every morning.” | 0 | `soon` |
| “Please check the brakes.” | 1 | `soon` |
| “The steering feels odd.” | 2 | `soon` |
| “The steering feels odd when I change speed.” | 2 + 1 | `safety_urgent` |
| “A minor brake issue started overnight.” | 2 + 1 | `safety_urgent` |
| “The car grinds when I stop at traffic lights.” | 3 | `safety_urgent` |
| “No rush, but the pedal sinks.” | 3 | `safety_urgent` |

**A score of 0 or any other alert code uses the standard service rules.** Account, app, phone key, range and similar support questions go to `routine` unless the text also matches a hardware or malfunction keyword. Everything else goes to `soon`.

## Verify the results

Run `python3 -m unittest -v` to check the rules against example messages and the batch’s hand-checked safety faults. The classifier never reads the hand-check columns when assigning tags.

Of the 105 urgent messages, 64 matched a listed code and 41 had `NONE`. The model caught all 60 hand-checked safety faults, including 37 with `NONE`. The other four urgent `NONE` reports were unchecked and need review.

The rules can miss unfamiliar wording. A code outside the six listed codes and `NONE` also prevents escalation, even if the driver describes a serious symptom. Review reports before sending driving instructions. A `soon` tag alone cannot establish that a vehicle is safe to drive.
