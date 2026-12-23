# Realtime WhatsApp Automation

Connects the appointment system to a real WhatsApp number in realtime.
Patients message the number; the automation books name, concern, date,
doctor and slot, prevents double-booking, sends a 1-hour reminder, and
the owner can reply `report` / `today` / `tomorrow` for the schedule.

## Run it (test on your own number)

```bash
cd whatsapp-bot
npm install
npm start
```

A QR code appears in the terminal. On your phone open
WhatsApp > Settings > Linked Devices > Link a Device and scan it.
Then message your number from another phone: the automation replies
instantly and books the appointment.

Set the owner number (digits only, with country code) so `report` works:

```bash
OWNER_NUMBER=923001234567 npm start
```

## Important

- This links like WhatsApp Web. Keep the computer/server running for
  realtime replies; when it stops, replies stop.
- Use a dedicated clinic number for clients, keep message volume
  normal, and never send bulk/spam messages — WhatsApp can restrict
  numbers that behave like spam.
- For a permanent client setup, the official WhatsApp Cloud API
  (Meta) route in the main README is the long-term option.
