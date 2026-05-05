# API Guide

This guide explains the API from a beginner's perspective.

You do not need to know every HTTP detail to understand the purpose of the endpoints.

## Main User Endpoints

### `GET /healthz`

Purpose:

- quick service health check

Used by:

- load balancers
- deployment health probes
- operators

### `GET /metrics`

Purpose:

- expose Prometheus metrics

Used by:

- Prometheus
- dashboards
- monitoring

### `POST /v1/chat`

Purpose:

- normal request-response chat

Use this when:

- you want the final answer in one payload

### `POST /v1/chat/stream`

Purpose:

- stream answer chunks over SSE

Use this when:

- you want better perceived latency
- answers may be long

### `POST /v1/workflows/run`

Purpose:

- run a multi-step workflow

Use this when:

- one user task may require several steps or tools

## Admin Endpoints

These are control-plane endpoints.
They are intended for operators or administrators, not ordinary end users.

### `GET /v1/admin/costs`

Purpose:

- inspect cost information

### `GET /v1/admin/experiments`

Purpose:

- inspect experiment state and outcomes

### `GET /v1/admin/quality-report`

Purpose:

- inspect offline quality analytics

### `POST /v1/admin/documents/ingest`

Purpose:

- load documents into the retrieval system

### `POST /v1/admin/router/retrain`

Purpose:

- trigger router training logic

### `POST /v1/admin/router/rollback`

Purpose:

- roll back to a previous router artifact

### `POST /v1/admin/experiments/update`

Purpose:

- update experiment configuration

### `POST /v1/admin/cache/invalidate`

Purpose:

- clear cache entries deliberately

## What A Chat Request Usually Contains

At a high level, a request may include:

- the user's message
- conversation ID or session information
- tenant or identity context
- flags such as streaming or structured output needs

The exact shapes are defined in [app/schemas.py](D:/Projects/AI/Project1/app/schemas.py:1).

## What A Chat Response Usually Contains

A response may include:

- the final answer
- route information
- model metadata
- prompt version metadata
- retrieval results
- safety metadata
- cache metadata

Why return metadata at all?

Because enterprise clients often need more than just plain text.

## Streaming Mental Model

Streaming is not a different product.
It is the same request pipeline with a different response style.

Instead of:

- wait
- then receive the whole answer

it becomes:

- wait briefly
- then receive chunks

This is useful for chat UIs.

## Why Admin Endpoints Matter

An enterprise system is not just runtime.
It also needs control-plane operations.

Examples:

- ingest new knowledge
- inspect quality
- retrain or roll back routing
- invalidate stale cache
- update experiments

That is why the API includes both product endpoints and operator endpoints.

## API Design Lessons A Beginner Should Notice

### Product And Control Plane Are Separate

User chat and operator controls are different categories.
That is good design.

### Metadata Matters

Raw text is not enough for enterprise apps.
Clients often need route, experiment, safety, and provenance information.

### Streaming Is A UX Feature

It often improves how fast the product feels, even when total compute time is unchanged.

## Where To Study The API In Code

- [app/main.py](D:/Projects/AI/Project1/app/main.py:1)
- [app/schemas.py](D:/Projects/AI/Project1/app/schemas.py:1)

Those two files provide the cleanest view of the external surface of the system.
