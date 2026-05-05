# Retrieval, Ingestion, Memory, And Workflows

This guide explains the parts of the project that make the assistant actually useful in a business environment.

A plain model can answer general questions.
These systems help it work with company-specific context and multi-step tasks.

## Retrieval: Giving The Model Company Knowledge

The base model does not know your internal policies, documents, or wiki pages.

Retrieval fills that gap.

### How Retrieval Works

1. documents are ingested
2. the document is split into chunks
3. each chunk gets an embedding
4. embeddings and metadata are stored
5. a user question is embedded
6. the system finds the closest chunks
7. those chunks are added to model context

This makes answers more grounded in company information.

### Why Chunking Exists

A whole document may be too large or too broad.

Chunking helps because:

- smaller pieces are easier to match
- token usage stays reasonable
- retrieval becomes more precise

## Ingestion: How Documents Enter The System

Ingestion is the "loading dock" for knowledge.

The ingestion module:

- accepts a document or text payload
- splits it
- embeds it
- stores it for later retrieval

Important beginner idea:

Ingestion and retrieval are two halves of the same system.

- ingestion prepares knowledge
- retrieval finds knowledge

## Memory: Letting Conversations Continue Naturally

Memory helps the assistant understand follow-up questions.

Without memory:

User:
`Summarize this travel policy.`

Then:
`Make it shorter.`

The second message is ambiguous.

With memory, the assistant understands what "it" means.

### Why Memory Cannot Be Infinite

If the full conversation is always sent back to the model:

- cost grows
- latency grows
- token limits are hit

So the project keeps a sliding window of recent turns and compresses older context.

## Summarization-On-Overflow

When a conversation grows too long, older history is summarized.

This protects:

- token budget
- latency
- cost

But it tries to preserve important context in a shorter form.

This is a practical compromise between:

- remembering everything
- staying efficient

## Context Building

Context building is the process of deciding what text the model should actually receive.

Possible context sources:

- system prompt
- user message
- recent conversation memory
- summary of older history
- retrieved documents
- tool outputs

The context builder must decide:

- what to include
- what to truncate
- what to keep separate as untrusted content

This is one of the most quality-sensitive parts of an LLM system.

## Workflows: More Than One Step

Sometimes one answer is not enough.
The system may need to do several steps.

Example workflow:

1. search the policy
2. extract reimbursement rules
3. draft an email summary

That is what the workflow layer is for.

### Why Workflows Matter

Workflows turn the assistant from "something that talks" into "something that can help complete tasks."

### Why Workflows Are Also Risky

Each extra step introduces:

- more complexity
- more places to fail
- more security concerns
- more chance of accidental side effects

That is why workflows need strong governance.

## Tools Vs Retrieval

These are related, but not the same.

### Retrieval

- usually works on stored document knowledge
- best for policies, docs, knowledge bases

### Tools

- call live systems
- best for fresh or operational data

Examples:

- retrieval: "What does the HR policy say?"
- tool use: "What meetings do I have today?"

Good enterprise copilots often use both.

## When To Use Which System

### Use Memory When

- the user is continuing the same conversation
- follow-up wording depends on earlier turns

### Use Retrieval When

- the answer depends on internal documents or knowledge

### Use Tools When

- the answer needs live data or actions

### Use Workflows When

- the task naturally has multiple steps

## Common Failure Modes

These systems are powerful, but each has risks.

### Retrieval Failure Modes

- wrong chunks retrieved
- stale content
- missing permissions
- retrieval noise

### Memory Failure Modes

- summary loses key detail
- irrelevant context stays too long
- token budget gets too large

### Workflow Failure Modes

- step 2 depends on wrong step 1 output
- a tool call fails mid-flow
- permissions differ across tools

### Ingestion Failure Modes

- poor chunking
- metadata missing
- duplicate documents
- incompatible file parsing

## The Beginner-Friendly Bottom Line

These systems answer one big question:

`How does the assistant know enough and do enough to be useful in a real company?`

The answer is:

- retrieval gives knowledge
- memory gives continuity
- tools give live data
- workflows give multi-step capability
