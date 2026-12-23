# Dr. Farhan Dental Clinic — WhatsApp Appointment System

Patient WhatsApp par message karta hai, system step-by-step **naam → masla → date → doctor → khaali time slot** le kar appointment book kar deta hai.

- Booked time dobara book nahi hota (double-booking database level par roki jati hai)
- Patient `cancel` ya `reschedule` likh kar appointment badal sakta hai
- Appointment se **1 ghanta pehle reminder**
- Clinic owner ko **rozana report**
- Bina WhatsApp token ke **demo/test mode** me chalta hai — pehle apne computer par test karo, phir live karo

Built by **Farhan Zafar** — Flutter + AI/ML developer.

---

## 1. Apne computer par real-time test (5 minute)

Python 3.10+ chahiye. Terminal / Command Prompt me:

```bash
git clone https://github.com/mfarhan077/dr-farhan-dental-clinic-system.git
cd dr-farhan-dental-clinic-system
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

Phir browser me kholo: **http://127.0.0.1:8000**

Wahan WhatsApp jaisi chat milegi. `appointment` likho, naam, masla, `kal`, doctor number, time number — booking confirm ho jayegi aur neeche appointments table me **live** nazar ayegi. `cancel` aur `reschedule` bhi test karo.

API docs: http://127.0.0.1:8000/docs

### Tests chalana
```bash
pytest test_app.py -q
```

---

## 2. GitHub par deploy (repo push)

```bash
git init
git add .
git commit -m "Dr Farhan Dental Clinic WhatsApp appointment system"
git branch -M main
git remote add origin https://github.com/mfarhan077/dr-farhan-dental-clinic-system.git
git push -u origin main
```

> Pehle GitHub par isi naam ka khaali repo banao (README add kiye baghair), phir upar wali commands chalao.

---

## 3. Online live karna (Render — free)

1. [render.com](https://render.com) par GitHub se login karo
2. **New → Web Service** → ye repo select karo (repo me `render.yaml` pehle se hai, settings khud lag jayengi)
3. Deploy ke baad tumhe ek URL milega, maslan `https://dr-farhan-dental-clinic-system.onrender.com`
4. Wahi URL browser me khol kar test page chalega

Railway / VPS par bhi chalega: start command `uvicorn main:app --host 0.0.0.0 --port $PORT` hai.

---

## 4. Asal WhatsApp se connect karna (live clinic ke liye)

1. [Meta for Developers](https://developers.facebook.com) par app banao, **WhatsApp** product add karo
2. Clinic ka number register karo — wahan se `WHATSAPP_TOKEN` aur `WHATSAPP_PHONE_NUMBER_ID` milega
3. Server (Render) ki Environment settings me ye values lagao (`.env.example` dekho):
   - `CLINIC_NAME`, `DOCTORS`, `OPEN_HOUR`, `CLOSE_HOUR`, `SLOT_MINUTES`
   - `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_VERIFY_TOKEN`
   - `OWNER_WHATSAPP` (owner ka number, country code ke sath, maslan `923001234567`)
4. Meta app me webhook lagao:
   - Callback URL: `https://tumhara-server.onrender.com/webhook`
   - Verify token: wohi jo `WHATSAPP_VERIFY_TOKEN` me rakha hai
   - `messages` event subscribe karo
5. Cron jobs lagao (Render Cron ya cron-job.org):
   - Har 15 minute: `POST /reminders/run` (1 ghanta pehle wale reminders)
   - Raat 9 baje: `POST /report/send` (owner ko daily report)

### Note
- 24 ghante ki chat window ke bahar reminder/report bhejne ke liye Meta se approved **template message** chahiye hota hai.
- System sirf appointment leta hai, medical diagnosis nahi karta.
- `.env` file kabhi GitHub par push na karo — token secret hai. `.gitignore` me ye pehle se blocked hai.

## Tech
Python · FastAPI · SQLite · WhatsApp Cloud API (Meta)
