"""
Appointment Scheduler Voice Agent — Sunrise Health Clinic

A voice agent that checks available time slots, books appointments, and handles
cancellations for a fictional clinic using AssemblyAI's Speech-to-Speech API.

Usage:
    export ASSEMBLYAI_API_KEY="your-key"
    pip install -r ../requirements.txt
    python main.py
    python main.py --debug    # show raw WebSocket events
"""

import asyncio
import base64
import json
import os
import random
import string
import sys

import numpy as np
import sounddevice as sd
import websockets

API_KEY = os.environ.get("ASSEMBLYAI_API_KEY", "")
URL = "wss://speech-to-speech.us.assemblyai.com/v1/realtime"

SAMPLE_RATE = 24000
CHANNELS = 1
DTYPE = "int16"

# --- Stateful mock data ---

SCHEDULE = {
    "2026-04-07": ["9:00 AM", "10:00 AM", "11:00 AM", "2:00 PM", "3:00 PM"],
    "2026-04-08": ["9:00 AM", "11:00 AM", "1:00 PM", "4:00 PM"],
    "2026-04-09": ["10:00 AM", "2:00 PM", "3:00 PM"],
    "2026-04-10": ["9:00 AM", "10:00 AM", "1:00 PM", "2:00 PM", "3:00 PM", "4:00 PM"],
    "2026-04-11": ["9:00 AM", "11:00 AM"],
}

APPOINTMENTS: dict[str, dict] = {}

SYSTEM_PROMPT = """\
You are a warm and professional receptionist for Sunrise Health Clinic.

Rules:
- Keep responses to 1-3 short sentences.
- Guide the conversation step by step: greet, ask what they need, walk through booking.
- Always confirm the full appointment details (date, time, name, reason) before booking.
- If no slots are available on a requested date, suggest the next available date.
- For cancellations, ask for the appointment ID and confirm before cancelling.
- Available dates for testing: April 7-11, 2026 (Monday through Friday).
- Be helpful if the user isn't sure what date works — offer to check multiple days.
"""

TOOLS = [
    {
        "type": "function",
        "name": "check_availability",
        "description": "Check available appointment slots for a given date.",
        "parameters": {
            "type": "object",
            "properties": {
                "date": {
                    "type": "string",
                    "description": "Date to check, e.g. 2026-04-07 or April 7",
                }
            },
            "required": ["date"],
        },
    },
    {
        "type": "function",
        "name": "book_appointment",
        "description": "Book an appointment at a specific date and time.",
        "parameters": {
            "type": "object",
            "properties": {
                "date": {"type": "string", "description": "Appointment date, e.g. 2026-04-07"},
                "time": {"type": "string", "description": "Appointment time, e.g. 9:00 AM"},
                "patient_name": {"type": "string", "description": "Patient's full name"},
                "reason": {"type": "string", "description": "Reason for visit"},
            },
            "required": ["date", "time", "patient_name"],
        },
    },
    {
        "type": "function",
        "name": "cancel_appointment",
        "description": "Cancel an existing appointment by its ID.",
        "parameters": {
            "type": "object",
            "properties": {
                "appointment_id": {"type": "string", "description": "The appointment ID to cancel"},
            },
            "required": ["appointment_id"],
        },
    },
]

# Events that are too noisy for --debug output
NOISY_EVENTS = {"input.audio", "reply.audio", "transcript.agent.delta", "transcript.user.delta"}


def normalize_date(date_str: str) -> str | None:
    """Try to match a date string to one of the available dates."""
    date_str = date_str.strip().lower()
    date_map = {
        "april 7": "2026-04-07", "apr 7": "2026-04-07", "monday": "2026-04-07",
        "april 8": "2026-04-08", "apr 8": "2026-04-08", "tuesday": "2026-04-08",
        "april 9": "2026-04-09", "apr 9": "2026-04-09", "wednesday": "2026-04-09",
        "april 10": "2026-04-10", "apr 10": "2026-04-10", "thursday": "2026-04-10",
        "april 11": "2026-04-11", "apr 11": "2026-04-11", "friday": "2026-04-11",
    }
    if date_str in SCHEDULE:
        return date_str
    return date_map.get(date_str)


def execute_tool(name: str, args: dict) -> dict:
    if name == "check_availability":
        date = normalize_date(args.get("date", ""))
        if not date:
            return {"error": f"Date '{args.get('date')}' not recognized. Available dates: April 7-11, 2026."}
        slots = SCHEDULE.get(date, [])
        if not slots:
            available_dates = [d for d, s in SCHEDULE.items() if s]
            return {"date": date, "available_slots": [], "suggestion": f"No slots on {date}. Try: {', '.join(available_dates)}"}
        return {"date": date, "available_slots": slots}

    if name == "book_appointment":
        date = normalize_date(args.get("date", ""))
        time = args.get("time", "")
        patient_name = args.get("patient_name", "Unknown")
        reason = args.get("reason", "General checkup")

        if not date:
            return {"error": f"Date '{args.get('date')}' not recognized."}
        if time not in SCHEDULE.get(date, []):
            return {"error": f"{time} is not available on {date}. Check availability first."}

        apt_id = "APT-" + "".join(random.choices(string.digits, k=4))
        SCHEDULE[date].remove(time)
        APPOINTMENTS[apt_id] = {"date": date, "time": time, "patient": patient_name, "reason": reason}
        return {
            "appointment_id": apt_id,
            "date": date,
            "time": time,
            "patient": patient_name,
            "reason": reason,
            "message": f"Appointment {apt_id} confirmed for {patient_name} on {date} at {time}.",
        }

    if name == "cancel_appointment":
        apt_id = args.get("appointment_id", "").upper()
        if apt_id not in APPOINTMENTS:
            return {"error": f"Appointment {apt_id} not found."}
        apt = APPOINTMENTS.pop(apt_id)
        SCHEDULE[apt["date"]].append(apt["time"])
        SCHEDULE[apt["date"]].sort()
        return {"message": f"Appointment {apt_id} for {apt['patient']} on {apt['date']} at {apt['time']} has been cancelled."}

    return {"error": f"Unknown tool: {name}"}


def log_event(direction: str, event: dict):
    """Log non-noisy events for --debug mode."""
    if event.get("type", "") not in NOISY_EVENTS:
        print(f"  {direction} {json.dumps(event)}", flush=True)


async def main():
    if not API_KEY:
        print("Error: Set ASSEMBLYAI_API_KEY environment variable")
        sys.exit(1)

    show_debug = "--debug" in sys.argv

    print("=" * 60)
    print("  Sunrise Health Clinic — Appointment Scheduler")
    print("=" * 60)
    print()
    if show_debug:
        print("  Debug mode ON — showing raw events")
        print()
    print("Connecting...")

    headers = {"Authorization": f"Bearer {API_KEY}"}

    async with websockets.connect(URL, additional_headers=headers) as ws:
        session_config = json.dumps({
            "type": "session.update",
            "session": {
                "system_prompt": SYSTEM_PROMPT,
                "greeting": "Hello, thank you for calling Sunrise Health Clinic! How can I help you today?",
                "tools": TOOLS,
            },
        })
        if show_debug:
            log_event(">>>", json.loads(session_config))
        await ws.send(session_config)

        loop = asyncio.get_running_loop()
        mic_queue: asyncio.Queue[bytes] = asyncio.Queue()
        session_ready = asyncio.Event()
        pending_tools: list[dict] = []

        def mic_callback(indata, *_):
            if session_ready.is_set():
                loop.call_soon_threadsafe(mic_queue.put_nowait, bytes(indata))

        async def send_audio():
            try:
                while True:
                    chunk = await mic_queue.get()
                    await ws.send(json.dumps({
                        "type": "input.audio",
                        "audio": base64.b64encode(chunk).decode(),
                    }))
            except (asyncio.CancelledError, websockets.exceptions.ConnectionClosed):
                pass

        asyncio.create_task(send_audio())

        with sd.InputStream(samplerate=SAMPLE_RATE, channels=CHANNELS,
                            dtype=DTYPE, callback=mic_callback), \
             sd.OutputStream(samplerate=SAMPLE_RATE, channels=CHANNELS,
                             dtype=DTYPE) as speaker:

            async for message in ws:
                event = json.loads(message)
                t = event.get("type")

                if show_debug:
                    log_event("<<<", event)

                if t == "session.ready":
                    print(f"Connected! Session: {event.get('session_id', '')}")
                    print()
                    print("Available dates: April 7-11, 2026 (Mon-Fri)")
                    print("Try: \"I'd like to book an appointment\" or \"What's available on Thursday?\"")
                    print()
                    print("-" * 60)
                    session_ready.set()

                elif t == "input.speech.started":
                    print("\n[listening]")

                elif t == "input.speech.stopped":
                    print("[processing]")

                elif t == "transcript.user":
                    print(f"[user] {event['text']}")

                elif t == "reply.started":
                    print("[speaking]")
                    print("[agent] ", end="", flush=True)

                elif t == "transcript.agent.delta":
                    sys.stdout.write(event.get("delta", "") + " ")
                    sys.stdout.flush()

                elif t == "transcript.agent":
                    interrupted = event.get("interrupted", False)
                    suffix = " [interrupted]" if interrupted else ""
                    print(f"\n[agent] {event['text']}{suffix}")

                elif t == "tool.call":
                    name = event.get("name", "")
                    args = event.get("args", {})
                    print(f"\n[tool] {name}({json.dumps(args)})")
                    result = execute_tool(name, args)
                    print(f"[result] {json.dumps(result)}")
                    pending_tools.append({
                        "call_id": event.get("call_id", ""),
                        "result": result,
                    })

                elif t == "reply.audio":
                    pcm = np.frombuffer(base64.b64decode(event["data"]), dtype=np.int16)
                    speaker.write(pcm)

                elif t == "reply.done":
                    status = event.get("status", "")
                    if status == "interrupted":
                        print("\n[interrupted]")
                        pending_tools.clear()
                    elif pending_tools:
                        for tool in pending_tools:
                            result_msg = {
                                "type": "tool.result",
                                "call_id": tool["call_id"],
                                "result": json.dumps(tool["result"]),
                            }
                            if show_debug:
                                log_event(">>>", result_msg)
                            await ws.send(json.dumps(result_msg))
                        pending_tools.clear()
                    else:
                        print("[done]")

                elif t in ("error", "session.error"):
                    print(f"[error] {event.get('message')}")
                    if t == "error":
                        break


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\nGoodbye!")
