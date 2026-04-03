# Appointment Scheduler Voice Agent

A voice agent for a fictional clinic ("Sunrise Health Clinic") that checks available time slots, books appointments, and handles cancellations using AssemblyAI's Speech-to-Speech API.

## What it demonstrates

- **Multi-step tool calling** — check availability, then book, with confirmation in between
- **Stateful mock data** — booked slots become unavailable within the session
- **Structured data collection** — gathering date, time, name, and reason through conversation

## Setup

1. Get an API key from your [AssemblyAI dashboard](https://www.assemblyai.com/app)

2. Install dependencies (from the repo root):

```bash
pip install -r ../requirements.txt
```

3. Run:

```bash
export ASSEMBLYAI_API_KEY="your-key"
python main.py
```

## Try these conversations

- "What's available on Thursday?" — checks slots for April 10
- "I'd like to book an appointment for Monday at 9 AM" — books directly
- "Can I cancel appointment APT-1234?" — cancels (use the ID from a previous booking)

## Tools

| Tool | Description |
|------|-------------|
| `check_availability` | Check open time slots for a given date |
| `book_appointment` | Book a slot with patient name and reason |
| `cancel_appointment` | Cancel an existing appointment by ID |

## Available dates

| Date | Day | Initial slots |
|------|-----|--------------|
| 2026-04-07 | Monday | 9:00 AM, 10:00 AM, 11:00 AM, 2:00 PM, 3:00 PM |
| 2026-04-08 | Tuesday | 9:00 AM, 11:00 AM, 1:00 PM, 4:00 PM |
| 2026-04-09 | Wednesday | 10:00 AM, 2:00 PM, 3:00 PM |
| 2026-04-10 | Thursday | 9:00 AM, 10:00 AM, 1:00 PM, 2:00 PM, 3:00 PM, 4:00 PM |
| 2026-04-11 | Friday | 9:00 AM, 11:00 AM |
