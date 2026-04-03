# Language Tutor Voice Agent

A conversational language practice partner using AssemblyAI's Speech-to-Speech API. Speaks in the target language, gently corrects mistakes, and adapts to your level.

## What it demonstrates

- **Turn detection tuning** — longer silence thresholds (2s) so learners have time to think
- **System prompt design** — pure conversation with no tools, showing the API works great for dialogue
- **Multi-language support** — Spanish, French, German, Italian, Portuguese, Japanese

## Setup

1. Get an API key from your [AssemblyAI dashboard](https://www.assemblyai.com/app)

2. Install dependencies (from the repo root):

```bash
pip install -r ../requirements.txt
```

3. Run:

```bash
export ASSEMBLYAI_API_KEY="your-key"
python main.py              # default: Spanish
python main.py --lang fr    # French
python main.py --lang de    # German
```

## Supported languages

| Code | Language |
|------|----------|
| `es` | Spanish |
| `fr` | French |
| `de` | German |
| `it` | Italian |
| `pt` | Portuguese |
| `ja` | Japanese |

## Turn detection settings

| Setting | Value | Why |
|---------|-------|-----|
| `max_turn_silence_ms` | 2000 | Learners need more time to formulate responses |
| `min_end_of_turn_silence_ms` | 200 | Slightly more patient before responding |
