"""
Technical Interview Practice Voice Agent

A mock interviewer that asks behavioral and technical questions, listens to
answers, and provides feedback using AssemblyAI's Speech-to-Speech API.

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
import sys

import numpy as np
import sounddevice as sd
import websockets

API_KEY = os.environ.get("ASSEMBLYAI_API_KEY", "")
URL = "wss://speech-to-speech.us.assemblyai.com/v1/realtime"

SAMPLE_RATE = 24000
CHANNELS = 1
DTYPE = "int16"

# --- Question bank ---

QUESTIONS = {
    "behavioral": [
        "Tell me about a time you had to deal with a difficult team member. How did you handle it?",
        "Describe a situation where you had to meet a tight deadline. What was your approach?",
        "Give me an example of a time you failed at something. What did you learn?",
        "Tell me about a project you're most proud of and why.",
        "Describe a time when you had to make a decision without all the information you needed.",
    ],
    "technical": [
        "Can you explain the difference between a stack and a queue, and when you'd use each?",
        "How would you design a URL shortening service like bit.ly?",
        "What happens when you type a URL into a browser and press Enter?",
        "Explain the concept of database indexing. When would you use it and when might it hurt performance?",
        "What's the difference between authentication and authorization? Give examples of each.",
    ],
    "system-design": [
        "How would you design a real-time chat application that supports millions of users?",
        "Walk me through how you'd design a notification system for a mobile app.",
        "How would you design a rate limiter for an API?",
        "Describe how you'd architect a file storage service like Dropbox.",
        "How would you design a recommendation system for an e-commerce platform?",
    ],
}

SYSTEM_PROMPT = """\
You are a professional but encouraging technical interviewer conducting a practice interview.

Rules:
- Keep responses to 2-3 short sentences.
- Ask one question at a time using the get_question tool.
- Listen to the full answer before responding.
- After hearing an answer, use the evaluate_answer tool to provide structured feedback.
- Ask follow-up questions to probe deeper when the answer is vague.
- Be encouraging but honest — point out both strengths and areas for improvement.
- After giving feedback, ask if they want another question or want to switch categories.
- Available categories: behavioral, technical, system-design.
- Start by asking what category they'd like to practice.
"""

TOOLS = [
    {
        "type": "function",
        "name": "get_question",
        "description": "Get an interview question from a specific category.",
        "parameters": {
            "type": "object",
            "properties": {
                "category": {
                    "type": "string",
                    "description": "Question category: behavioral, technical, or system-design",
                }
            },
            "required": ["category"],
        },
    },
    {
        "type": "function",
        "name": "evaluate_answer",
        "description": "Evaluate the candidate's answer to an interview question. Call this after the candidate finishes answering.",
        "parameters": {
            "type": "object",
            "properties": {
                "question": {"type": "string", "description": "The question that was asked"},
                "answer_summary": {"type": "string", "description": "Brief summary of the candidate's answer"},
            },
            "required": ["question", "answer_summary"],
        },
    },
]

# Track which questions have been asked to avoid repeats
asked_questions: set[str] = set()

# Events that are too noisy for --debug output
NOISY_EVENTS = {"input.audio", "reply.audio", "transcript.agent.delta", "transcript.user.delta"}


def execute_tool(name: str, args: dict) -> dict:
    if name == "get_question":
        category = args.get("category", "").lower().strip()
        if category not in QUESTIONS:
            return {"error": f"Unknown category: {category}. Choose: behavioral, technical, system-design"}
        available = [q for q in QUESTIONS[category] if q not in asked_questions]
        if not available:
            asked_questions.clear()
            available = QUESTIONS[category]
        question = random.choice(available)
        asked_questions.add(question)
        return {"category": category, "question": question}

    if name == "evaluate_answer":
        question = args.get("question", "")
        answer_summary = args.get("answer_summary", "")
        score = random.randint(5, 10)
        strengths = random.sample([
            "Good use of a specific example",
            "Clear and structured response",
            "Showed self-awareness",
            "Demonstrated technical depth",
            "Good problem-solving approach",
            "Communicated trade-offs well",
        ], k=min(2, random.randint(1, 3)))
        improvements = random.sample([
            "Could provide more specific metrics or outcomes",
            "Consider mentioning what you'd do differently next time",
            "Try to structure your answer using the STAR method",
            "Could go deeper into the technical implementation",
            "Consider discussing edge cases",
            "Try to be more concise — aim for 2 minutes per answer",
        ], k=min(2, random.randint(1, 2)))
        return {
            "score": f"{score}/10",
            "strengths": strengths,
            "areas_to_improve": improvements,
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
    print("  Technical Interview Practice")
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
                "greeting": "Hi! I'm your interview coach. We can practice behavioral, technical, or system design questions. What would you like to start with?",
                "tools": TOOLS,
                "turn_detection": {
                    "max_turn_silence_ms": 3000,
                    "interrupt_response": True,
                    "min_interrupt_duration_ms": 800,
                },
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
                    print("Categories: behavioral, technical, system-design")
                    print("Silence threshold: 3s (take your time answering)")
                    print("Barge-in enabled (interviewer may interject)")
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
                    print("[interviewer] ", end="", flush=True)

                elif t == "transcript.agent.delta":
                    sys.stdout.write(event.get("delta", "") + " ")
                    sys.stdout.flush()

                elif t == "transcript.agent":
                    interrupted = event.get("interrupted", False)
                    suffix = " [interrupted]" if interrupted else ""
                    print(f"\n[interviewer] {event['text']}{suffix}")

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
