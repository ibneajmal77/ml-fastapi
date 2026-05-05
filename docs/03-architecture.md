# Architecture By Module

This guide explains the codebase file by file at a high level.

The goal is not to memorize every function.
The goal is to know what responsibility each module owns.

## Entry Layer

### [app/main.py](D:/Projects/AI/Project1/app/main.py:1)

This is the HTTP entrypoint.

Think of it as the front door.

Main responsibilities:

- create the FastAPI app
- register middleware
- wire dependency injection
- expose user endpoints
- expose admin endpoints
- pass requests into the service layer

If an external client talks to this system, it talks to `app/main.py` first.

## Core Orchestration Layer

### [app/service.py](D:/Projects/AI/Project1/app/service.py:1)

This is the central coordinator.

Think of it as the conductor of an orchestra.

It does not "play every instrument" itself, but it tells the other components when and how to act.

Main responsibilities:

- enforce request guards
- invoke safety policy
- run routing
- choose prompts and experiments
- load memory
- load retrieval context
- query semantic cache
- call the LLM
- run tool flows
- store memory
- emit traces, metrics, and cost data

If you want to understand the project deeply, this is the most important code file.

## Model Layer

### [app/llm.py](D:/Projects/AI/Project1/app/llm.py:1)

This wraps Azure OpenAI.

Why have a wrapper?

Because the rest of the project should not need to know provider-specific HTTP details.

Main responsibilities:

- chat completions
- structured outputs
- streaming responses
- embeddings
- conversation summarization
- optional eval judge calls

This layer is useful because it isolates vendor details in one place.

## Routing Layer

### [app/router.py](D:/Projects/AI/Project1/app/router.py:1)

This decides which request path to use.

Examples:

- simple chat
- tool use
- structured extraction
- general reasoning

### [app/router_learning.py](D:/Projects/AI/Project1/app/router_learning.py:1)

This supports the learned routing path.

Main responsibilities:

- feature extraction
- training
- holdout evaluation
- model promotion
- rollback
- registry bookkeeping

Rule-based routing is easier to start with.
Learned routing becomes useful when enough real traffic data exists.

## Prompt And Experiment Layer

### [app/prompts.py](D:/Projects/AI/Project1/app/prompts.py:1)

This chooses the prompt version and prompt variant.

### [app/experiments.py](D:/Projects/AI/Project1/app/experiments.py:1)

This tracks A/B experiments.

Main responsibilities:

- assign variants
- log outcomes
- compare performance
- evaluate guardrails
- support stop or promotion decisions

This matters because prompt changes are product changes.

## Memory And Context Layer

### [app/memory.py](D:/Projects/AI/Project1/app/memory.py:1)

This manages conversation history in Redis.

It stores recent turns and summarizes older ones when the thread grows too large.

### [app/context_builder.py](D:/Projects/AI/Project1/app/context_builder.py:1)

This shapes the context that gets sent to the model.

Main responsibilities:

- limit token usage
- truncate oversized inputs
- combine history, retrieval, and system instructions safely
- isolate untrusted tool and retrieval content

This is an important module because context quality strongly affects model quality.

## Retrieval And Ingestion Layer

### [app/ingestion.py](D:/Projects/AI/Project1/app/ingestion.py:1)

This accepts a document, chunks it, embeds it, and stores the pieces.

### [app/retrieval.py](D:/Projects/AI/Project1/app/retrieval.py:1)

This searches stored chunks and returns the most relevant ones.

Think of this pair as the "knowledge grounding" system.

Without it, the assistant only knows what the base model knows.
With it, the assistant can answer from company-specific content.

## Tool And Connector Layer

### [app/tools.py](D:/Projects/AI/Project1/app/tools.py:1)

This defines the tool surface visible to the model.

### [app/connectors.py](D:/Projects/AI/Project1/app/connectors.py:1)

This is the deeper adapter layer that talks to external enterprise systems.

Main responsibilities:

- permission checks
- quota checks
- audit logging
- retries
- remote calls

### [app/tool_security.py](D:/Projects/AI/Project1/app/tool_security.py:1)

This adds tool-specific constraints and sanitization.

Why this matters:

Tool output is untrusted input.
It must not be treated as if it were a trusted system instruction.

## Safety And Guardrails

### [app/safety.py](D:/Projects/AI/Project1/app/safety.py:1)

This evaluates whether content should be refused or constrained.

### [app/redaction.py](D:/Projects/AI/Project1/app/redaction.py:1)

This removes or masks sensitive patterns before logs and traces are written.

### [app/guards.py](D:/Projects/AI/Project1/app/guards.py:1)

This handles request budgets, rate limits, abuse limits, and related controls.

## Security And Identity

### [app/auth.py](D:/Projects/AI/Project1/app/auth.py:1)

This verifies Azure AD tokens and extracts user claims.

### [app/secrets.py](D:/Projects/AI/Project1/app/secrets.py:1)

This supports secret loading, including Key Vault-backed resolution.

## Observability

### [app/tracing.py](D:/Projects/AI/Project1/app/tracing.py:1)

This records request traces, mainly through Langfuse integration.

### [app/metrics.py](D:/Projects/AI/Project1/app/metrics.py:1)

This exposes Prometheus metrics.

### [app/logging_config.py](D:/Projects/AI/Project1/app/logging_config.py:1)

This configures structured JSON logging.

### [app/costs.py](D:/Projects/AI/Project1/app/costs.py:1)

This estimates and records token and model cost data.

### [app/analytics.py](D:/Projects/AI/Project1/app/analytics.py:1)

This builds offline quality and operational analytics from event data.

## Admin And Control Plane

### [app/admin.py](D:/Projects/AI/Project1/app/admin.py:1)

This provides admin operations such as:

- cache invalidation
- router retrain support
- router rollback
- experiment updates

This is the control plane of the application.

## Workflow Layer

### [app/workflows.py](D:/Projects/AI/Project1/app/workflows.py:1)

This supports multi-step task execution.

Example:

1. search something
2. summarize the result
3. draft an email

Workflows are useful when a single response requires multiple actions or tools.

## Versioning And Evolution

### [app/versioning.py](D:/Projects/AI/Project1/app/versioning.py:1)

This manages config schema and Redis namespace versioning.

Why it matters:

As systems evolve, storage formats and configuration structures change.
Versioning prevents those changes from becoming chaotic.

## Important Artifacts Outside `app/`

- [prompts/registry.yaml](D:/Projects/AI/Project1/prompts/registry.yaml:1): prompt definitions
- [experiments/registry.yaml](D:/Projects/AI/Project1/experiments/registry.yaml:1): experiment setup
- [evals/golden_dataset.yaml](D:/Projects/AI/Project1/evals/golden_dataset.yaml:1): offline evaluation cases
- [data/router_training.jsonl](D:/Projects/AI/Project1/data/router_training.jsonl:1): learned router training set
- [data/router_eval.jsonl](D:/Projects/AI/Project1/data/router_eval.jsonl:1): learned router holdout set
- [requirements.lock.txt](D:/Projects/AI/Project1/requirements.lock.txt:1): pinned dependencies
- [Dockerfile](D:/Projects/AI/Project1/Dockerfile:1): container image definition
- [docker-compose.yml](D:/Projects/AI/Project1/docker-compose.yml:1): local stack startup

## A Useful Mental Model

You can group the code into three big zones:

1. `request serving`
2. `intelligence and context`
3. `safety and operations`

That framing makes the architecture easier to hold in your head.
