# Dr. Farhan Dental Clinic — WhatsApp Appointment System

[![Tests](https://github.com/mfarhan077/dr-farhan-dental-clinic-system/actions/workflows/tests.yml/badge.svg)](https://github.com/mfarhan077/dr-farhan-dental-clinic-system/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-backend-009688?logo=fastapi&logoColor=white)
![WhatsApp](https://img.shields.io/badge/WhatsApp-Cloud%20API-25D366?logo=whatsapp&logoColor=white)

A WhatsApp appointment automation system for dental clinics. Patients message the clinic on WhatsApp and are guided step by step — **name → dental concern → date → doctor → available time slot** — until their appointment is confirmed.

**Live demo:** https://mfarhan077.github.io/dr-farhan-dental-clinic-system/ — open it on any phone or computer, tap **Book an Appointment**, and run a full booking. The live schedule and the owner's WhatsApp report preview update instantly. No sign-up, nothing to install.

**Live backend (Vercel):** https://dr-farhan-dental-clinic-system-farhanzafars-projects.vercel.app/ — the FastAPI system running online in demo mode, with the browser test page, `/chat` booking endpoint, and `/api/health`.

## See it in action

| 1. The patient says hello | 2. Picks a time slot | 3. Gets the confirmation |
|---|---|---|
| <img src="docs/images/booking-start.png" width="240" alt="Chat where the patient gives a name and concern and is asked for a date"> | <img src="docs/images/booking-slots.png" width="240" alt="List of available time slots for the chosen date"> | <img src="docs/images/booking-confirmed.png" width="240" alt="Confirmation message with the concern, doctor, date and time"> |

The booking shows up at once in the clinic schedule and in the owner's report:

![Demo page with the chat, the live clinic schedule and the owner's WhatsApp report](docs/images/clinic-view.jpg)

## Features

- Guided WhatsApp booking conversation (WhatsApp Cloud API / Meta)
- Double-booking prevention, enforced at the database level
- Patients can cancel or reschedule by replying `cancel` or `reschedule`
- Automatic reminder one hour before the appointment
- The clinic owner only uses WhatsApp: every evening the system sends tomorrow's full schedule (patient, time, doctor, concern), and the owner can reply `report`, `today`, or `tomorrow` anytime to see the schedule
- No software, dashboard, or technical setup for the clinic — the system is hosted by the provider and connected to the clinic's WhatsApp number
- Built-in browser test page with a live appointments table
- Demo mode: runs and can be fully tested without a WhatsApp token

Built by **Farhan Zafar** — Flutter and AI/ML developer.

---

## 1. Test it locally in real time (5 minutes)

Requires Python 3.10 or newer.

```bash
git clone https://github.com/mfarhan077/dr-farhan-dental-clinic-system.git
cd dr-farhan-dental-clinic-system
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

Then open **http://127.0.0.1:8000** in your browser. You will see a WhatsApp-style chat and a live appointments table. Type `appointment`, then follow the prompts (name, concern, `tomorrow`, doctor number, time number). The booking is confirmed in the chat and appears in the table immediately. `cancel` and `reschedule` work the same way.

API documentation: http://127.0.0.1:8000/docs

### Run the tests

```bash
pytest test_app.py -q
```

---

## 2. Deploy online (Vercel or Render)

### Vercel (free, no card)

The repository is Vercel-ready: Vercel detects the FastAPI app in `main.py` automatically.

1. Sign in to [vercel.com](https://vercel.com) with GitHub and choose **Add New → Project**.
2. Import this repository (`mfarhan077/dr-farhan-dental-clinic-system`) and click **Deploy** — no build settings to change.
3. Vercel gives a public URL, for example `https://dr-farhan-dental-clinic-system.vercel.app`. The test page and API work at that URL, and every future `git push` redeploys automatically.

Note: on Vercel's serverless runtime the SQLite database is temporary, so bookings reset between cold starts. That is fine for the demo and testing. For a live clinic, run the same code on a small always-on server (Render, Railway, or any VPS) so appointments, reminders, and the 9 PM owner report persist.

### Render

1. Sign in to [render.com](https://render.com) with GitHub.
2. Choose **New → Web Service** and select this repository. The included `render.yaml` configures the service automatically.
3. After deployment you will get a public URL, for example `https://dr-farhan-dental-clinic-system.onrender.com`. The test page works at that URL.

It also runs on Railway or any VPS with the start command:

```bash
uvicorn main:app --host 0.0.0.0 --port $PORT
```

---

## 3. Connect a real WhatsApp number (go live)

1. Create an app at [Meta for Developers](https://developers.facebook.com) and add the **WhatsApp** product.
2. Register the clinic's phone number. Meta provides a `WHATSAPP_TOKEN` and a `WHATSAPP_PHONE_NUMBER_ID`.
3. Set the environment variables on your server (see `.env.example`):
   - `CLINIC_NAME`, `DOCTORS`, `OPEN_HOUR`, `CLOSE_HOUR`, `SLOT_MINUTES`
   - `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_VERIFY_TOKEN`
   - `OWNER_WHATSAPP` — the owner's number with country code, e.g. `923001234567`
4. Configure the webhook in the Meta app:
   - Callback URL: `https://your-server.onrender.com/webhook`
   - Verify token: the same value as `WHATSAPP_VERIFY_TOKEN`
   - Subscribe to the `messages` event.
5. Schedule two cron jobs (Render Cron or cron-job.org):
   - Every 15 minutes: `POST /reminders/run` — sends the one-hour reminders.
   - Every evening at 9 PM: `POST /report/send` — sends tomorrow's complete schedule to the clinic owner on WhatsApp, so the owner knows exactly which patients are coming and at what time.

### Notes

- Messages sent outside WhatsApp's 24-hour customer service window require a Meta-approved **template message**.
- The system only books appointments; it does not provide medical advice or diagnosis.
- Never commit your `.env` file. It is already blocked in `.gitignore`.

## Tech Stack

Python · FastAPI · SQLite · WhatsApp Cloud API (Meta)

## Contributing

Contributions are welcome — especially from developers who know clinics, WhatsApp automation, or Urdu/Roman Urdu messaging.

- Pick an open issue, ideally one labelled [`good first issue`](https://github.com/mfarhan077/dr-farhan-dental-clinic-system/labels/good%20first%20issue), and comment on it so others know you're on it.
- Read [CONTRIBUTING.md](CONTRIBUTING.md) for setup and test instructions.
- Keep changes small, add tests, and open a pull request.

If this project helps your clinic or your own WhatsApp automation work, consider giving it a ⭐ on GitHub — it helps other clinic owners discover it.
