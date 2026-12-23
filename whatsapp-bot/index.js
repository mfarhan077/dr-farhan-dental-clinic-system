// Dr. Farhan Dental Clinic — realtime WhatsApp appointment automation.
// Run: npm install && npm start, then scan the QR code from
// WhatsApp > Settings > Linked Devices > Link a Device.
import makeWASocket, { useMultiFileAuthState, DisconnectReason, fetchLatestBaileysVersion, Browsers } from "@whiskeysockets/baileys";
import qrcode from "qrcode-terminal";
import pino from "pino";
import fs from "fs";

const CLINIC = process.env.CLINIC_NAME || "Dr. Farhan Dental Clinic";
const OWNER = process.env.OWNER_NUMBER || ""; // e.g. 923001234567 (digits only)
const DOCTORS = ["Dr. Farhan (Dental Surgeon)", "Dr. Ayesha (Orthodontist)"];
const SLOTS = ["10:00 AM","11:00 AM","12:00 PM","02:00 PM","03:00 PM","04:00 PM","05:00 PM","06:00 PM"];
const DB = "appointments.json";

let appts = fs.existsSync(DB) ? JSON.parse(fs.readFileSync(DB)) : [];
const sessions = new Map();
const save = () => fs.writeFileSync(DB, JSON.stringify(appts, null, 2));
const dstr = d => d.toISOString().slice(0, 10);

function parseDate(t) {
  t = t.toLowerCase(); const now = new Date();
  if (t.includes("today")) return dstr(now);
  if (t.includes("tomorrow")) { now.setDate(now.getDate() + 1); return dstr(now); }
  const m = t.match(/(\d{1,2})[-\/](\d{1,2})/);
  if (m) return `${now.getFullYear()}-${m[2].padStart(2,"0")}-${m[1].padStart(2,"0")}`;
  return null;
}
function freeSlots(date) {
  const taken = new Set(appts.filter(a => a.date === date && a.status === "confirmed").map(a => a.doctor + "|" + a.time));
  const out = [];
  DOCTORS.forEach(doc => SLOTS.forEach(tm => { if (!taken.has(doc + "|" + tm)) out.push({ doctor: doc, time: tm }); }));
  return out;
}
function scheduleReport(date) {
  const list = appts.filter(a => a.date === date && a.status === "confirmed");
  return `🦷 Schedule ${date} — ${CLINIC}\n` + (list.length
    ? list.map(a => `• ${a.time} — ${a.name} (${a.problem}) with ${a.doctor}`).join("\n")
    : "No appointments booked.");
}
function handle(from, text) {
  const t = text.trim(), low = t.toLowerCase();
  const isOwner = OWNER && from.startsWith(OWNER);
  if (isOwner && ["report", "today", "tomorrow"].includes(low)) {
    const d = new Date(); if (low !== "today") d.setDate(d.getDate() + 1);
    return scheduleReport(dstr(d));
  }
  let s = sessions.get(from) || {};
  if (low === "cancel" && s.last) {
    const a = appts.find(x => x.id === s.last); if (a) a.status = "cancelled"; save();
    sessions.delete(from);
    return "Your appointment has been cancelled. Reply *appointment* to book again.";
  }
  if (low === "reschedule" && s.last) {
    const a = appts.find(x => x.id === s.last); if (a) a.status = "cancelled"; save();
    sessions.set(from, { step: "date", name: a?.name || "", problem: a?.problem || "" });
    return "No problem. Which date would you like instead? Reply *today*, *tomorrow*, or a date like 26-12.";
  }
  if (!s.step) {
    sessions.set(from, { step: "name" });
    return `Welcome to ${CLINIC} 🦷\nMay I have your full name, please?`;
  }
  if (s.step === "name") {
    s.name = t; s.step = "problem"; sessions.set(from, s);
    return `Thank you, ${t}. What is the dental concern? (e.g. Tooth Pain, Cleaning, Filling, Root Canal)`;
  }
  if (s.step === "problem") {
    s.problem = t; s.step = "date"; sessions.set(from, s);
    return "Which date would you like? Reply *today*, *tomorrow*, or a date like 26-12.";
  }
  if (s.step === "date") {
    const d = parseDate(t);
    if (!d) return "Please reply *today*, *tomorrow*, or a date like 26-12.";
    s.date = d; s.options = freeSlots(d).slice(0, 8); s.step = "slot"; sessions.set(from, s);
    if (!s.options.length) { sessions.delete(from); return "Sorry, all slots are booked for that date. Reply *appointment* to try another date."; }
    return `Available slots on ${d}:\n` + s.options.map((o, i) => `${i + 1}. ${o.doctor} — ${o.time}`).join("\n") + "\nReply with the number of your preferred slot.";
  }
  if (s.step === "slot") {
    const o = s.options?.[parseInt(t) - 1];
    if (!o) return "Please reply with the number of your preferred slot.";
    const a = { id: Date.now(), phone: from, name: s.name, problem: s.problem, date: s.date, time: o.time, doctor: o.doctor, status: "confirmed", reminded: false };
    appts.push(a); save(); sessions.set(from, { last: a.id });
    return `✅ Appointment confirmed!\nName: ${a.name}\nConcern: ${a.problem}\nDoctor: ${a.doctor}\nDate: ${a.date}\nTime: ${a.time}\nWe will remind you 1 hour before. Reply *cancel* or *reschedule* to change it.`;
  }
  sessions.delete(from);
  return "Reply *appointment* to book.";
}

async function start() {
  const { state, saveCreds } = await useMultiFileAuthState("auth");
  const { version } = await fetchLatestBaileysVersion();
  console.log("Starting WhatsApp automation, please wait for the QR code...");
  const sock = makeWASocket({ version, auth: state, logger: pino({ level: "silent" }), browser: Browsers.ubuntu("Chrome"),
    syncFullHistory: false,
    markOnlineOnConnect: true,
    shouldSyncHistoryMessage: () => false,
    getMessage: async () => undefined });
  sock.ev.on("creds.update", saveCreds);
  if (process.env.PAIRING_NUMBER && !state.creds.registered) {
    setTimeout(async () => {
      try {
        const code = await sock.requestPairingCode(process.env.PAIRING_NUMBER.replace(/\D/g, ""));
        console.log("\n========================================");
        console.log("PAIRING CODE:", code.length === 8 ? code.slice(0,4) + "-" + code.slice(4) : code);
        console.log("WhatsApp > Linked Devices > Link a Device >");
        console.log("Link with phone number instead, then enter this code.");
        console.log("========================================\n");
      } catch (e) { console.log("Pairing code failed, use the QR code instead."); }
    }, 5000);
  }
  sock.ev.on("connection.update", ({ connection, lastDisconnect, qr }) => {
    if (qr && !process.env.PAIRING_NUMBER) { console.log("\nScan this QR from WhatsApp > Linked Devices:\n"); qrcode.generate(qr, { small: true }); }
    if (connection === "open") console.log("✅ WhatsApp connected. Automation is live.");
    if (connection === "close") {
      const code = lastDisconnect?.error?.output?.statusCode;
      if (code === DisconnectReason.restartRequired) start();
      else if (code !== DisconnectReason.loggedOut && state.creds.registered) start();
      else if (!state.creds.registered) console.log("Pairing did not complete. Delete the auth folder, run again, and enter the new code within 1 minute.");
      else console.log("Logged out. Delete the auth folder and run again.");
    }
  });
  sock.ev.on("messages.upsert", async ({ messages, type }) => {
    for (const msg of messages) {
      const from = msg.key.remoteJid;
      const text = msg.message?.conversation || msg.message?.extendedTextMessage?.text || "";
      console.log("Incoming:", type, from, "fromMe=" + msg.key.fromMe, JSON.stringify(text));
      if (!msg.message || msg.key.fromMe) continue;
      if (!from || from.endsWith("@g.us") || from === "status@broadcast") continue;
      if (!text.trim()) continue;
      const reply = handle(from, text);
      await sock.sendMessage(from, { text: reply });
      console.log("Replied to", from);
    }
  });
  // Reminder check every minute: message patients 1 hour before their slot.
  setInterval(async () => {
    const now = new Date();
    for (const a of appts) {
      if (a.status !== "confirmed" || a.reminded) continue;
      const when = new Date(`${a.date} ${a.time}`);
      const mins = (when - now) / 60000;
      if (mins > 55 && mins <= 65) {
        a.reminded = true; save();
        await sock.sendMessage(a.phone, { text: `⏰ Reminder: your appointment at ${CLINIC} is today at ${a.time} with ${a.doctor}. Please arrive 10 minutes early.` });
      }
    }
  }, 60000);
}
start();
