"""Streamlit work queue for service advisors."""
from datetime import datetime
from html import escape

import streamlit as st

import service_queue as desk

st.set_page_config(page_title="Service desk · Fault queue", page_icon=":material/car_repair:", layout="wide")
st.html("""
<style>
.stMainBlockContainer{max-width:1580px;padding:3.5rem 3.5% 2rem}
[data-testid="stHeader"]{background:transparent;height:2.6rem}
[class*="st-key-ticket_"]{background:white;border-color:#d9e1e8!important;border-radius:12px!important;
box-shadow:0 2px 4px #172b3d05;position:relative}
[class*="st-key-ticket_"]:hover{border-color:#86b5ae!important}
[class*="st-key-open_"] button{color:#006c60;font-weight:650}
[class*="st-key-ticket_"] :has([class*="st-key-open_"]),[class*="st-key-open_"],[class*="st-key-open_"] *{position:static!important}
[class*="st-key-open_"] button:after{content:"";position:absolute;inset:0 0 45px;z-index:1;cursor:pointer}
[class*="st-key-ticket_"] [data-testid="stCheckbox"]{position:relative;z-index:1}
[data-testid="stButton"] button,.stFormSubmitButton button{border-radius:9px;font-weight:600}
[data-testid="stTextInput"] input{background:white}
[data-testid="stDialog"] [role="dialog"]{background:#f8fafc}
.brand{display:flex;align-items:center;gap:14px}
.mark{background:#006c60;border-radius:12px;color:white;width:44px;height:44px;font-size:26px;font-weight:700;text-align:center;line-height:44px}
.title{font-size:29px;font-weight:710;letter-spacing:-1px;line-height:1.2}
.eyebrow{font-size:11px;font-weight:700;letter-spacing:1.7px;color:#607387;margin-bottom:3px}
.stats{display:grid;grid-template-columns:repeat(3,1fr);border:1px solid #dae2e9;
border-radius:14px;background:white;padding:18px 0}
.stat{padding:0 8%;display:flex;align-items:center;gap:14px;border-right:1px solid #e1e7eb}
.stat:last-child{border:none}
.num{font-size:29px;letter-spacing:-1px;font-weight:700}
.statlabel{font-size:14px;color:#526278;font-weight:500}
.section{display:flex;align-items:center;gap:9px;color:var(--ink);font-weight:680;font-size:18px;
padding:11px 14px;border-radius:10px;background:var(--bg)}
.dot{height:9px;width:9px;border-radius:50%;background:currentColor}
.pill{margin-left:auto;font-size:14px;background:#ffffffb8;padding:1px 10px;border-radius:20px}
.subject{font-size:16px;font-weight:650;letter-spacing:-.25px;line-height:1.35;margin-bottom:5px;
white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.preview{color:#526278;font-size:14px;line-height:1.45;display:-webkit-box;-webkit-line-clamp:2;
-webkit-box-orient:vertical;overflow:hidden;height:41px;overflow-wrap:anywhere}
.slot{font-size:13px;font-weight:600;margin-top:11px;display:flex;gap:6px;align-items:center;flex-wrap:wrap}
.slotcode{font:12px monospace;color:#51637c}
.chip{display:inline-block;background:#edf2f6;color:#495e74;border-radius:5px;
padding:3px 7px;font-size:12px;font-weight:550;margin-top:8px;margin-right:4px}
.moved{background:#f0eaff;color:#6639a1}
.plan{background:#daf3ed;color:#075a4d}
@media (max-width:760px){.stat{display:block}.num{font-size:23px}.statlabel{font-size:12px}
.stMainBlockContainer{padding-top:3rem}.title{font-size:24px}}
</style>
""")

PAGE_SIZE = 6
LABELS = {"safety_urgent": "Safety urgent", "soon": "Soon", "routine": "Routine"}
COLORS = {"safety_urgent": ("#aa303b", "#fce7ea"), "soon": ("#914e07", "#ffefd4"),
          "routine": ("#24599b", "#e4edfd")}


@st.cache_data
def baseline(version):
    return desk.historical()


def day(value):
    return datetime.fromisoformat(value).strftime("%a, %d %b %Y")


def stamp(row):
    return f"{day(row['slot_date'])} · {row['slot_start_time']} · {row['slot_id']}"


def status(row):
    if row["overflow"]:
        return "Safety overflow"
    if row["previous"]:
        return "Rescheduled" if row["live"] else "Pushed back · estimated"
    return "Original slot"


def card_body(row):
    state = status(row)
    chip = "moved" if state != "Original slot" else ""
    live = '<span class="chip plan">Provisional</span>' if row["live"] else ""
    st.html(f"""
    <div class="subject">{escape(row['message_subject'])}</div>
    <div class="preview">{escape(row['message_text'])}</div>
    <div class="slot">{day(row['slot_date'])} · {row['slot_start_time']}
    <span class="slotcode">{escape(row['slot_id'])}</span></div>
    <span class="chip {chip}">{state}</span>{live}
    """)


def mark(mid, value):
    desk.attend(mid, value)
    st.rerun()


def details(row):
    st.badge(row["message_tag"], color={"safety_urgent":"red","soon":"orange","routine":"blue"}[row["message_tag"]])
    st.text(row["message_subject"])
    st.caption(f"{row['message_id']}  ·  {row['received_at'][:16].replace('T',' ')}  ·  "
               f"Alert {row['vehicle_alert_code']}  ·  {'Attended' if row['attended'] else 'Active'}")
    st.text(row["message_text"])
    st.info(row["fix"])
    st.markdown("**Appointment**")
    st.write(stamp(row))
    st.caption(f"{row['slot_type'].replace('_',' ').title()} · {row['duration_minutes']} min · "
               f"{row['bay_id']} · {row['technician_id']} · {row['service_center']}")
    st.write(status(row))
    if row["previous"]:
        st.caption(("Previous booking" if row["live"] else "Estimated first-come slot") +
                   " · " + stamp(row["previous"]))
    if row["live"]:
        st.caption(f"Provisional timetable · {row['model']} · Raw tag {row['raw_tag']}")
        if row["overflow"]:
            st.warning("No same-day bay available. Escalate to a service advisor now.")
    else:
        st.caption(f"{row['customer_name']} · {row['model_year']} {row['vehicle_model']} · "
                   f"VIN ending {row['vin_last6']} · {row['odometer_km']} km · {row['channel']}")
    done = st.checkbox("Attended", key=f"detail_{row['message_id']}_{row['attended']}", value=row["attended"])
    if done != row["attended"]:
        mark(row["message_id"], done)


@st.dialog("Message details", width="medium")
def open_message(row):
    details(row)


@st.dialog("New fault message", width="medium")
def intake():
    st.caption("OpenRouter receives the text and alert code. Leave personal details out.")
    with st.form("intake"):
        text = st.text_area("Fault message", height=150, placeholder="Paste or type the driver’s report…",
                            max_chars=6000)
        code = st.text_input("Vehicle alert code (optional)", placeholder="Auto-detect or use NONE")
        st.caption("New slots are provisional, based on the November timetable. No external appointment is made.")
        send = st.form_submit_button("Tag and book", type="primary", width="stretch")
    if send:
        if not text.strip():
            st.error("Enter a fault message first.")
            return
        if code.strip() and code.strip().upper() != "NONE" and not desk.CODE.fullmatch(code.strip()):
            st.error("Use a code such as ABS_w002 or leave it blank.")
            return
        try:
            with st.spinner("Checking urgency and finding a compatible slot…"):
                new = desk.submit(text, code, base)
        except ValueError as exc:
            st.error(str(exc))
            return
        st.session_state["submitted"] = new
        st.rerun()


base = baseline(tuple(p.stat().st_mtime_ns for p in (desk.SOURCE, desk.OUTPUT, desk.BOOKINGS, desk.SLOTS)))
rows = desk.queue(base)
if "submitted" in st.session_state:
    new = st.session_state.pop("submitted")
    st.session_state.update(view="Active", urgency="All urgencies", date="All days",
                            moves="All bookings", search="", latest=new["message_id"])
    for tag in LABELS:
        st.session_state["page_"+tag] = 1 + (sum(
            r["message_tag"] == tag and not r["attended"] for r in rows)-1)//PAGE_SIZE if tag == new["message_tag"] else 1

left, right = st.columns([4,1], vertical_alignment="center")
with left:
    st.html("""<div class="brand"><div class="mark">↯</div>
    <div><div class="eyebrow">SERVICE DESK</div><div class="title">Fault queue</div></div></div>""")
if right.button("New message", icon=":material/add:", type="primary", width="stretch"):
    intake()
stats = [(len(rows), "Total processed", "#182b42"),
         (sum(r["message_tag"] == desk.URGENT for r in rows), "Safety urgent", "#b82e40"),
         (sum(bool(r["slot_id"]) for r in rows), "Booked", "#006c60")]
st.html('<div class="stats">'+''.join(
    f'<div class="stat"><span class="num" style="color:{color}">{n}</span><span class="statlabel">{label}</span></div>'
    for n,label,color in stats)+'</div>')
if st.session_state.get("latest"):
    last = next((r for r in rows if r["message_id"] == st.session_state.latest), None)
    if last:
        with st.container(border=True):
            a,b = st.columns([8,1])
            a.write(f"**{last['message_id']}** · {last['message_tag']} · Provisional · {stamp(last)}")
            a.caption(last["fix"]+" · "+last["model"])
            if last["model"] == "Local rules":
                a.warning("OpenRouter unavailable. Used local Pydantic rules.")
            if last["overflow"]:
                a.error("No same-day bay available. Escalate this safety case now.")
            if b.button("Dismiss"):
                del st.session_state.latest
                st.rerun()

def reset_pages():
    for tag in LABELS:
        st.session_state["page_"+tag] = 1


st.session_state.setdefault("view", "Active")
tabs, info = st.columns([3,2], vertical_alignment="center")
view = tabs.segmented_control("Queue", ["Active","Attended"], required=True,
    format_func=lambda v: f"{v}  {sum(r['attended']==(v=='Attended') for r in rows)}",
    key="view", on_change=reset_pages, label_visibility="collapsed")
info.caption("Oldest first   ·   " + ("OpenRouter configured" if desk.key() else "Local rules only") +
             "   ·   Live slots are provisional")
a,b,c,d = st.columns([1.35,1,1.1,1.2])
search = a.text_input("Search all messages", placeholder="MSG-10xxx", icon=":material/search:", key="search").strip().upper()
urgency = b.selectbox("Urgency", ["All urgencies",*LABELS], key="urgency", on_change=reset_pages)
date = c.selectbox("Slot day", ["All days",*sorted({r["slot_date"] for r in rows})],
                   format_func=lambda x: x if x=="All days" else day(x), key="date", on_change=reset_pages)
moves = d.selectbox("Booking status", ["All bookings","All rescheduled","Safety overflow","Pushed back","Original slot"],
    key="moves", on_change=reset_pages, help="Historical delays are estimated against first-come, first-served (FIFO) order.")
if search:
    hit = next((r for r in rows if r["message_id"] == search), None)
    if hit:
        with st.container(border=True):
            details(hit)
    else:
        st.warning("No message with that ID exists.")
    st.stop()

def matches(row):
    return (row["attended"] == (view=="Attended") and (date=="All days" or row["slot_date"]==date)
            and (moves=="All bookings" or moves==status(row)
                 or (moves=="All rescheduled" and status(row)!="Original slot")
                 or (moves=="Pushed back" and row["previous"] and row["message_tag"]!=desk.URGENT)))


groups = list(LABELS) if urgency=="All urgencies" else [urgency]
for col,tag in zip(st.columns(len(groups), gap="medium"), groups):
    group = [r for r in rows if r["message_tag"]==tag and matches(r)]
    ink,bg = COLORS[tag]
    with col:
        st.html(f'<div class="section" style="--ink:{ink};--bg:{bg}"><span class="dot"></span>'
                f'{LABELS[tag]}<span class="pill">{len(group)}</span></div>')
        if not group:
            st.caption("No messages in this section.")
            continue
        pages = (len(group)+PAGE_SIZE-1)//PAGE_SIZE
        pagekey = "page_"+tag
        if st.session_state.get(pagekey,1)>pages:
            st.session_state[pagekey]=pages
        if pages>1:
            page = st.selectbox(f"{LABELS[tag]} page", range(1,pages+1), key=pagekey,
                format_func=lambda n,total=len(group): f"{PAGE_SIZE*(n-1)+1}–{min(PAGE_SIZE*n,total)} of {total} · Page {n}",
                label_visibility="collapsed")
        else:
            page = 1
        for row in group[PAGE_SIZE*(page-1):PAGE_SIZE*page]:
            mid = row["message_id"]
            with st.container(border=True, gap="xsmall", key="ticket_"+mid):
                head, time = st.columns([1.25,1],vertical_alignment="center")
                if head.button(mid, key="open_"+mid, type="tertiary", icon=":material/open_in_new:"):
                    open_message(row)
                time.caption(datetime.fromisoformat(row["received_at"]).strftime("%d %b · %H:%M"))
                card_body(row)
                checked = st.checkbox("Attended", key=f"done_{mid}_{view}", value=row["attended"])
                if checked!=row["attended"]:
                    mark(mid, checked)
