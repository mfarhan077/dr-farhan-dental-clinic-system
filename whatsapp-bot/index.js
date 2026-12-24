// Dr. Farhan Dental Clinic — realtime WhatsApp appointment automation.
// Run: npm install && npm start, then scan the QR code from
// WhatsApp > Settings > Linked Devices > Link a Device.
import makeWASocket, { useMultiFileAuthState, DisconnectReason, fetchLatestBaileysVersion, Browsers, downloadMediaMessage } from "@whiskeysockets/baileys";
import qrcode from "qrcode-terminal";
import pino from "pino";
import fs from "fs";

const CLINIC = process.env.CLINIC_NAME || "Dr. Farhan Dental Clinic";
const OWNER = process.env.OWNER_NUMBER || ""; // e.g. 923001234567 (digits only)
let DOCTORS = ["Dr. Farhan (Dental Surgeon)", "Dr. Ayesha (Orthodontist)"];
let SLOTS = ["10:00 AM","11:00 AM","12:00 PM","02:00 PM","03:00 PM","04:00 PM","05:00 PM","06:00 PM"];
// Doctor-managed settings, changed by the owner on WhatsApp, no dashboard needed.
const SETTINGS_FILE = "settings.json";
let settings = fs.existsSync(SETTINGS_FILE)
  ? JSON.parse(fs.readFileSync(SETTINGS_FILE))
  : { offDates: [], slots: SLOTS, doctors: DOCTORS };
SLOTS = settings.slots || SLOTS;
DOCTORS = settings.doctors || DOCTORS;
const saveSettings = () => fs.writeFileSync(SETTINGS_FILE, JSON.stringify(settings, null, 2));
function makeSlots(fromH, toH) {
  const out = [];
  for (let h = fromH; h < toH; h++) {
    const ap = h >= 12 ? "PM" : "AM";
    const hh = h % 12 === 0 ? 12 : h % 12;
    out.push(`${String(hh).padStart(2, "0")}:00 ${ap}`);
  }
  return out;
}
const DB = "appointments.json";

const ownerAlerts = [];
let appts = fs.existsSync(DB) ? JSON.parse(fs.readFileSync(DB)) : [];
const sessions = new Map();
const save = () => fs.writeFileSync(DB, JSON.stringify(appts, null, 2));
const dstr = d => d.toISOString().slice(0, 10);

function parseDate(t) {
  t = t.toLowerCase(); const now = new Date();
  if (t.includes("today") || t.includes("aaj")) return dstr(now);
  if (t.includes("tomorrow") || /\bkal\b/.test(t)) { now.setDate(now.getDate() + 1); return dstr(now); }
  const m = t.match(/(\d{1,2})[-\/](\d{1,2})/);
  if (m) return `${now.getFullYear()}-${m[2].padStart(2,"0")}-${m[1].padStart(2,"0")}`;
  return null;
}
function freeSlots(date) {
  if (settings.offDates.includes(date)) return [];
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
function extract(s, text) {
  const t = text.trim(), low = t.toLowerCase();
  // Name: "my name is Ali", "mera naam Ali hai", "main Ali hoon"
  const nm = t.match(/(?:my name is|mera naam|mera name|main|i am|i'm)\s+([A-Za-z][A-Za-z ]{1,30}?)(?:\s+hai|\s+hoon|\s+hu|,|\.|$)/i);
  if (nm && !s.name) s.name = nm[1].trim();
  // Concern keywords (English + Roman Urdu)
  const concerns = [
    [/tooth ?pain|daant.*dard|dard|pain/i, "Tooth Pain"],
    [/clean|saaf|safai/i, "Cleaning"],
    [/fill|bharai/i, "Filling"],
    [/root canal/i, "Root Canal"],
    [/brace/i, "Braces Checkup"],
    [/whiten|safed/i, "Teeth Whitening"],
    [/extract|nikal/i, "Extraction"],
    [/checkup|check ?up|muaina/i, "Checkup"],
  ];
  for (const [re, label] of concerns) if (re.test(low) && !s.problem) s.problem = label;
  // Date words
  if (!s.date) { const d = parseDate(low); if (d) s.date = d; }
  if (/parso|day after tomorrow/.test(low) && !s.date) { const d = new Date(); d.setDate(d.getDate() + 2); s.date = dstr(d); }
  // Time like "3 baje", "3pm", "15:00"
  const tm = low.match(/(\d{1,2})(?::(\d{2}))?\s*(am|pm|baje)?/);
  if (tm && /(am|pm|baje|:)/.test(tm[0])) {
    let h = parseInt(tm[1]);
    if (tm[3] === "pm" && h < 12) h += 12;
    if (tm[3] === "baje" && h >= 1 && h <= 8) h += 12; // clinic afternoon hours
    const label = SLOTS.find(x => { const m2 = x.match(/(\d{1,2}):\d{2}\s*(AM|PM)/); let H = parseInt(m2[1]); if (m2[2] === "PM" && H < 12) H += 12; return H === h; });
    if (label && !s.time) s.time = label;
  }
  return s;
}
function nextQuestion(s) {
  if (!s.name) return "May I have your full name, please?";
  if (!s.problem) return `Thank you, ${s.name}. What is the dental concern? For example tooth pain, cleaning, or filling.`;
  if (!s.date) return "Which date suits you? You can say today, tomorrow, or a date like 26-12.";
  const free = freeSlots(s.date);
  if (!free.length) return `Sorry, all slots on ${s.date} are booked. Would another date work for you?`;
  s.options = free.slice(0, 8);
  if (s.time) {
    const hit = s.options.find(o => o.time === s.time);
    if (hit) return null; // ready to book
  }
  return `Here are the available slots on ${s.date}:\n` + s.options.map((o, i) => `${i + 1}. ${o.doctor} — ${o.time}`).join("\n") + "\nReply with a number, or just tell me the time you prefer.";
}
function makePdf(lines) {
  const esc = t => t.replace(/\\/g, "\\\\").replace(/\(/g, "\\(").replace(/\)/g, "\\)").replace(/[^\x20-\x7E]/g, "");
  let content = "BT /F1 16 Tf 50 790 Td ";
  lines.forEach((line, i) => {
    content += `${i === 0 ? "" : "0 -22 Td "}(${esc(line)}) Tj `;
    if (i === 0) content += "/F1 11 Tf ";
  });
  content += "ET";
  const objs = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
    `<< /Length ${content.length} >>\nstream\n${content}\nendstream`,
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
  ];
  let pdf = "%PDF-1.4\n"; const offsets = [];
  objs.forEach((o, i) => { offsets.push(pdf.length); pdf += `${i + 1} 0 obj\n${o}\nendobj\n`; });
  const xref = pdf.length;
  pdf += `xref\n0 ${objs.length + 1}\n0000000000 65535 f \n`;
  offsets.forEach(off => { pdf += String(off).padStart(10, "0") + " 00000 n \n"; });
  pdf += `trailer << /Size ${objs.length + 1} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF`;
  return Buffer.from(pdf, "latin1");
}
function reportLines(date) {
  const list = appts.filter(a => a.date === date && a.status === "confirmed")
    .sort((a, b) => a.time.localeCompare(b.time));
  const lines = [`${CLINIC} - Daily Report ${date}`, `Total patients: ${list.length}`, ""];
  DOCTORS.forEach(doc => {
    const mine = list.filter(a => a.doctor === doc);
    lines.push(`${doc}: ${mine.length} patients`);
    mine.forEach(a => lines.push(`  ${a.time} - ${a.name} - ${a.problem} (approx 30 min)`));
    if (!mine.length) lines.push("  No patients");
    lines.push("");
  });
  if (settings.offDates.includes(date)) lines.push("Clinic was OFF this day.");
  return lines;
}
async function geminiUnderstand(text, sess) {
  const key = process.env.GEMINI_API_KEY;
  if (!key) return null;
  const model = process.env.GEMINI_MODEL || "gemini-3.5-flash-lite";
  const prompt = `You are the friendly appointment assistant of ${CLINIC} on WhatsApp.
Reply naturally in the SAME language the patient used (Urdu, Roman Urdu, Saraiki, Pashto or English). Never sound scripted.
Known so far: ${JSON.stringify({name:sess.name||null, problem:sess.problem||null, date:sess.date||null, time:sess.time||null})}
Doctors: ${DOCTORS.join(", ")}. Slots: ${SLOTS.join(", ")}. Today is ${dstr(new Date())}.
Patient message: "${text}"
Return ONLY JSON: {"reply":"your natural reply, asking only for what is still missing to book","name":null,"problem":null,"date":"YYYY-MM-DD or null","time":"like 03:00 PM or null"}
Fill name/problem/date/time only if the patient clearly said them in this message.`;
  try {
    const r = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "x-goog-api-key": key },
      body: JSON.stringify({ contents: [{ parts: [{ text: prompt }] }],
        generationConfig: { responseMimeType: "application/json" } }),
    });
    const j = await r.json();
    const raw = j.candidates?.[0]?.content?.parts?.[0]?.text;
    return raw ? JSON.parse(raw) : null;
  } catch (e) { console.log("Gemini failed:", e.message); return null; }
}
async function handle(from, text) {
  const t = text.trim(), low = t.toLowerCase();
  const isOwner = OWNER && from.startsWith(OWNER);
  if (isOwner && /(^help$|commands|madad)/.test(low)) {
    return "Doctor commands (just message me):\n• report / today / tomorrow — schedule\n• pdf report — daily report as PDF file\n• add doctor Dr. Ahmed (Dentist) — add a doctor\n• delete doctor Dr. Ahmed — remove a doctor\n• doctors — list all doctors\n• off tomorrow — close bookings for a day\n• on tomorrow — open bookings again\n• available 2pm to 8pm — change clinic hours\n• settings — current hours and off days";
  }
  if (isOwner && /^doctors$/.test(low)) {
    return "Doctors in this clinic:\n" + DOCTORS.map((d, i) => `${i + 1}. ${d}`).join("\n");
  }
  if (isOwner && /^add doctor\s+/i.test(t)) {
    const name = t.replace(/^add doctor\s+/i, "").trim();
    if (name && !DOCTORS.includes(name)) {
      DOCTORS.push(name); settings.doctors = DOCTORS; saveSettings();
      return `Done. ${name} added. Total doctors: ${DOCTORS.length}. Patients can now book with them.`;
    }
    return "That doctor is already in the list.";
  }
  if (isOwner && /^(delete|remove) doctor\s+/i.test(t)) {
    const name = t.replace(/^(delete|remove) doctor\s+/i, "").trim().toLowerCase();
    const before = DOCTORS.length;
    DOCTORS = DOCTORS.filter(d => !d.toLowerCase().includes(name));
    settings.doctors = DOCTORS; saveSettings();
    return DOCTORS.length < before
      ? `Done. Doctor removed. Total doctors now: ${DOCTORS.length}.`
      : "I could not find that doctor. Reply *doctors* to see the list.";
  }
  if (isOwner && /pdf/.test(low)) {
    const d = new Date(); if (!/today|aaj/.test(low)) d.setDate(d.getDate() + 1);
    const ds = parseDate(low) || dstr(d);
    return { pdf: makePdf(reportLines(ds)), fileName: `clinic-report-${ds}.pdf`, caption: `Daily report ${ds}` };
  }
  if (isOwner && /^settings$/.test(low)) {
    return `Clinic hours slots: ${SLOTS.join(", ")}\nOff days: ${settings.offDates.length ? settings.offDates.join(", ") : "none"}`;
  }
  if (isOwner && /\boff\b|band|chutti|leave/.test(low)) {
    const d = parseDate(low) || dstr(new Date());
    if (!settings.offDates.includes(d)) settings.offDates.push(d);
    saveSettings();
    return `Done. Bookings are closed for ${d}. Patients will be told no slots are available that day.`;
  }
  if (isOwner && /\bon\b|kholo|open/.test(low)) {
    const d = parseDate(low) || dstr(new Date());
    settings.offDates = settings.offDates.filter(x => x !== d);
    saveSettings();
    return `Done. Bookings are open again for ${d}.`;
  }
  if (isOwner && /(available|timing|hours|time change)/.test(low)) {
    const m = low.match(/(\d{1,2})\s*(am|pm)?\s*(?:to|se|-|–)\s*(\d{1,2})\s*(am|pm)?/);
    if (m) {
      let fromH = parseInt(m[1]), toH = parseInt(m[3]);
      if ((m[2] === "pm" || (!m[2] && fromH <= 8)) && fromH < 12) fromH += 12;
      if ((m[4] === "pm" || (!m[4] && toH <= 10)) && toH < 12) toH += 12;
      if (toH > fromH) {
        SLOTS = makeSlots(fromH, toH);
        settings.slots = SLOTS; saveSettings();
        return `Done. Clinic hours updated. New slots: ${SLOTS.join(", ")}`;
      }
    }
    return "Please tell me like: available 2pm to 8pm";
  }
  if (isOwner && ["report", "today", "tomorrow"].includes(low)) {
    const d = new Date(); if (low !== "today") d.setDate(d.getDate() + 1);
    return scheduleReport(dstr(d));
  }
  let s = sessions.get(from) || {};
  // Natural conversation first: greetings, thanks, common questions.
  if (/(your name|tumhara naam|aap ka naam|who are you|kaun ho)/.test(low)) {
    return `I am the appointment assistant of ${CLINIC}. I help patients book, cancel and reschedule appointments. How can I help you?`;
  }
  if (/^(assalam|salam|aoa|hello|hi|hey|good (morning|afternoon|evening))/.test(low)) {
    if (s.name || s.problem) {
      const q = nextQuestion(s);
      return "Wa alaikum assalam! " + (q || "How can I help you?");
    }
    sessions.set(from, s);
    if (s.lang === "pashto") return `Wa alaikum assalam, ${CLINIC} ta kha raghlast 🦷\nZa staso sara sanga madad kawam? Ka appointment ghwari, khpal num aw da ghakh masala rata wayast.`;
    if (s.lang === "urdu" || s.lang === "saraiki") return `Wa alaikum assalam, ${CLINIC} me khush amdeed 🦷\nMain aap ki kya madad kar sakta hoon? Appointment chahiye to apna naam aur daant ka masla bata dein.`;
    return `Wa alaikum assalam, and welcome to ${CLINIC} 🦷\nHow can I help you today? If you would like an appointment, just tell me your name and what the dental concern is.`;
  }
  if (/(shukriya|thank|thanks|jazak)/.test(low)) return "You are most welcome. Take care of your smile! 🦷";
  if (/(price|fee|charge|kitne|rate|cost)/.test(low))
    return "Fees depend on the treatment, and the doctor confirms the exact cost after a checkup. Would you like me to book a checkup for you?";
  if (/(location|address|kahan|kidhar|map)/.test(low))
    return `${CLINIC} — please ask the clinic for the exact location pin on this number. Would you like an appointment?`;
  if (/(timing|open|close|band|khulta|hours)/.test(low))
    return "We are open Monday to Saturday, 10:00 AM to 8:00 PM. Would you like me to book a slot for you?";
  if (low === "cancel" && s.last) {
    const a = appts.find(x => x.id === s.last);
    if (a) {
      a.status = "cancelled";
      const mins = (new Date(`${a.date} ${a.time}`) - new Date()) / 60000;
      if (mins >= 0 && mins <= 180) ownerAlerts.push(`Last-minute cancellation: ${a.name}, ${a.date} ${a.time} with ${a.doctor}. The slot is now free.`);
    }
    save();
    sessions.delete(from);
    return "No problem, your appointment has been cancelled. Whenever you are ready, just message me and I will book a new one.";
  }
  if (low === "reschedule" && s.last) {
    const a = appts.find(x => x.id === s.last); if (a) a.status = "cancelled"; save();
    sessions.set(from, { name: a?.name, problem: a?.problem });
    return "Of course. Which date and time would suit you better?";
  }
  // Gemini brain for natural conversation, when a key is configured.
  if (process.env.GEMINI_API_KEY && !isOwner) {
    const ai = await geminiUnderstand(t, s);
    if (ai) {
      if (ai.name && !s.name) s.name = ai.name;
      if (ai.problem && !s.problem) s.problem = ai.problem;
      if (ai.date && !s.date) s.date = ai.date;
      if (ai.time && !s.time) s.time = ai.time;
      s = extract(s, t);
      const q = nextQuestion(s);
      if (!q) {
        const chosen = s.options.find(o => o.time === s.time) || s.options[0];
        const a = { id: Date.now(), phone: from, name: s.name, problem: s.problem, date: s.date, time: chosen.time, doctor: chosen.doctor, status: "confirmed", reminded: false };
        appts.push(a); save(); sessions.set(from, { last: a.id });
        return `✅ All set, ${a.name}! Your appointment is confirmed.\nConcern: ${a.problem}\nDoctor: ${a.doctor}\nDate: ${a.date}\nTime: ${a.time}\nI will remind you 1 hour before. Reply *cancel* or *reschedule* to change it.`;
      }
      sessions.set(from, s);
      return ai.reply || q;
    }
  }
  // Slot choice by number when options were shown.
  if (s.options && /^\d{1,2}$/.test(t)) {
    const o = s.options[parseInt(t) - 1];
    if (o) { s.doctor = o.doctor; s.time = o.time; }
  }
  // Understand whatever the patient said, in any order.
  s = extract(s, t);
  // A short plain reply while we wait for the name is most likely the name.
  if (!s.name && s.askedName && /^[A-Za-z][A-Za-z ]{1,40}$/.test(t) && !/(pain|clean|fill|today|tomorrow|kal|aaj)/i.test(low)) s.name = t;
  if (!s.problem && s.name && s.askedProblem && t.length > 2 && !s.date) s.problem = t;
  const q = nextQuestion(s);
  if (q) {
    s.askedName = !s.name; s.askedProblem = !!s.name && !s.problem;
    sessions.set(from, s);
    return q;
  }
  // Everything known: book it.
  const chosen = s.options.find(o => o.time === s.time) || s.options[0];
  const a = { id: Date.now(), phone: from, name: s.name, problem: s.problem, date: s.date, time: chosen.time, doctor: chosen.doctor, status: "confirmed", reminded: false };
  appts.push(a); save(); sessions.set(from, { last: a.id });
  return `✅ All set, ${a.name}! Your appointment is confirmed.\nConcern: ${a.problem}\nDoctor: ${a.doctor}\nDate: ${a.date}\nTime: ${a.time}\nI will remind you 1 hour before. If anything changes, just reply *cancel* or *reschedule*.`;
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
      let text = msg.message?.conversation || msg.message?.extendedTextMessage?.text || "";
      const isVoice = !!(msg.message?.audioMessage);
      if (isVoice && !text) {
        if (process.env.OPENAI_API_KEY) {
          try {
            const buf = await downloadMediaMessage(msg, "buffer", {});
            const form = new FormData();
            form.append("file", new Blob([buf], { type: "audio/ogg" }), "voice.ogg");
            form.append("model", "whisper-1");
            form.append("response_format", "verbose_json");
            const r = await fetch("https://api.openai.com/v1/audio/transcriptions", {
              method: "POST",
              headers: { Authorization: "Bearer " + process.env.OPENAI_API_KEY },
              body: form,
            });
            const j = await r.json();
            text = j.text || "";
            const lang = (j.language || "").toLowerCase();
            const sess = sessions.get(from) || {};
            sess.lang = lang.startsWith("ps") || lang.includes("pashto") ? "pashto"
              : lang.startsWith("ur") || lang.includes("urdu") ? "urdu"
              : lang.startsWith("sd") || lang.includes("sindhi") ? "saraiki"
              : "english";
            sessions.set(from, sess);
            console.log("Voice transcribed (" + sess.lang + "):", text);
          } catch (e) { console.log("Voice transcription failed:", e.message); }
        }
        if (!text) {
          await sock.sendMessage(from, { text: "I received your voice message, thank you. I could not listen to it just now — could you please type your name and the dental concern? I will book your appointment right away." });
          continue;
        }
      }
      console.log("Incoming:", type, from, "fromMe=" + msg.key.fromMe, JSON.stringify(text));
      if (!msg.message || msg.key.fromMe) continue;
      if (!from || from.endsWith("@g.us") || from === "status@broadcast") continue;
      if (!text.trim()) continue;
      const reply = await handle(from, text);
      if (reply && typeof reply === "object" && reply.pdf) {
        await sock.sendMessage(from, { document: reply.pdf, mimetype: "application/pdf", fileName: reply.fileName, caption: reply.caption });
      } else {
        await sock.sendMessage(from, { text: reply });
      }
      console.log("Replied to", from);
    }
  });
  // Reminder check every minute: message patients 1 hour before their slot.
  setInterval(async () => {
    const now = new Date();
    for (const a of appts) {
      if (a.status !== "confirmed") continue;
      const when = new Date(`${a.date} ${a.time}`);
      const mins = (when - now) / 60000;
      if (!a.reminded && mins > 55 && mins <= 65) {
        a.reminded = true; a.reminderRead = false; save();
        const sent = await sock.sendMessage(a.phone, { text: `⏰ Reminder: Assalamualaikum ${a.name}, your appointment at ${CLINIC} is today at ${a.time} with ${a.doctor}. Please arrive 10 minutes early. Reply cancel or reschedule if you cannot come.` });
        a.reminderMsgId = sent?.key?.id; save();
      }
      // If the reminder is still unread 30 minutes before, escalate:
      // owner alert now, voice-call hook when a calling provider is configured.
      if (a.reminded && !a.reminderRead && !a.escalated && mins > 0 && mins <= 30) {
        a.escalated = true; save();
        ownerAlerts.push(`Reminder not read: ${a.name}, appointment ${a.time} with ${a.doctor}. Please call the patient.`);
        if (process.env.CALL_WEBHOOK_URL) {
          try { await fetch(process.env.CALL_WEBHOOK_URL, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ to: a.phone, name: a.name, time: a.time, doctor: a.doctor, clinic: CLINIC }) }); } catch (e) { console.log("Call hook failed:", e.message); }
        }
      }
    }
    if (OWNER && ownerAlerts.length) {
      const alerts = ownerAlerts.splice(0);
      for (const text of alerts) {
        try { await sock.sendMessage(OWNER + "@s.whatsapp.net", { text: "🔔 " + text }); } catch (e) {}
      }
    }
  }, 60000);
  sock.ev.on("messages.update", updates => {
    for (const u of updates) {
      const a = appts.find(x => x.reminderMsgId && x.reminderMsgId === u.key?.id);
      if (a && u.update?.status >= 4) { a.reminderRead = true; save(); }
    }
  });
}
if (process.argv[1] && import.meta.url.endsWith(process.argv[1].replace(/\\/g, "/").split("/").pop())) start();
export { handle, makePdf, reportLines, ownerAlerts };
