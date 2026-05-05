# Security, Safety, And Guardrails

This is one of the most important guides in the project.

A beginner often focuses on "can the model answer well?"
An enterprise engineer must also ask:

- can the system be abused?
- can it leak data?
- can it be tricked?
- can it cause unsafe actions?

This guide explains the defensive layers.

## Security Vs Safety

These terms are related but not identical.

### Security

Security protects the system, data, and permissions.

Examples:

- token verification
- authorization
- secret management
- connector access controls
- rate limiting

### Safety

Safety focuses on harmful or inappropriate behavior, even when the user is authenticated.

Examples:

- refusing unsafe requests
- limiting dangerous outputs
- isolating untrusted retrieved content
- avoiding prompt injection

You need both.

## Identity And Authentication

The project uses Azure AD-style token verification.

Why this matters:

The app must know who the user is before it can:

- enforce tenant boundaries
- enforce connector permissions
- apply admin-only actions
- track per-user cost and activity

Important beginner idea:

An enterprise app is never just "public prompt in, answer out."
Identity is part of almost every decision.

## Authorization

Authorization decides what the authenticated user is allowed to do.

Examples:

- can they use a specific connector?
- can they ingest documents?
- can they hit admin endpoints?
- can they execute workflows?

Authorization is often harder than authentication because business rules vary widely.

## Secrets Management

The project supports loading secrets from configuration and from Key Vault-backed resolution.

Examples of secrets:

- API keys
- connection strings
- service tokens

Why not hardcode them?

Because secrets:

- rotate
- should not live in source code
- need central control

## Rate Limits And Abuse Controls

These controls reduce the chance that one user, script, or attacker can overwhelm the system.

Typical controls include:

- requests per minute
- burst limits
- temporary block windows

Why this matters:

- LLM calls cost money
- overload hurts latency
- abuse hurts everyone

## Token Budgets And Truncation

Users can paste huge documents.
Without limits, that can:

- break token windows
- create slow responses
- explode cost

So the system applies:

- max input size
- token budget checks
- truncation
- context shaping

This is both a reliability control and a cost control.

## Prompt Injection Defense

Prompt injection is one of the biggest practical risks in LLM systems.

The dangerous pattern looks like this:

1. untrusted content enters the system
2. the model reads it
3. the model treats it like a trusted instruction

Sources of untrusted content:

- retrieved documents
- web/search results
- tool outputs
- user-uploaded files

Defenses used here:

- trust-boundary labeling
- tool output sanitization
- context isolation
- safety policy checks

Important beginner insight:

The model is good at reading text, but bad at automatically knowing which text should be obeyed.
That distinction must be enforced by the application.

## PII Redaction

Sensitive user data should not spread freely into observability systems.

So the project includes masking for:

- prompts in logs
- traces
- tool outputs where relevant

This is not just a nice feature.
In many organizations, it is a compliance requirement.

## Refusal Policy

Not every request should be answered.

The safety layer may:

- refuse
- partially answer
- narrow the scope
- mark the output with policy metadata

Why explicit refusal logic matters:

Model defaults alone are not enough for enterprise policy needs.

## Tool Safety

A tool call is more dangerous than a plain answer because it can touch real systems.

That is why the app checks:

- which tools are exposed
- what arguments are allowed
- whether the user has permission
- whether the output should be sanitized
- whether the connector has quotas and audit logs

Think of the tool layer as a controlled gate between the model and the outside world.

## Retrieval Safety

Retrieval makes the assistant more useful, but also introduces risk:

- wrong or stale documents
- over-sharing internal content
- permission mistakes
- prompt injection through retrieved text

A mature system needs:

- document-level ACLs
- freshness/version awareness
- strong retrieval isolation
- citation or provenance signals

## Monitoring For Security And Safety

You do not just need prevention.
You also need detection.

That means measuring:

- refusal rate
- abuse blocks
- tool-call failures
- suspicious spikes
- auth failures
- connector denials

If you cannot observe these signals, you cannot improve them.

## Simple Mental Model

Use this rule:

`Treat every external input as untrusted until the application proves otherwise.`

That includes:

- user text
- documents
- search results
- connector outputs

This single mindset explains a lot of the design in the project.
