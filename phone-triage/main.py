"""
Phone Triage / Intake Voice Agent

A front-desk intake agent that collects caller information, categorizes the issue,
and routes the call using AssemblyAI's Speech-to-Speech API.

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

# --- Mock routing data ---

DEPARTMENTS = {
    "billing": {"hold_time": "under 2 minutes", "extension": "x201"},
    "technical": {"hold_time": "about 5 minutes", "extension": "x301"},
    "sales": {"hold_time": "under 1 minute", "extension": "x101"},
    "general": {"hold_time": "about 3 minutes", "extension": "x401"},
}

TICKETS: dict[str, dict] = {}

SYSTEM_PROMPT = """\
You are a calm, professional, and efficient phone triage agent for a company's main phone line.

Your job is to collect the caller's information and route them to the right department.

Rules:
- Keep responses to 1-2 short sentences.
- Collect information in this order: caller's name, reason for calling, urgency level.
- For urgency, ask if it's urgent, normal, or low priority. Help them decide if they're unsure.
- Determine the appropriate department based on the issue:
  - Billing: invoices, payments, charges, refunds, subscription issues
  - Technical: bugs, errors, outages, product not working, setup help
  - Sales: pricing, plans, new accounts, upgrades, demos
  - General: anything else, general questions, feedback
- Confirm all details before saving the intake.
- After saving, route the call and let them know the expected hold time.
- Be empathetic if the caller is frustrated or has an urgent issue.
"""

TOOLS = [
    {
        "type": "function",
        "name": "save_intake",
        "description": "Save the caller's intake information and create a support ticket.",
        "parameters": {
            "type": "object",
            "properties": {
                "caller_name": {"type": "string", "description": "Caller's full name"},
                "issue": {"type": "string", "description": "Brief description of the issue"},
                "urgency": {"type": "string", "description": "Urgency level: urgent, normal, or low"},
                "department": {"type": "string", "description": "Department to route to: billing, technical, sales, or general"},
            },
            "required": ["caller_name", "issue", "urgency", "department"],
        },
    },
    {
        "type": "function",
        "name": "route_call",
        "description": "Route the caller to the appropriate department after intake is saved.",
        "parameters": {
            "type": "object",
            "properties": {
                "ticket_id": {"type": "string", "description": "The ticket ID from save_intake"},
                "department": {"type": "string", "description": "Department to route to"},
                "urgency": {"type": "string", "description": "Urgency level for priority routing"},
            },
            "required": ["ticket_id", "department"],
        },
    },
]

# Events that are too noisy for --debug output
NOISY_EVENTS = {"input.audio", "reply.audio", "transcript.agent.delta", "transcript.user.delta"}


def execute_tool(name: str, args: dict) -> dict:
    if name == "save_intake":
        caller_name = args.get("caller_name", "Unknown")
        issue = args.get("issue", "")
        urgency = args.get("urgency", "normal").lower()
        department = args.get("department", "general").lower()

        if urgency not in ("urgent", "normal", "low"):
            urgency = "normal"
        if department not in DEPARTMENTS:
            department = "general"

        ticket_id = "TKT-" + "".join(random.choices(string.digits, k=5))
        TICKETS[ticket_id] = {
            "caller_name": caller_name,
            "issue": issue,
            "urgency": urgency,
            "department": department,
        }
        return {
            "ticket_id": ticket_id,
            "caller_name": caller_name,
            "issue": issue,
            "urgency": urgency,
            "department": department,
            "message": f"Ticket {ticket_id} created for {caller_name}.",
        }

    if name == "route_call":
        ticket_id = args.get("ticket_id", "").upper()
        department = args.get("department", "general").lower()
        urgency = args.get("urgency", "normal").lower()

        if department not in DEPARTMENTS:
            department = "general"

        dept_info = DEPARTMENTS[department]
        hold_time = "under 1 minute" if urgency == "urgent" else dept_info["hold_time"]

        return {
            "ticket_id": ticket_id,
            "department": department,
            "extension": dept_info["extension"],
            "hold_time": hold_time,
            "message": f"Routing to {department} department ({dept_info['extension']}). Estimated hold time: {hold_time}.",
        }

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
    print("  Phone Triage / Intake Agent")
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
                "greeting": "Thank you for calling. I'll help get you to the right person. Can I start with your name?",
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
                    print("The agent will collect: name, issue, urgency, then route your call.")
                    print("Departments: billing, technical, sales, general")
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
