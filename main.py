"""Clinic WhatsApp Appointment System — production-ready backend.

Patients message the clinic on WhatsApp and the system guides them step by
step (name, concern, date, doctor, available time slot) to book an
appointment. It sends a reminder one hour before the appointment and a
daily report to the clinic owner.

Without a WhatsApp token it runs in demo mode (messages are only logged),
so it can be tested first. Add the token in .env to go live.
"""
import os
import pathlib
import re
import sqlite3
import json
import urllib.request
from datetime import date, datetime, time, timedelta

from fastapi import FastAPI, Request
from fastapi.responses import PlainTextResponse, JSONResponse, HTMLResponse

CLINIC_NAME = os.getenv("CLINIC_NAME", "Dr. Farhan Dental Clinic")
DOCTORS = [d.strip() for d in os.getenv("DOCTORS", "Dr. Farhan").split(",") if d.strip()]
OPEN_HOUR = int(os.getenv("OPEN_HOUR", "10"))
CLOSE_HOUR = int(os.getenv("CLOSE_HOUR", "22"))
SLOT_MINUTES = int(os.getenv("SLOT_MINUTES", "30"))
WHATSAPP_TOKEN = os.getenv("WHATSAPP_TOKEN", "")
PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")
VERIFY_TOKEN = os.getenv("WHATSAPP_VERIFY_TOKEN", "clinic-verify-token")
OWNER_WHATSAPP = os.getenv("OWNER_WHATSAPP", "")
DB_PATH = os.getenv("DB_PATH", "/tmp/clinic.db" if os.getenv("VERCEL") else "clinic.db")

app = FastAPI(title="Clinic WhatsApp Appointment System")


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """CREATE TABLE IF NOT EXISTS appointments(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_number TEXT, name TEXT, problem TEXT, doctor TEXT,
            slot_start TEXT, status TEXT DEFAULT 'booked',
            reminder_sent INTEGER DEFAULT 0, created_at TEXT)"""
    )
    # A doctor's time slot can never be double-booked (enforced in the database)
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS one_booking_per_slot "
        "ON appointments(doctor, slot_start) WHERE status='booked'"
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS sessions(
            number TEXT PRIMARY KEY, step TEXT, name TEXT, problem TEXT,
            appt_date TEXT, doctor TEXT)"""
    )
    return conn


def slots_for(day: date, doctor: str):
    conn = db()
    booked = {
        r["slot_start"]
        for r in conn.execute(
            "SELECT slot_start FROM appointments WHERE doctor=? AND status='booked' AND date(slot_start)=?",
            (doctor, day.isoformat()),
        )
    }
    conn.close()
    out, cur = [], datetime.combine(day, time(OPEN_HOUR))
    end = datetime.combine(day, time(CLOSE_HOUR))
    while cur < end:
        if cur.isoformat() not in booked and cur > datetime.now():
            out.append(cur)
        cur += timedelta(minutes=SLOT_MINUTES)
    return out


def parse_date(text: str):
    t = text.strip().lower()
    today = date.today()
    if t in ("aaj", "aj", "today"):
        return today
    if t in ("kal", "tomorrow"):
        return today + timedelta(days=1)
    if t in ("parso", "parson"):
        return today + timedelta(days=2)
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d-%m", "%d/%m"):
        try:
            d = datetime.strptime(t, fmt).date()
            if fmt in ("%d-%m", "%d/%m"):
                d = d.replace(year=today.year)
                if d < today:
                    d = d.replace(year=today.year + 1)
            return d
        except ValueError:
            continue
    return None


def get_session(conn, number):
    row = conn.execute("SELECT * FROM sessions WHERE number=?", (number,)).fetchone()
    return dict(row) if row else None


def set_session(conn, number, **kw):
    cur = get_session(conn, number) or {
        "number": number, "step": "start", "name": None,
        "problem": None, "appt_date": None, "doctor": None,
    }
    cur.update(kw)
    conn.execute(
        "INSERT OR REPLACE INTO sessions VALUES (?,?,?,?,?,?)",
        (cur["number"], cur["step"], cur["name"], cur["problem"], cur["appt_date"], cur["doctor"]),
    )
    conn.commit()
    return cur


def handle_message(number: str, text: str) -> str:
    """Handle one patient message. This is the core booking flow."""
    text = (text or "").strip()
    low = text.lower()
    conn = db()

    # Clinic owner commands: the owner only uses WhatsApp, nothing else.
    # "report" / "tomorrow" -> tomorrow's schedule, "today" -> today's schedule.
    if OWNER_WHATSAPP and number == OWNER_WHATSAPP and low in (
        "report", "schedule", "tomorrow", "kal", "today", "aaj",
    ):
        conn.close()
        if low in ("today", "aaj"):
            return schedule_report(date.today(), "Today's Schedule")
        return schedule_report(date.today() + timedelta(days=1), "Tomorrow's Schedule")

    if low in ("cancel", "appointment cancel", "cancel karo"):
        row = conn.execute(
            "SELECT * FROM appointments WHERE patient_number=? AND status='booked' "
            "AND slot_start>? ORDER BY slot_start LIMIT 1",
            (number, datetime.now().isoformat()),
        ).fetchone()
        if row:
            conn.execute("UPDATE appointments SET status='cancelled' WHERE id=?", (row["id"],))
            conn.commit()
            conn.close()
            return f"Your appointment has been cancelled ({row['doctor']}, {row['slot_start'][:16].replace('T', ' ')}). To book again, please reply 'appointment'."
        conn.close()
        return "You do not have any upcoming appointment."

    if low in ("reschedule", "time change", "time badalna hai"):
        row = conn.execute(
            "SELECT * FROM appointments WHERE patient_number=? AND status='booked' "
            "AND slot_start>? ORDER BY slot_start LIMIT 1",
            (number, datetime.now().isoformat()),
        ).fetchone()
        if row:
            conn.execute("UPDATE appointments SET status='cancelled' WHERE id=?", (row["id"],))
            conn.commit()
            set_session(conn, number, step="date", name=row["name"],
                        problem=row["problem"], appt_date=None, doctor=None)
            conn.close()
            return (f"Certainly, {row['name']}. Your previous appointment has been cancelled. "
                    f"Please share your preferred new date: 'today', 'tomorrow', or a date (e.g. 25-12).")
        conn.close()
        return "You need an existing appointment to reschedule. Please reply 'appointment' to book one."

    s = get_session(conn, number)
    step = s["step"] if s else "start"

    if step == "start" or low in ("appointment", "booking", "hi", "hello", "assalam-o-alaikum", "salam"):
        set_session(conn, number, step="name", name=None, problem=None, appt_date=None, doctor=None)
        conn.close()
        return f"Welcome to {CLINIC_NAME}. To book an appointment, please share your full name."

    if step == "name":
        set_session(conn, number, step="problem", name=text)
        conn.close()
        return f"Thank you, {text}. Could you briefly describe your dental concern?"

    if step == "problem":
        set_session(conn, number, step="date", problem=text)
        conn.close()
        return "Thank you. Which date would you prefer? Reply 'today', 'tomorrow', or a date (e.g. 25-12)."

    if step == "date":
        d = parse_date(text)
        if not d or d < date.today():
            conn.close()
            return "Sorry, I could not understand that date. Please reply 'today', 'tomorrow', or a date such as 25-12."
        set_session(conn, number, step="doctor", appt_date=d.isoformat())
        conn.close()
        listing = "\n".join(f"{i+1}. {doc}" for i, doc in enumerate(DOCTORS))
        return f"Please select a doctor for {d.isoformat()} by replying with the number:\n{listing}"

    if step == "doctor":
        idx = int(text) - 1 if text.isdigit() else -1
        if not (0 <= idx < len(DOCTORS)):
            conn.close()
            return "Please reply with the doctor's number, for example: 1."
        doctor = DOCTORS[idx]
        set_session(conn, number, step="slot", doctor=doctor)
        day = date.fromisoformat(s["appt_date"])
        conn.close()
        slots = slots_for(day, doctor)
        if not slots:
            return f"All slots for {doctor} on {day.isoformat()} are fully booked. Please reply 'appointment' to start again."
        listing = "\n".join(f"{i+1}. {sl.strftime('%I:%M %p')}" for i, sl in enumerate(slots[:12]))
        return f"Available times with {doctor} are listed below. Please reply with the number:\n{listing}"

    if step == "slot":
        day = date.fromisoformat(s["appt_date"])
        slots = slots_for(day, s["doctor"])[:12]
        idx = int(text) - 1 if text.isdigit() else -1
        if not (0 <= idx < len(slots)):
            conn.close()
            return "Please reply with the time slot number, for example: 1."
        slot = slots[idx]
        conn.execute(
            "INSERT INTO appointments(patient_number,name,problem,doctor,slot_start,created_at) VALUES (?,?,?,?,?,?)",
            (number, s["name"], s["problem"], s["doctor"], slot.isoformat(), datetime.now().isoformat()),
        )
        conn.commit()
        set_session(conn, number, step="start", name=None, problem=None, appt_date=None, doctor=None)
        conn.close()
        return (
            f"✅ Your appointment is confirmed.\n"
            f"Name: {s['name']}\nDoctor: {s['doctor']}\n"
            f"Date/Time: {slot.strftime('%d %b %Y, %I:%M %p')}\n"
            f"You will receive a reminder one hour before your appointment. To cancel, reply 'cancel'. To reschedule, reply 'reschedule'."
        )

    set_session(conn, number, step="start")
    conn.close()
    return "To book an appointment, please reply 'appointment'."


def send_whatsapp(number: str, text: str) -> bool:
    """Send a WhatsApp message. Without a token, demo mode only logs it."""
    if not WHATSAPP_TOKEN or not PHONE_NUMBER_ID:
        print(f"[DEMO WhatsApp -> {number}] {text}")
        return False
    payload = json.dumps({
        "messaging_product": "whatsapp", "to": number,
        "type": "text", "text": {"body": text},
    }).encode()
    req = urllib.request.Request(
        f"https://graph.facebook.com/v21.0/{PHONE_NUMBER_ID}/messages",
        data=payload,
        headers={"Authorization": f"Bearer {WHATSAPP_TOKEN}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.status in (200, 201)


def schedule_report(day: date, title: str) -> str:
    """Appointment schedule for one day, sent to the clinic owner on WhatsApp."""
    conn = db()
    rows = conn.execute(
        "SELECT * FROM appointments WHERE date(slot_start)=? AND status='booked' "
        "ORDER BY slot_start",
        (day.isoformat(),),
    ).fetchall()
    conn.close()
    lines = [
        f"📋 {CLINIC_NAME} — {title}",
        f"{day.strftime('%A, %d %B %Y')} · {len(rows)} appointment(s)",
        "",
    ]
    if not rows:
        lines.append("No appointments booked.")
    for r in rows:
        when = datetime.fromisoformat(r["slot_start"]).strftime("%I:%M %p")
        lines.append(f"• {when} — {r['name']} ({r['doctor']}) · {r['problem']}")
    return "\n".join(lines)


def daily_report(day: date = None) -> str:
    day = day or date.today()
    conn = db()
    rows = conn.execute(
        "SELECT * FROM appointments WHERE date(slot_start)=? ORDER BY slot_start",
        (day.isoformat(),),
    ).fetchall()
    conn.close()
    booked = [r for r in rows if r["status"] == "booked"]
    cancelled = [r for r in rows if r["status"] == "cancelled"]
    lines = [
        f"📋 {CLINIC_NAME} — Daily Report {day.isoformat()}",
        f"Booked: {len(booked)} | Cancelled: {len(cancelled)}",
    ]
    for r in booked:
        lines.append(f"• {r['slot_start'][11:16]} {r['name']} ({r['doctor']}) — {r['problem']}")
    return "\n".join(lines)


def run_reminders(now: datetime = None):
    """Send reminders due one hour before appointments. Run via cron every 15 minutes."""
    now = now or datetime.now()
    window_end = now + timedelta(minutes=75)
    conn = db()
    rows = conn.execute(
        "SELECT * FROM appointments WHERE status='booked' AND reminder_sent=0 "
        "AND slot_start>? AND slot_start<=?",
        (now.isoformat(), window_end.isoformat()),
    ).fetchall()
    sent = []
    for r in rows:
        msg = (
            f"⏰ Reminder: You have an appointment today at {r['slot_start'][11:16]} "
            f"with {r['doctor']} at {CLINIC_NAME}. Please arrive on time."
        )
        send_whatsapp(r["patient_number"], msg)
        conn.execute("UPDATE appointments SET reminder_sent=1 WHERE id=?", (r["id"],))
        sent.append(r["id"])
    conn.commit()
    conn.close()
    return sent


@app.get("/api/health")
def health():
    return {"status": "ok", "clinic": CLINIC_NAME, "demo_mode": not bool(WHATSAPP_TOKEN)}


@app.get("/health")
def health_check():
    """For uptime monitors: 200 when the app and database work, 503 when the database does not."""
    try:
        conn = db()
        try:
            conn.execute("SELECT 1 FROM appointments LIMIT 1")
        finally:
            conn.close()
    except sqlite3.Error:
        return JSONResponse({"status": "error", "database": "unavailable"}, status_code=503)
    return {"status": "ok", "database": "ok"}


@app.post("/chat")
async def chat(request: Request):
    """Browser test page endpoint: the same booking flow used on WhatsApp."""
    body = await request.json()
    number = str(body.get("number", "923001234567"))
    text = str(body.get("text", ""))
    return {"reply": handle_message(number, text)}




@app.get("/", response_class=HTMLResponse)
def test_page():
    page = pathlib.Path(__file__).with_name("demo.html").read_text(encoding="utf-8")
    return page.replace("__CLINIC__", CLINIC_NAME)


@app.post("/demo/reset")
def demo_reset():
    """Clear demo data so the presentation can start fresh."""
    conn = db()
    conn.execute("DELETE FROM appointments")
    conn.execute("DELETE FROM sessions")
    conn.commit()
    conn.close()
    return {"ok": True}


@app.get("/webhook")
def verify(request: Request):
    p = request.query_params
    if p.get("hub.mode") == "subscribe" and p.get("hub.verify_token") == VERIFY_TOKEN:
        return PlainTextResponse(p.get("hub.challenge", ""))
    return PlainTextResponse("forbidden", status_code=403)


@app.post("/webhook")
async def webhook(request: Request):
    body = await request.json()
    try:
        msg = body["entry"][0]["changes"][0]["value"]["messages"][0]
        number, text = msg["from"], msg.get("text", {}).get("body", "")
    except (KeyError, IndexError, TypeError):
        return JSONResponse({"ok": True})
    reply = handle_message(number, text)
    send_whatsapp(number, reply)
    return JSONResponse({"ok": True})


@app.get("/appointments")
def appointments():
    conn = db()
    rows = [dict(r) for r in conn.execute("SELECT * FROM appointments ORDER BY slot_start DESC LIMIT 100")]
    conn.close()
    return rows


@app.get("/report/daily", response_class=PlainTextResponse)
def report():
    return daily_report()


@app.post("/reminders/run")
def reminders():
    return {"sent": run_reminders()}


@app.get("/report/tomorrow", response_class=PlainTextResponse)
def report_tomorrow():
    return schedule_report(date.today() + timedelta(days=1), "Tomorrow's Schedule")


@app.post("/report/send")
def report_send():
    """Evening job: send tomorrow's schedule to the clinic owner on WhatsApp."""
    report_text = schedule_report(
        date.today() + timedelta(days=1), "Tomorrow's Schedule"
    )
    if OWNER_WHATSAPP:
        send_whatsapp(OWNER_WHATSAPP, report_text)
    return {"ok": True, "report": report_text}
