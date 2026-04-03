# Customer Support Voice Agent

A voice-powered customer support agent for a fictional e-commerce store ("Acme Store") using AssemblyAI's Speech-to-Speech API.

The agent can look up orders, initiate returns, and escalate to a human agent — all through natural voice conversation.

## What it demonstrates

- **Tool calling** — three tools (order lookup, returns, escalation) with mock data
- **Multi-step conversation flows** — look up an order, then offer a return, then confirm
- **System prompt design** — professional customer support personality that confirms before acting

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

- "Can you check on order ORD-1234?" — looks up a shipped order
- "I'd like to return my running shoes, order ORD-5678" — initiates a return on a delivered order
- "What's the status of ORD-9012?" — checks a processing order
- "I want to return order ORD-1234" — gets rejected (order is shipped, not delivered)
- "I need to talk to a real person" — escalates to human agent

## Tools

| Tool | Description |
|------|-------------|
| `lookup_order` | Look up order status, items, and tracking by order ID |
| `initiate_return` | Start a return for a delivered order |
| `escalate_to_human` | Transfer to a human support agent |

## Test order IDs

| Order ID | Status | Items |
|----------|--------|-------|
| ORD-1234 | Shipped | Wireless Headphones, USB-C Cable |
| ORD-5678 | Delivered | Running Shoes (Size 10) |
| ORD-9012 | Processing | Standing Desk, Monitor Arm, Desk Mat |
