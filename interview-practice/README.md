# Technical Interview Practice Voice Agent

A mock interviewer that asks behavioral and technical questions, listens to your answers, and provides structured feedback using AssemblyAI's Speech-to-Speech API.

## What it demonstrates

- **Barge-in / interruption handling** — interviewer can interject with follow-ups
- **Turn detection tuning** — 3s silence threshold for longer thinking time
- **Tool calling for evaluation** — structured feedback with scores and suggestions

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

## Question categories

- **behavioral** — "Tell me about a time..." style questions
- **technical** — CS fundamentals, system concepts, coding questions
- **system-design** — "How would you design..." style questions

5 questions per category, with automatic rotation to avoid repeats.

## Tools

| Tool | Description |
|------|-------------|
| `get_question` | Pull a random question from a category |
| `evaluate_answer` | Score the answer and provide structured feedback |

## Turn detection settings

| Setting | Value | Why |
|---------|-------|-----|
| `max_turn_silence_ms` | 3000 | Interview answers need long pauses for thinking |
| `interrupt_response` | true | Interviewer can naturally interject |
| `min_interrupt_duration_ms` | 800 | Avoid accidental interruptions |
