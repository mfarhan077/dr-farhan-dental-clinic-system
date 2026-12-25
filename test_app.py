import os
import tempfile
from datetime import datetime, timedelta

os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["CLINIC_NAME"] = "Test Clinic"
os.environ["DOCTORS"] = "Dr. Ahmed,Dr. Fatima"
os.environ["OWNER_WHATSAPP"] = "923009990000"

from fastapi.testclient import TestClient

import main


def book(number="923001112233"):
    assert "full name" in main.handle_message(number, "appointment").lower()
    main.handle_message(number, "Ali Raza")
    main.handle_message(number, "tooth pain")
    reply = main.handle_message(number, "tomorrow")
    assert "Dr. Ahmed" in reply
    reply = main.handle_message(number, "1")
    assert "Available times" in reply
    reply = main.handle_message(number, "1")
    assert "confirmed" in reply
    return reply


def test_full_booking_flow():
    book()
    rows = main.appointments()
    assert len(rows) == 1
    assert rows[0]["name"] == "Ali Raza"
    assert rows[0]["status"] == "booked"


def test_slot_not_double_booked():
    book("923004445556")
    conn = main.db()
    slots = [r["slot_start"] for r in conn.execute(
        "SELECT slot_start FROM appointments WHERE status='booked'")]
    conn.close()
    assert len(slots) == len(set(slots))


def test_cancel_and_report():
    reply = main.handle_message("923001112233", "cancel")
    assert "cancel" in reply.lower()
    report = main.daily_report()
    assert "Daily Report" in report


def test_reminder_window():
    conn = main.db()
    soon = (datetime.now() + timedelta(minutes=50)).isoformat()
    conn.execute(
        "INSERT INTO appointments(patient_number,name,problem,doctor,slot_start,created_at) "
        "VALUES (?,?,?,?,?,?)",
        ("923009998887", "Sara", "checkup", "Dr. Ahmed", soon, datetime.now().isoformat()),
    )
    conn.commit()
    conn.close()
    sent = main.run_reminders()
    assert len(sent) == 1
    assert main.run_reminders() == []  # never sent twice


def test_bad_date():
    main.handle_message("923007778889", "appointment")
    main.handle_message("923007778889", "Bilal")
    main.handle_message("923007778889", "fever")
    assert "could not understand" in main.handle_message("923007778889", "xyz")


def test_owner_whatsapp_commands():
    # The clinic owner only uses WhatsApp: "report" returns tomorrow's schedule.
    reply = main.handle_message("923009990000", "report")
    assert "Tomorrow's Schedule" in reply
    reply = main.handle_message("923009990000", "today")
    assert "Today's Schedule" in reply


def test_health_ok():
    response = TestClient(main.app).get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_health_reports_database_failure(monkeypatch):
    # A database path in a folder that does not exist cannot be opened.
    monkeypatch.setattr(main, "DB_PATH", os.path.join(tempfile.mkdtemp(), "missing", "test.db"))
    response = TestClient(main.app).get("/health")
    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "unavailable"}
