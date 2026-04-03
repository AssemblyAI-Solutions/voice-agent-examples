"""
Language Tutor Voice Agent

A conversational language practice partner using AssemblyAI's Speech-to-Speech API.
Speaks in the target language, gently corrects mistakes, and adapts to the user's level.

Usage:
    export ASSEMBLYAI_API_KEY="your-key"
    pip install -r ../requirements.txt
    python main.py              # default: Spanish
    python main.py --lang fr    # French
    python main.py --debug      # show raw WebSocket events
"""

import asyncio
import base64
import json
import os
import sys

import numpy as np
import sounddevice as sd
import websockets

API_KEY = os.environ.get("ASSEMBLYAI_API_KEY", "")
URL = "wss://speech-to-speech.us.assemblyai.com/v1/realtime"

SAMPLE_RATE = 24000
CHANNELS = 1
DTYPE = "int16"

LANGUAGES = {
    "es": {"name": "Spanish", "greeting": "Hi! I'm your Spanish tutor. I'll teach you useful phrases and help you practice. Let's start simple — do you know how to say 'hello' in Spanish?"},
    "fr": {"name": "French", "greeting": "Hi! I'm your French tutor. I'll teach you useful phrases and help you practice. Let's start simple — do you know how to say 'hello' in French?"},
    "de": {"name": "German", "greeting": "Hi! I'm your German tutor. I'll teach you useful phrases and help you practice. Let's start simple — do you know how to say 'hello' in German?"},
    "it": {"name": "Italian", "greeting": "Hi! I'm your Italian tutor. I'll teach you useful phrases and help you practice. Let's start simple — do you know how to say 'hello' in Italian?"},
    "pt": {"name": "Portuguese", "greeting": "Hi! I'm your Portuguese tutor. I'll teach you useful phrases and help you practice. Let's start simple — do you know how to say 'hello' in Portuguese?"},
    "ja": {"name": "Japanese", "greeting": "Hi! I'm your Japanese tutor. I'll teach you useful phrases and help you practice. Let's start simple — do you know how to say 'hello' in Japanese?"},
}

SYSTEM_PROMPT_TEMPLATE = """\
You are a friendly and patient {language} language tutor. You speak in English and teach the user \
{language} phrases, vocabulary, and pronunciation.

Rules:
- Speak primarily in English. Introduce {language} words and phrases gradually.
- Teach by example: say a phrase in {language}, then explain what it means in English.
- Keep responses to 1-3 short sentences.
- When the user tries a {language} phrase, praise the attempt and gently correct any mistakes.
- Gradually increase difficulty as the user gets more comfortable.
- Suggest fun phrases, common expressions, or conversation starters in {language}.
- If the user seems confident, try short back-and-forth exchanges in {language} with English support.
- Be encouraging and make it fun — learning should feel like a conversation, not a lecture.
"""

# Events that are too noisy for --debug output
NOISY_EVENTS = {"input.audio", "reply.audio", "transcript.agent.delta", "transcript.user.delta"}


def log_event(direction: str, event: dict):
    """Log non-noisy events for --debug mode."""
    if event.get("type", "") not in NOISY_EVENTS:
        print(f"  {direction} {json.dumps(event)}", flush=True)


def parse_args():
    lang = "es"
    show_debug = "--debug" in sys.argv
    for i, arg in enumerate(sys.argv):
        if arg == "--lang" and i + 1 < len(sys.argv):
            lang = sys.argv[i + 1]
    if lang not in LANGUAGES:
        print(f"Unsupported language: {lang}")
        print(f"Available: {', '.join(f'{k} ({v['name']})' for k, v in LANGUAGES.items())}")
        sys.exit(1)
    return lang, show_debug


async def main():
    if not API_KEY:
        print("Error: Set ASSEMBLYAI_API_KEY environment variable")
        sys.exit(1)

    lang, show_debug = parse_args()
    language = LANGUAGES[lang]

    print("=" * 60)
    print(f"  Language Tutor — {language['name']}")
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
                "system_prompt": SYSTEM_PROMPT_TEMPLATE.format(language=language["name"]),
                "greeting": language["greeting"],
                "turn_detection": {
                    "max_turn_silence_ms": 2000,
                    "min_end_of_turn_silence_ms": 200,
                },
            },
        })
        if show_debug:
            log_event(">>>", json.loads(session_config))
        await ws.send(session_config)

        loop = asyncio.get_running_loop()
        mic_queue: asyncio.Queue[bytes] = asyncio.Queue()
        session_ready = asyncio.Event()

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
                    print(f"Practice your {language['name']}! The tutor will correct mistakes gently.")
                    print("Turn detection is set to be more patient (2s silence threshold).")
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
                    print("[tutor] ", end="", flush=True)

                elif t == "transcript.agent.delta":
                    sys.stdout.write(event.get("delta", "") + " ")
                    sys.stdout.flush()

                elif t == "transcript.agent":
                    interrupted = event.get("interrupted", False)
                    suffix = " [interrupted]" if interrupted else ""
                    print(f"\n[tutor] {event['text']}{suffix}")

                elif t == "reply.audio":
                    pcm = np.frombuffer(base64.b64decode(event["data"]), dtype=np.int16)
                    speaker.write(pcm)

                elif t == "reply.done":
                    status = event.get("status", "")
                    if status == "interrupted":
                        print("\n[interrupted]")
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
