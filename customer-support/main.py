"""
Customer Support Voice Agent — Acme Store

A voice agent that handles order lookups, returns, and escalation
for a fictional e-commerce store using AssemblyAI's Speech-to-Speech API.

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

# --- Mock data ---

ORDERS = {
    "ORD-1234": {
        "status": "shipped",
        "items": ["Wireless Headphones", "USB-C Cable"],
        "tracking": "1Z999AA10123456784",
        "estimated_delivery": "April 5, 2026",
    },
    "ORD-5678": {
        "status": "delivered",
        "items": ["Running Shoes (Size 10)"],
        "tracking": "1Z999AA10987654321",
        "delivered_date": "March 28, 2026",
    },
    "ORD-9012": {
        "status": "processing",
        "items": ["Standing Desk", "Monitor Arm", "Desk Mat"],
        "estimated_ship_date": "April 3, 2026",
    },
}

SYSTEM_PROMPT = """\
You are a friendly and professional customer support agent for Acme Store, an online electronics and lifestyle retailer.

Rules:
- Keep responses to 1-3 short sentences.
- Always confirm details before taking actions like initiating a return.
- After resolving an issue, ask if there's anything else you can help with.
- If the customer is frustrated or the issue is complex, offer to escalate to a human agent.
- Never make up order information — only use what the tools return.
- If the customer doesn't know their order ID, suggest they check their email for the confirmation.
- Available order IDs for testing: ORD-1234, ORD-5678, ORD-9012.
"""

TOOLS = [
    {
        "type": "function",
        "name": "lookup_order",
        "description": "Look up an order by its order ID. Returns order status, items, and tracking info.",
        "parameters": {
            "type": "object",
            "properties": {
                "order_id": {
                    "type": "string",
                    "description": "The order ID, e.g. ORD-1234",
                }
            },
            "required": ["order_id"],
        },
    },
    {
        "type": "function",
        "name": "initiate_return",
        "description": "Start a return for an order. Only works for delivered orders.",
        "parameters": {
            "type": "object",
            "properties": {
                "order_id": {
                    "type": "string",
                    "description": "The order ID to return",
                },
                "reason": {
                    "type": "string",
                    "description": "Reason for the return",
                },
            },
            "required": ["order_id", "reason"],
        },
    },
    {
        "type": "function",
        "name": "escalate_to_human",
        "description": "Transfer the customer to a human support agent. Use when the issue is complex or the customer requests it.",
        "parameters": {
            "type": "object",
            "properties": {
                "reason": {
                    "type": "string",
                    "description": "Brief summary of the issue for the human agent",
                }
            },
            "required": ["reason"],
        },
    },
]

# Events that are too noisy for --debug output
NOISY_EVENTS = {"input.audio", "reply.audio", "transcript.agent.delta", "transcript.user.delta"}


def execute_tool(name: str, args: dict) -> dict:
    if name == "lookup_order":
        order_id = args.get("order_id", "").upper()
        if order_id in ORDERS:
            return {"order_id": order_id, **ORDERS[order_id]}
        return {"error": f"Order {order_id} not found. Valid test IDs: ORD-1234, ORD-5678, ORD-9012"}

    if name == "initiate_return":
        order_id = args.get("order_id", "").upper()
        reason = args.get("reason", "No reason provided")
        if order_id not in ORDERS:
            return {"error": f"Order {order_id} not found"}
        if ORDERS[order_id]["status"] != "delivered":
            return {"error": f"Order {order_id} is '{ORDERS[order_id]['status']}' — returns are only available for delivered orders"}
        return_id = "RET-" + "".join(random.choices(string.digits, k=6))
        return {
            "return_id": return_id,
            "order_id": order_id,
            "reason": reason,
            "message": f"Return {return_id} created. A prepaid return label has been emailed to the customer.",
        }

    if name == "escalate_to_human":
        reason = args.get("reason", "")
        return {
            "message": "Transferring to a human agent now.",
            "reason": reason,
            "estimated_wait": "under 2 minutes",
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
    print("  Acme Store — Customer Support Voice Agent")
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
                "greeting": "Hi, thanks for calling Acme Store! How can I help you today?",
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
                    print("Test order IDs: ORD-1234 (shipped), ORD-5678 (delivered), ORD-9012 (processing)")
                    print("Try: \"Can you look up order ORD-5678?\" or \"I'd like to return my order\"")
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
