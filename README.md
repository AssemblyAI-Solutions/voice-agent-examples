# Voice Agent Examples — AssemblyAI Speech-to-Speech API

A collection of voice agent examples built with AssemblyAI's [Speech-to-Speech API](https://www.assemblyai.com/docs). Each example is a self-contained Python script you can run from your terminal.

## Examples

| Example | Description | Key features |
|---------|-------------|-------------|
| [customer-support](customer-support/) | E-commerce support agent for order lookups, returns, and escalation | Multi-tool calling, multi-step flows |
| [language-tutor](language-tutor/) | Conversational language practice partner (6 languages) | Turn detection tuning, pure conversation (no tools) |
| [appointment-scheduler](appointment-scheduler/) | Clinic receptionist that books and cancels appointments | Stateful mock data, structured data collection |
| [interview-practice](interview-practice/) | Mock technical interviewer with feedback | Barge-in handling, longer silence thresholds |
| [phone-triage](phone-triage/) | Intake agent that collects caller info and routes calls | Multi-step workflow, department routing |

## Quick start

Every example follows the same setup:

```bash
# 1. Set your API key
export ASSEMBLYAI_API_KEY="your-key"

# 2. Install dependencies (from the repo root)
pip install -r requirements.txt

# 3. Run any example
cd customer-support
python main.py
```

Get your API key from the [AssemblyAI dashboard](https://www.assemblyai.com/app). You need a credit card on file to access the Speech-to-Speech API.

## API features covered

| Feature | Examples |
|---------|---------|
| Tool calling | customer-support, appointment-scheduler, interview-practice, phone-triage |
| System prompt design | All |
| Turn detection tuning | language-tutor, interview-practice |
| Barge-in / interruption | interview-practice |
| Pure conversation (no tools) | language-tutor |
| Multi-step workflows | customer-support, appointment-scheduler, phone-triage |
| Stateful mock data | appointment-scheduler |

## Debug mode

All examples support `--debug` to show raw WebSocket events (excluding audio chunks):

```bash
python main.py --debug
```

## How it works

The Speech-to-Speech API replaces the traditional STT → LLM → TTS pipeline with a single WebSocket connection. You send raw audio in, and get raw audio back — the API handles transcription, understanding, response generation, and speech synthesis server-side.

Every example follows this flow:

```
1. Connect     Open a WebSocket to wss://speech-to-speech.us.assemblyai.com/v1/realtime
2. Configure   Send session.update with a system prompt, greeting, tools, and turn detection settings
3. Wait        Receive session.ready — the agent is live
4. Stream      Send input.audio chunks from the microphone (PCM16, 24kHz, base64-encoded)
5. Listen      Receive events as the conversation unfolds:

   input.speech.started     User started talking
   transcript.user          Final transcript of what the user said
   reply.started            Agent begins responding
   reply.audio              Audio chunks to play back (PCM16, base64)
   transcript.agent         Final transcript of what the agent said
   tool.call                Agent wants to call a tool — execute it, hold the result
   reply.done               Agent finished — send any pending tool.result messages back

6. Repeat      The loop continues until the user disconnects
```

**Tool calling** works by accumulating results during `tool.call` events and sending them all back at `reply.done` — not immediately. This lets the agent speak a transition phrase ("Let me look that up...") while the tool executes.

**Interruptions** are automatic. If the user speaks while the agent is talking, the server sends `reply.done` with `status: "interrupted"` and any pending tool results are discarded.

See each example's README for specific tools, prompts, and turn detection configuration.
