"""Clinic WhatsApp Appointment System — asal deployable backend.

Patient WhatsApp par message karta hai, system step-by-step naam, masla, date,
doctor aur khaali slot le kar appointment book kar deta hai. Appointment se
1 ghanta pehle reminder, aur owner ke liye daily report.

Bina WhatsApp token ke demo mode me chalta hai (messages sirf log hote hain),
taake pehle test/demo ho jaye. Live karne ke liye .env me token lagao.
"""
import os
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
DB_PATH = os.getenv("DB_PATH", "clinic.db")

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
    # Ek doctor ka ek time do dafa book nahi ho sakta (database level par bhi)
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
    """Patient ke message ka jawab. Yehi asal booking flow hai."""
    text = (text or "").strip()
    low = text.lower()
    conn = db()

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
            return f"Aapki appointment cancel kar di gayi hai ({row['doctor']}, {row['slot_start'][:16].replace('T', ' ')}). Dobara booking ke liye 'appointment' likhein."
        conn.close()
        return "Aapki koi upcoming appointment nahi mili."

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
            return (f"Theek hai {row['name']}, purani appointment cancel kar di. "
                    f"Nayi date likhein: 'aaj', 'kal' ya date (maslan 25-12).")
        conn.close()
        return "Reschedule ke liye pehle appointment honi chahiye. 'appointment' likhein."

    s = get_session(conn, number)
    step = s["step"] if s else "start"

    if step == "start" or low in ("appointment", "booking", "hi", "hello", "assalam-o-alaikum", "salam"):
        set_session(conn, number, step="name", name=None, problem=None, appt_date=None, doctor=None)
        conn.close()
        return f"Assalam-o-Alaikum! {CLINIC_NAME} me khush aamdeed. Appointment ke liye apna poora naam likhein."

    if step == "name":
        set_session(conn, number, step="problem", name=text)
        conn.close()
        return f"Shukriya {text}. Aapka masla / takleef kya hai? Short me likh dein."

    if step == "problem":
        set_session(conn, number, step="date", problem=text)
        conn.close()
        return "Theek hai. Kis date ko appointment chahiye? 'aaj', 'kal' ya date likhein (maslan 25-12)."

    if step == "date":
        d = parse_date(text)
        if not d or d < date.today():
            conn.close()
            return "Date samajh nahi ayi. 'aaj', 'kal' ya 25-12 jaisi date likhein."
        set_session(conn, number, step="doctor", appt_date=d.isoformat())
        conn.close()
        listing = "\n".join(f"{i+1}. {doc}" for i, doc in enumerate(DOCTORS))
        return f"{d.isoformat()} ke liye doctor select karein, number likhein:\n{listing}"

    if step == "doctor":
        idx = int(text) - 1 if text.isdigit() else -1
        if not (0 <= idx < len(DOCTORS)):
            conn.close()
            return "Doctor ka number likhein, maslan 1."
        doctor = DOCTORS[idx]
        set_session(conn, number, step="slot", doctor=doctor)
        day = date.fromisoformat(s["appt_date"])
        conn.close()
        slots = slots_for(day, doctor)
        if not slots:
            return f"{doctor} ke {day.isoformat()} ko saare slots full hain. Dobara shuru karne ke liye 'appointment' likhein."
        listing = "\n".join(f"{i+1}. {sl.strftime('%I:%M %p')}" for i, sl in enumerate(slots[:12]))
        return f"{doctor} ke khaali time ye hain, number select karein:\n{listing}"

    if step == "slot":
        day = date.fromisoformat(s["appt_date"])
        slots = slots_for(day, s["doctor"])[:12]
        idx = int(text) - 1 if text.isdigit() else -1
        if not (0 <= idx < len(slots)):
            conn.close()
            return "Slot ka number likhein, maslan 1."
        slot = slots[idx]
        conn.execute(
            "INSERT INTO appointments(patient_number,name,problem,doctor,slot_start,created_at) VALUES (?,?,?,?,?,?)",
            (number, s["name"], s["problem"], s["doctor"], slot.isoformat(), datetime.now().isoformat()),
        )
        conn.commit()
        set_session(conn, number, step="start", name=None, problem=None, appt_date=None, doctor=None)
        conn.close()
        return (
            f"✅ Appointment confirm ho gayi!\n"
            f"Naam: {s['name']}\nDoctor: {s['doctor']}\n"
            f"Date/Time: {slot.strftime('%d %b %Y, %I:%M %p')}\n"
            f"Appointment se 1 ghanta pehle reminder bhej diya jayega. Cancel karna ho to 'cancel' likhein."
        )

    set_session(conn, number, step="start")
    conn.close()
    return "Appointment ke liye 'appointment' likhein."


def send_whatsapp(number: str, text: str) -> bool:
    """Asal WhatsApp message. Token na ho to demo mode: sirf log."""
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
    """Appointment se 1 ghanta pehle wale reminders bhejo. Cron se har 15 min chalao."""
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
            f"⏰ Reminder: Aapki appointment aaj {r['slot_start'][11:16]} par "
            f"{r['doctor']} ke sath {CLINIC_NAME} me hai. Baraye meharbani waqt par pohanch jayein."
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


@app.post("/chat")
async def chat(request: Request):
    """Browser test page ke liye: wohi booking flow jo WhatsApp par chalta hai."""
    body = await request.json()
    number = str(body.get("number", "923001234567"))
    text = str(body.get("text", ""))
    return {"reply": handle_message(number, text)}


TEST_PAGE = """<!DOCTYPE html>
<html lang="ur"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__CLINIC__ — Appointment Test</title>
<style>
body{font-family:system-ui,sans-serif;margin:0;background:#ece5dd}
header{background:#075e54;color:#fff;padding:14px 16px;font-weight:700}
.wrap{max-width:760px;margin:0 auto;padding:12px}
#chat{background:#fff;border-radius:12px;padding:12px;height:46vh;overflow:auto}
.msg{max-width:80%;padding:8px 12px;border-radius:10px;margin:6px 0;white-space:pre-wrap}
.me{background:#dcf8c6;margin-left:auto}.bot{background:#f1f1f1}
.row{display:flex;gap:8px;margin-top:10px}
input{flex:1;padding:12px;border:1px solid #ccc;border-radius:24px;font-size:16px}
button{background:#25d366;border:0;color:#fff;padding:12px 20px;border-radius:24px;font-weight:700;cursor:pointer}
h3{margin:18px 4px 8px}table{width:100%;background:#fff;border-radius:12px;border-collapse:collapse;overflow:hidden}
td,th{padding:8px;text-align:left;border-bottom:1px solid #eee;font-size:14px}
.note{color:#555;font-size:13px;margin:8px 4px}
</style></head><body>
<header>__CLINIC__ — WhatsApp Appointment System (Test)</header>
<div class="wrap">
<p class="note">Ye test page hai. Neeche chat me <b>appointment</b> likh kar booking test karo — bilkul waisa hi flow jo asal WhatsApp par chalega.</p>
<div id="chat"></div>
<div class="row"><input id="t" placeholder="Message likhein... maslan: appointment" autofocus>
<button onclick="send()">Bhejo</button></div>
<h3>Appointments (live)</h3>
<table><thead><tr><th>Time</th><th>Naam</th><th>Masla</th><th>Doctor</th><th>Status</th></tr></thead>
<tbody id="rows"></tbody></table>
</div>
<script>
const chat=document.getElementById('chat'),t=document.getElementById('t');
function add(txt,cls){const d=document.createElement('div');d.className='msg '+cls;d.textContent=txt;chat.appendChild(d);chat.scrollTop=chat.scrollHeight}
async function load(){const r=await fetch('/appointments');const data=await r.json();
document.getElementById('rows').innerHTML=data.map(a=>'<tr><td>'+a.slot_start.replace('T',' ').slice(0,16)+'</td><td>'+a.name+'</td><td>'+a.problem+'</td><td>'+a.doctor+'</td><td>'+a.status+'</td></tr>').join('')||'<tr><td colspan=5>Abhi koi appointment nahi</td></tr>'}
async function send(){const text=t.value.trim();if(!text)return;add(text,'me');t.value='';
const r=await fetch('/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({number:'923001234567',text})});
const d=await r.json();add(d.reply,'bot');load()}
t.addEventListener('keydown',e=>{if(e.key==='Enter')send()});
add('Assalam-o-Alaikum! Appointment ke liye "appointment" likhein.','bot');load();setInterval(load,5000);
</script></body></html>"""


@app.get("/", response_class=HTMLResponse)
def test_page():
    return TEST_PAGE.replace("__CLINIC__", CLINIC_NAME)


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


@app.post("/report/send")
def report_send():
    if OWNER_WHATSAPP:
        send_whatsapp(OWNER_WHATSAPP, daily_report())
    return {"ok": True, "report": daily_report()}
