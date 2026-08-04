# Architecture Overview

This project implements a compact, end-to-end LLM application stack with a clear separation between user interaction, model access, observability, and persistence.

## 1. System Components

### Chatbot service
The main FastAPI application provides:

- chat endpoints,
- conversation lifecycle endpoints,
- a simple UI,
- metrics exposure,
- optional streaming response handling.

It acts as the primary application layer and owns the user-facing conversational experience.

### Provider layer
The provider layer is responsible for selecting and invoking the configured model backend. It supports:

- OpenAI-compatible models when credentials are available,
- a local fallback provider for demo execution without credentials.

This keeps the rest of the stack independent from the specific model vendor.

### Logging SDK
The logging wrapper is attached around model calls. It captures:

- provider identity,
- model name,
- latency,
- prompt and completion token counts,
- request status,
- input and output previews,
- error strings and metadata.

It also applies redaction to common sensitive patterns before sending logs to the ingestion service.

### Ingestion service
The ingestion service validates payload structure and stores telemetry in SQLite. It acts as the observability boundary between the app and the storage layer.

### Database layer
SQLite stores:

- conversations,
- message history,
- inference logs,
- metadata for operational analysis.

This makes the project easy to run locally while still reflecting a realistic architecture pattern.

## 2. Request Flow

```mermaid
flowchart LR
    U[User] --> UI[Web UI]
    UI --> API[FastAPI Chatbot API]
    API --> DB[(SQLite)]
    API --> Provider[Provider Layer]
    Provider --> Model[LLM / OpenAI-compatible API]
    Provider --> Logger[Logging SDK]
    Logger --> Ingest[Ingestion Service]
    Ingest --> DB
```

### Typical sequence

1. The user submits a message through the web UI.
2. The API loads the active conversation context.
3. The provider layer invokes the selected model.
4. The response is returned to the user.
5. The logging SDK records timing, token usage, and metadata.
6. The ingestion service validates and stores the record.
7. The conversation and response are persisted in SQLite.

## 3. Logging Design

The logging strategy is intentionally lightweight and practical. It focuses on the telemetry most useful for debugging and evaluating a demo-grade LLM system:

- provider and model
- request latency
- token counts
- success or failure state
- request and response previews
- conversation/session association

The design favors easy instrumentation over deep enterprise observability. That fits the project goal: show a real workflow without over-engineering.

## 4. Data Model Design

### Conversation model
A conversation groups the user interaction into a logical thread. This is useful for:

- chat history retrieval,
- user session continuity,
- UI organization,
- future feature work like context windows or summarization.

### Message model
Each message is stored in order so the app can reconstruct the conversation and send relevant history to the model.

### Inference log model
This is the operational record. It preserves what happened for each request, which is critical when debugging latency spikes, provider failures, or anomalous model output.

## 5. Operational Tradeoffs

### Why SQLite?
SQLite keeps the project portable and easy to run without external dependencies. For a local implementation or assignment prototype, it is a strong choice.

Tradeoff:
- it is not a high-throughput production database.

### Why synchronous HTTP ingestion?
Using direct HTTP ingestion reduces complexity and keeps the application easy to inspect and run.

Tradeoff:
- it is less durable than a queue-backed system.

### Why local fallback mode?
Fallback mode ensures the project is still runnable when credentials are absent.

Tradeoff:
- it is less faithful than a real external model pipeline, but it keeps the demo usable.

## 6. Production Evolution

A next-step production architecture would likely add:

- PostgreSQL instead of SQLite,
- queue-based ingestion with Kafka or RabbitMQ,
- Redis for caching and rate limiting,
- metrics dashboards with alerting,
- distributed tracing,
- better security controls around sensitive payloads and keys.

This project intentionally keeps the baseline small and understandable, while still modeling the key concerns of a real LLM pipeline.

## 7. Reliability and Safety

The project includes a few practical safeguards:

- provider failures fall back to a safe local response,
- ingest errors do not block the main chat response,
- sensitive patterns such as emails, phone numbers, and token-like strings are redacted,
- DB writes are normalized and simple to inspect.

These choices help maintain a reliable developer experience without inflating the complexity of the system.

## 8. Summary

This architecture demonstrates a realistic but lightweight LLM application pattern:

- user input enters through an app layer,
- the model layer is abstracted behind a provider interface,
- observable telemetry is emitted and stored,
- conversation state and inference records are persisted,
- the entire system remains simple enough to run and explain in a project submission.
