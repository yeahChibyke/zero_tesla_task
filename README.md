# Tesla overnight fault triage

The [16 November 2026 batch](doc/Overnight%20Fault%20Message%20Batch%20%2816%20November%202026%29.csv) contains 300 service messages. In 140 of them, the vehicle alert code is `NONE`. One driver says there’s no rush, then describes a brake pedal that sinks on an off-ramp. The [Pydantic model](urgency.py) flags that message as `safety_urgent` because of the sinking pedal.

Each message gets one tag and one fixed response. Callers cannot override either field.

| Tag | Response | Messages |
| --- | --- | ---: |
| `safety_urgent` | Park as soon as it is safe and arrange a tow for inspection and repair. | 105 |
| `soon` | Keep driving and come in at the scheduled slot. | 163 |
| `routine` | Refer to a Tesla Care representative. | 32 |

## Project presentation

The 10-slide presentation follows a brake complaint through urgency tagging, safety checks and booking. It also shows the Streamlit queue in action and summarizes the test results.

- [View the final presentation (PDF)](presentations/Tesla-Service-Desk-Final.pdf)
- [Download the editable PowerPoint (PPTX)](presentations/Tesla-Service-Desk-Final.pptx)

## Streamlit service desk

From the repository root, run the following commands with Python 3.12.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install .
streamlit run app.py --server.address 127.0.0.1
```

Open [the service desk](http://127.0.0.1:8501). [app.py](app.py) joins the overnight messages with the validated OpenRouter tags and booking export by message ID. The counters include attended reports. Each urgency queue shows the oldest arrivals first. Open a card for the full report, or search an exact ID such as `MSG-10002` across both queues. Checking **Attended** moves the message into the second queue without releasing its slot. Uncheck it there to restore it.

Select **New message** to paste a report and optionally give an alert code. The client sends the text and code to OpenRouter using `OPENROUTER_KEY` from the environment or local `.env`. Omit personal information. If the model is unavailable or returns an invalid response, the app labels the result as local rules. Pydantic validates the input and allowed tags. For new reports the app prioritizes brake and steering complaints even when the wording is mild. Review classifications before sending driving advice.

[service_queue.py](service_queue.py) keeps new messages and attendance in the ignored SQLite database `.service-desk/queue.sqlite3`. New bookings are **provisional**. The supplied calendar only covers 16–21 November 2026. The planner repeats its weekday timetable for the next seven days using server local time and the Monday template for Sunday. It skips the archived dates. No external booking system is connected. Slot IDs beginning with `PLAN-` identify the projected inventory. Safety cases take the earliest available bay, moving lower priorities back as needed. Attended and started slots stay fixed. If no bay remains today, the app flags safety overflow for immediate review.

Use **Booking status** to filter safety overflow and pushed-back messages. The original CSV has no change log. Historical safety overflow means booked after the first service day. A historical delay is an estimate against a first-come, first-served schedule using the same resource constraints. For live delays the app retains the actual previous slot.

### Streamlit UI source files

Run the UI from a full checkout so it can read the included CSVs and [Streamlit configuration](.streamlit/config.toml). The [project configuration](pyproject.toml) declares the dependencies and all six Python modules.

| File | Role in the UI |
| --- | --- |
| [app.py](app.py) | Renders the queues, search, filters, message details and intake form. |
| [service_queue.py](service_queue.py) | Joins the saved records, stores attendance and manages live bookings. |
| [openrouter_client.py](openrouter_client.py) | Requests and validates predictions from OpenRouter. |
| [urgency.py](urgency.py) | Defines the Pydantic rules, allowed tags and fixed responses. |
| [booking_tool.py](booking_tool.py) | Matches reports to compatible slots and checks capacity. |
| [tag_messages.py](tag_messages.py) | Defines the project and input paths shared by the tagging and booking code. |

The dashboard reads the [overnight messages](doc/Overnight%20Fault%20Message%20Batch%20%2816%20November%202026%29.csv), [service slots](doc/Open%20Service%20Slots%2C%20Week%20of%2016-21%20November%202026.csv), [validated tags](result/openrouter_tagged_messages.csv) and [booking schedule](bookings/booking_slots.csv). These files let you open the original 300-message queue without an API key or a previous database. Run `python -m unittest -v` to check the integration, including the [Streamlit interaction tests](test_service_queue.py).

### Streamlit acceptance tests

The screenshots document a manual test of **New message**. Three reports came from the 18-row file [Acceptance Test Messages for the Morning Queue Page.csv](doc/Acceptance%20Test%20Messages%20for%20the%20Morning%20Queue%20Page.csv). The [three test cases](doc/streamlit/acceptance_examples.csv) are in submission order, with customer and vehicle identifiers omitted.

The app assigns a new ID to each submission. The table matches each saved queue entry to its source by exact message text and alert code.

| Test case | Source ID | Alert code | New queue ID | Observed tag | Queue position |
| --- | --- | --- | --- | --- | --- |
| Calm brake report | `MSG-10309` | `NONE` | `MSG-10301` | `safety_urgent` | 106 of 106 |
| Loud wiper complaint | `MSG-10301` | `WIP_w001` | `MSG-10302` | `soon` | 99 of 99 |
| Freezing touchscreen | `MSG-10305` | `UI_a004` | `MSG-10303` | `routine` | 98 of 98 |

All three safety decisions matched the hand checks. The source labels only distinguish safety faults from other reports. The `soon` and `routine` tags are the app’s observed results.

To repeat the test, start with the 300-message queue. Select **New message**, paste the first example’s `message_text`, enter its `vehicle_alert_code`, and select **Tag and book**. Repeat for the other two rows. Check that each new card appears last in its urgency queue, the processed and booked counts each increase by one, and each booking has a distinct slot ID. IDs and appointment times can vary with the saved queue and available slots.

#### Screenshots

**Default queue.** All 300 overnight messages have bookings. The three columns show 105 `safety_urgent`, 98 `soon` and 97 `routine` messages, oldest first.

![Default Streamlit dashboard showing all three queues, search, filters and attendance controls](doc/streamlit/1.png)

**Calm brake report · `safety_urgent`.** Pasting the report identified as `MSG-10309` created a new entry, `MSG-10301`. The driver described extra pedal travel and grinding when stopping. Despite the calm wording, the app placed it last on page 18 of Safety urgent and assigned same-day provisional slot `PLAN-20261228-SLOT-0017`.

![MSG-10301 at the bottom of Safety urgent with 301 messages booked and 106 safety cases](doc/streamlit/2.png)

**Loud wiper complaint · `soon`.** The driver reported that the wipers smeared the windshield in heavy rain. The app assigned `MSG-10302` and provisional slot `PLAN-20261228-SLOT-0019`. This capture from the saved queue shows the new card below `MSG-10293`, last on page 17 of Soon.

![MSG-10302 in position 99 of 99 in the Soon queue](doc/streamlit/wiper.png)

**Touchscreen complaint · `routine`.** The driver reported repeated freezes and restarts affecting music and navigation. The app added `MSG-10303` below `MSG-10290`, last on page 17 of Routine. After the three submissions, the dashboard shows 303 bookings across 106 safety urgent, 99 soon and 98 routine messages.

![MSG-10303 in position 98 of 98 in the Routine queue](doc/streamlit/3.png)

The confirmation shows the Tesla Care referral and provisional slot `PLAN-20261228-SLOT-0020` at 13:00 on 28 December 2026.

![Booking confirmation and Routine queue card for the touchscreen report MSG-10303](doc/streamlit/4.png)

### Original Streamlit UI prompt

Using the Overnight Faulty Messages doc, I need you to build a UI in Streamlit.

Here are the following features and functionality I need:

- There should be different sections for each message urgency level. Messages with the same urgency should be grouped together under separate sections with clickabae functionality for each message that when clicked, opens up the full content of that message with the necessary details
- Messages should appear in a queue, with oldest first, newest second
- There should be a paste box where I can paste/type in a new fault message and the page accurately tags and books it live
- The pasted in message should appear in the appropriate section based on rules for urgency we specified earlier on, and directly below the newest message. this way, older messages get attended to and newer messages join the queue
- The UI should have a filtering system where only messages of a particular tag can be selected for viewing, a check-box so that messages that have been attended to can be cleared from the queue - and preferably into a second queue of messages that have been attended to, a filter to select by day so as to see all the slot allocations for that day, a filter to see any bookings that were re-slotted (urgent messages that overflowed and non-urgent messages that were pushed back).
- The page should build on the contents of these two files: bookings/booking_slots.csv and booking_tool.py&#x20;
- The following fields are very important that they are shown when the page is running: slot days and time, slot_ids, message content, a UI tag that shows if this is a rescheduled slot or not
- There should also be search functionality such that I paste in a message id (MSG-10xxx) and get necessary details of that message if the message has already been grouped, or a result that says that no message with that id exists
- The page should run live with OpenRouter
- Oder the sections safety_urgent, then soon, then routine, and use result/openrouter_tagged_messages.csv for the tags
- Put a count bar at the top showing total processed, safety_urgent and booked
- Every live answer has to pass the Pydantic check, no slot_id can be booked twice, and a calm brake or steering message has to come back  safety_urgent with a same day slot, however calm or loud it sounds

## Run the batch

With Python 3.10 or later, run these commands from the project directory.

```sh
python3 -m pip install .
python3 tag_messages.py
```

[tag_messages.py](tag_messages.py) writes all 300 rows to [result/tagged_messages.csv](result/tagged_messages.csv) in the original order. Each row contains the message ID, vehicle alert code, original message text, assigned tag and fix path.

## OpenRouter integration

[openrouter_client.py](openrouter_client.py) sent all 300 overnight messages to [OpenRouter’s free router](https://openrouter.ai/openrouter/free) in 15 batches of 20. Four free models handled the requests. Each received a temporary row index, vehicle alert code, subject and message text. The client excluded the hand-check labels and customer and vehicle identifiers from the input fields.

The models predicted one urgency tag per message. The client validated the tags and row indexes, applied the local safety rules and assigned each final tag its fixed response.

### Results for the 16 November 2026 batch

| Tag | Local rules alone | OpenRouter prediction | After local safety checks |
| --- | ---: | ---: | ---: |
| `safety_urgent` | 105 | 85 | 105 |
| `soon` | 163 | 118 | 98 |
| `routine` | 32 | 97 | 97 |
| **Total** | **300** | **300** | **300** |

The safety checks changed **22 predictions**. They restored 21 messages from `soon` to `safety_urgent` because the local rules had flagged them. One prediction changed from `safety_urgent` to `soon` because its code was outside the six urgent codes and only `NONE` permits escalation from the message text.

Compare the files by message ID.

- [result/tagged_messages.csv](result/tagged_messages.csv) contains the original local classifications.
- [result/openrouter_predictions.csv](result/openrouter_predictions.csv) records each model’s name and raw tag before local checks.
- [result/openrouter_tagged_messages.csv](result/openrouter_tagged_messages.csv) contains the message ID, alert code, original text, final tag and fix path.

### Run the OpenRouter client

Set `OPENROUTER_KEY` in your shell or add `OPENROUTER_KEY=your_key_here` to the project’s ignored `.env` file. From the project directory, run

```sh
python3 -m pip install .
python3 openrouter_client.py
```

Both OpenRouter CSVs are included in the repository. Running the client overwrites your local copies and leaves the original rules report unchanged. Rerunning the command reuses validated batches in `.openrouter-cache/`, so you can resume an interrupted run. For fresh predictions, rename that directory before running again. The free router may select different models, so results can vary.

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

## Original rules prompt and CSV

Claude Code left the CSV out of the initial commit. The project owner asked to include it so anyone could run the rules on the same 300 messages.

<details>
<summary>Read the original rules prompt</summary>

```text
For the .CSV file in the doc/ folder, I need you to build my urgency rules as a Pydantic model.

What do these rules need to enforce:

- Messages with the following alert codes should be assigned a `safety_urgent` tag: `ABS_w002`, `EPAS_w202`, `BRK_w003`, `BRK_a001`, `ESP_w003`, `EPAS_a191`
- Messages without these alert codes whould be assigned a `soon`  or `routine` tag
- A good number of the messages in that file have a `NONE` alert code, but they are actually demand urgent attention
- The rule should enfore for these particular messages the following rule:
  - For the case of messages that carry a `NONE` alert but indeed hide a genuine message, the rule should confirm that indeed this is a `NONE`message,  look for certain keywords (included but not limited to: "brakes", "pedal", "ABS", "steering", etc), pay no attention to tone of these messages,  identify if there are any specific factors in the message (some `NONE` messages mention steering issues arising when speed changes, others mention issues arising when the owner gets to a traffic sign, and a few others also mention noticing brake issues they think are minor, but have been happening for an extended period of time like say overnight). These should create a threshold that the `NONE` alert messages should reach to either be assigned a `safety_urgent`, `routine` or `soon` tag.
- The fixes:
  - `safety_urgent` messages have the highest urgency. The drivers should park as soon as it is safe and arrange a tow so the car is brought in for checks and fixes
  - `soon` tags have far lower urgency than `safety_urgent` messages. They mean the drivers should keep driving and come in at the slot time
  - `routine` tags have the lowest urgency. These are issues that can be handled by a Tesla care rep.
- These are the rules the Pydantic model should enforce and these are the only allowed tags and fix paths
```

</details>

## Overnight tagging task

<details>
<summary>Read the prompt used to generate the tagged CSV</summary>

```text
I need you to build and run a script that tags all messages in the overnight fault file based strictly on the following message tags and specified rules:

- Messages with the following alert codes should be assigned a `safety_urgent` tag: `ABS_w002`, `EPAS_w202`, `BRK_w003`, `BRK_a001`, `ESP_w003`, `EPAS_a191`
- Messages without these alert codes whould be assigned a `soon`  or `routine` tag
- A good number of the messages in that file have a `NONE` alert code, but they are actually demand urgent attention
- The rule should enfore for these particular messages the following rule:
  - For the case of messages that carry a `NONE` alert but indeed hide a genuine message, the rule should confirm that indeed this is a `NONE`message,  look for certain keywords (included but not limited to: "brakes", "pedal", "ABS", "steering", etc), pay no attention to tone of these messages,  identify if there are any specific factors in the message (some `NONE` messages mention steering issues arising when speed changes, others mention issues arising when the owner gets to a traffic sign, and a few others also mention noticing brake issues they think are minor, but have been happening for an extended period of time like say overnight). These should create a threshold that the `NONE` alert messages should reach to either be assigned a `safety_urgent`, `routine` or `soon` tag.
- The fixes:
  - `safety_urgent` messages have the highest urgency. The drivers should park as soon as it is safe and arrange a tow so the car is brought in for checks and fixes
  - `soon` tags have far lower urgency than `safety_urgent` messages. They mean the drivers should keep driving and come in at the slot time
  - `routine` tags have the lowest urgency. These are issues that can be handled by a Tesla care rep.


Create a folder in the repo and name it /result, then save the results of the run in an aptly named file called tagged_messages.csv and place it in the /result folder.
I want the following columns in the resulting file: message id, vehicle alert code, message text, message tag, fix path
```

</details>

## Booking the 16–21 November service week

Run `python3 booking_tool.py` to rebuild both reports from the saved OpenRouter results and the two CSVs in `doc/`. No API key is needed for this step. Running `python3 openrouter_client.py` also rebuilds the reports after tagging.

- [Booking schedule](bookings/booking_slots.csv) lists the assigned date, time, duration, resource, technician and reason for each of the 300 messages.
- [Safety audit](match_and_miss/match_and_miss.csv) compares each of the 60 hand-checked messages with both the raw OpenRouter prediction and the final tag. Filter `raw_result` or `final_result` by `miss` to find missed IDs. The raw predictions caught 44 of 60 (73.33%). The final tags caught 60 of 60 (100%). All checked examples are safety faults, so these percentages measure safety recall on that subset. The other 240 messages have no verified label.

The client uses the model’s final tag to create a local booking request for each message. Each request calls the booking tool once. The tool rebuilds the schedule in priority order, then by arrival time and message ID. A new safety request takes precedence over lower tiers when the schedule is rebuilt. Safety inspections take the earliest open workshop bays, with 24 on Monday, 34 on Tuesday, 42 on Wednesday and 5 on Thursday. Other work can use different resources while safety cases wait for a bay.

The slot file has no center or fault mapping. The tool treats it as one shared calendar and records the requested center without claiming a location match. The routing rules in [booking_tool.py](booking_tool.py) keep workshop faults in bays, allow vans for wipers and charge ports, and route account questions to callbacks. Software issues can use remote diagnostics or a workshop inspection. The tool reserves enough compatible slots for less flexible requests and treats simultaneous options at REMOTE-DESK as one resource. It stops if it cannot place a request. The CSV is a proposed schedule and does not create external appointments.

### Original booking and match-and-miss prompt

I want you to use the Overnight Fault Messages and  Open Service Slots docs I have attched to build the booking tool the model calls once for each message.

Here are the rules I need you to absolutely abide by:

- Each message should get its slot by level of urgency; safety_urgent tagged messages should be given higher priority, then soon tagged messages, and finally routine tagged messages.
- Base it on the slot_type and bay_id rows most especially to confirm the day for a slot
- If more safety faults arrive more than a particular day can account, push the non-safety bookings back so that the safety overflow gets the vacated slots, either that day or the next(and so on)
- There are different slot types, so ensure that each message matches the particular and not putting any message into any slot
- Each message gets its own slot to ensure undivided attention of the engineer on the fault, no two messages should share a single sot to ensure slot_ids remain unique


Create an aptly named folder in the repo called bookings/ and output the results of the booking tool run into a .csv file in the bookings/ folder that you will name booking_slots.csv.

Ensure to compare the safety_tags against the hand-checked messages in the Overnight Fault Messages doc to guarantee accuracy.

Ensure to list all hand-checked messages that match the tag and which message_ids were missed. This match and miss list is a different result that should be saved in separate file. Create a match_and_miss/ folder and in that folder, create a match_and_miss.csv file and save the results of the matching. I want it to be properly and well detailed with accuracy, detailing the matches and misses.
