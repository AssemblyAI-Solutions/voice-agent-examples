# Phone Triage / Intake Voice Agent

A front-desk intake agent that collects caller information, categorizes the issue, and routes the call to the appropriate department using AssemblyAI's Speech-to-Speech API.

## What it demonstrates

- **Structured data extraction** — collecting name, issue, and urgency through natural conversation
- **Multi-step workflow** — intake then routing as two separate tool calls
- **Department routing** — mapping issues to departments with hold time estimates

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

- "Hi, I'm Alex and I'm having trouble with my account login" — technical issue
- "My name is Jordan, I need to dispute a charge on my last invoice" — billing, likely urgent
- "I'm Sam, just wondering about your pricing plans" — sales inquiry

## Tools

| Tool | Description |
|------|-------------|
| `save_intake` | Create a support ticket with caller info, issue, urgency, and department |
| `route_call` | Route the caller to the right department with hold time estimate |

## Departments

| Department | Extension | Typical hold time |
|------------|-----------|------------------|
| Billing | x201 | Under 2 minutes |
| Technical | x301 | About 5 minutes |
| Sales | x101 | Under 1 minute |
| General | x401 | About 3 minutes |

Urgent calls get priority routing (under 1 minute hold time regardless of department).
