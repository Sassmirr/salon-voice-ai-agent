# 🎙️ AI Salon Voice Booking Agent

A real-time AI-powered voice assistant that handles salon appointment bookings via phone calls using Twilio, Deepgram, and Gemini.

---

## 🚀 Features

* 📞 Real-time voice interaction (Twilio Media Streams)
* 🧠 AI-powered conversation (Gemini)
* 🎧 Speech-to-text (Deepgram)
* 🔊 Text-to-speech with barge-in support
* 📅 Multi-service booking (haircut, facial)
* 🔁 Modify / cancel appointments
* 🧠 Context-aware conversation handling
* ⚡ Low-latency streaming responses

---

## 🏗️ Tech Stack

* FastAPI
* Twilio
* Deepgram
* Google Gemini API
* Python

---

## ⚙️ Setup

```bash
git clone https://github.com/your-username/salon-voice-ai-agent.git
cd salon-voice-ai-agent

pip install -r requirements.txt
```

Create `.env`:

```
DEEPGRAM_API_KEY=your_key
GEMINI_API_KEY=your_key
TWILIO_ACCOUNT_SID=your_sid
TWILIO_AUTH_TOKEN=your_token
```

Run:

```bash
uvicorn app.main:app --reload
```

---

## 📞 How It Works

1. User calls Twilio number
2. Audio streamed to backend via WebSocket
3. Deepgram transcribes speech
4. Gemini processes intent
5. System handles booking logic
6. Response streamed back as audio

---

## 🎯 Use Case

Automate salon appointment booking with a real-time AI receptionist that:

* handles calls 24/7
* reduces manual workload
* improves customer experience

---

## 📌 Status

Production-grade MVP 🚀
