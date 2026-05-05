# How A Request Flows

This is the most important mental model in the entire project.

If you understand this file, the rest of the codebase becomes much easier to understand.

## The Core Principle

The system does not simply take user text and send it to a model.

Instead, it runs the request through a controlled pipeline.
Each stage exists to solve one business or engineering problem.

## High-Level Flow

1. The user sends a request to `POST /v1/chat` or `POST /v1/chat/stream`.
2. FastAPI receives the request in [app/main.py](D:/Projects/AI/Project1/app/main.py:1).
3. The auth layer verifies the token and extracts user identity.
4. Logging assigns a request ID so this request can be traced later.
5. Guardrails check rate limits, abuse limits, and request size limits.
6. Safety policy checks whether the request should be blocked, refused, or constrained.
7. Redaction masks sensitive data for logs and traces.
8. The router decides which model path should handle the request.
9. The prompt layer selects the prompt version and any experiment variant.
10. Conversation memory loads recent turns.
11. Retrieval may add internal document context.
12. The semantic cache checks whether a similar request already has a safe cached answer.
13. If needed, the LLM is called.
14. If the route allows tools, the model may request tool calls.
15. The app validates the tool call, runs the connector, sanitizes the output, and returns it to the model.
16. The final answer is returned or streamed to the client.
17. Memory, tracing, cost, metrics, analytics, and experiments are updated.

## Why Every Step Exists

### Authentication

Question answered:
`Who is the user?`

Without this, the system cannot apply user- or tenant-specific rules.

### Authorization

Question answered:
`What is the user allowed to do or access?`

This matters for:

- admin endpoints
- documents
- tools
- workflows

### Rate Limiting And Abuse Controls

Question answered:
`Is this request normal, or is someone spamming the system?`

This protects:

- cost
- uptime
- fairness

### Safety Policy

Question answered:
`Should the system answer this request at all?`

Some requests may need:

- refusal
- partial refusal
- safer phrasing
- reduced capability

### Redaction

Question answered:
`Can we avoid leaking sensitive details into logs and traces?`

This is important because logs often travel farther than the original request.

### Routing

Question answered:
`Which model path is appropriate?`

Examples:

- simple chat
- structured extraction
- tool use
- general reasoning

Routing helps reduce cost and improve latency.

### Prompt Selection

Question answered:
`Which instruction set should the model follow?`

Prompt registries make prompt changes explicit, testable, and reversible.

### Memory

Question answered:
`What happened earlier in this conversation?`

Without memory, follow-up questions lose meaning.

### Retrieval

Question answered:
`What internal knowledge should the model see?`

Retrieval grounds the answer in company information.

### Semantic Cache

Question answered:
`Have we already answered a very similar question?`

If yes, the app may reuse the answer to save time and cost.

### Tool Use

Question answered:
`Do we need fresh data from another system?`

Examples:

- search results
- calendar data
- CRM records
- directory information

### Tracing And Metrics

Question answered:
`Can we inspect what happened after the fact?`

This is essential for debugging, cost analysis, and quality improvement.

## Sync Chat Vs Streaming Chat

### `/v1/chat`

The server waits until the full answer is ready, then returns it in one response.

### `/v1/chat/stream`

The server returns partial chunks over SSE as the answer is generated.

Why streaming matters:

- better perceived speed
- better user experience
- useful for long answers

## A Simple Real-World Example

User asks:

`Search the travel policy and summarize reimbursement rules for meals.`

What happens?

1. user is authenticated
2. safety and size checks pass
3. router sees a search-like task
4. prompt registry picks the tool-capable prompt
5. memory loads recent turns
6. retrieval may fetch travel policy chunks
7. the model may call the search tool
8. tool output is sanitized and isolated
9. the model writes the summary
10. answer is streamed back
11. trace, metrics, cost, and memory are updated

## Where This Flow Lives In Code

The main orchestration logic is in:

- [app/main.py](D:/Projects/AI/Project1/app/main.py:1)
- [app/service.py](D:/Projects/AI/Project1/app/service.py:1)

If you are reading code, `app/service.py` is the most important file after the docs.

## Common Beginner Mistake

A common mistake is to think the model call is the system.

It is not.

The real system is the orchestration around the model:

- policy
- context
- tools
- memory
- retrieval
- logging
- monitoring
- evaluation

That is where most enterprise engineering effort actually goes.
