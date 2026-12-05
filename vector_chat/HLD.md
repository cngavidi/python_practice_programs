# Vector Chat — High-Level Design

**Status:** As-implemented design with production recommendations  
**Scope:** `vector_chat` application  
**Last reviewed:** 2026-12-05

## 1. Purpose

`vector_chat` is a Flask-based hospital scheduling assistant. It accepts chat requests, resolves the supplied user against locally configured hospital data, retrieves relevant hospital knowledge and permitted appointment context, and uses OpenAI chat completions to produce a structured response. Model-requested operations are mediated by application tools; knowledge, chat history, and appointment records are persisted through Pinecone.

This document describes the current implementation and highlights gaps that should be resolved before treating the service as a production system. It is not a deployment runbook or a detailed API specification.

## 2. Scope and design goals

### In scope

- Chat API and browser UI integration.
- OpenAI chat and embedding integrations.
- Pinecone index, namespaces, chunking, and stored record categories.
- Hospital knowledge loading, appointment tools, and chat-history handling.
- Current security, reliability, and scaling constraints.

### Design goals

- Answer hospital-service and scheduling questions using configured reference data.
- Keep retrieval and tool execution behind application services rather than exposing storage directly to the model.
- Bound request, response, and tool input sizes.
- Limit appointment context by the configured user's role and require explicit intent for mutations.
- Re-index source knowledge consistently, using stable record IDs and bounded batches.

### Out of scope

- Clinical diagnosis or treatment advice.
- Identity-provider integration, a production database schema, and infrastructure-as-code; these are not currently implemented in this application.

## 3. System context and architecture

```mermaid
flowchart LR
    Client[Browser UI or API client] -->|HTTP / JSON| Flask[Flask application]
    Flask --> Chat[ChatService]
    Config[JSON configuration and hospital_data.json] --> Manager[ConfigManager]
    Manager --> Chat
    Chat -->|chat completion and tool requests| OpenAI[OpenAI API]
    Chat -->|candidate answer and authorized evidence for review| OpenAI
    Chat -->|redacted review events| Collector[OpenTelemetry Collector]
    Chat -->|embeddings, retrieval, history, appointments| Vector[VectorStoreService]
    Chat --> Tools[ToolExecutor]
    Tools -->|search, book, cancel| Vector
    Manager --> Vector
    Vector -->|embedding requests| OpenAI
    Vector --> Pinecone[(Pinecone index)]
    Flask -->|OTLP traces and logs| Collector
    Flask -->|GET /metrics| Prometheus[Prometheus]
    Collector --> Tempo[(Tempo traces)]
    Collector --> Loki[(Loki logs)]
    Prometheus --> Grafana[Grafana]
    Tempo --> Grafana
    Loki --> Grafana
```

The application is a Python/Flask service. `app.py` creates the Flask app and a `ChatService`; the browser UI in `ui/vector_chat.js` posts chat requests to `/chat`. `ChatService` coordinates configuration, the OpenAI client, the vector store, and tool calls. `VectorStoreService` is the Pinecone adapter and owns embedding, chunking, indexing, search, and persistence operations. `ToolExecutor` validates and performs supported search and appointment operations.

## 4. Components and responsibilities

| Component | Responsibility | Main implementation |
| --- | --- | --- |
| Flask/API | HTTP endpoints, JSON decoding, request-body size limit, HTTP status mapping, CORS | `app.py` |
| Chat orchestration and response guardrails | Request validation, authorized context, model/tool calls, schema validation, evidence review, one safe retry, response persistence | `services/chat_service.py` |
| Tool execution | Search filtering; booking constraints and duplicate checks; cancellation authorization | `services/tool_executor.py` |
| Vector persistence | Pinecone initialization, embedding batches, chunk creation, upsert/search, record reads and mutations | `services/vector_store_service.py` |
| Configuration | Loads app settings and JSON data/configuration; caches loaded values | `utils/config_manager.py`, `utils/read_config.py`, `config/` |
| Browser client | Collects a user name and prompt, calls `/chat`, renders the response | `ui/agentic_chat.html`, `ui/vector_chat.js` |
| Index initializer | Loads `hospital_data.json` and indexes it into Pinecone | `utils/initialize_data.py` |
| Observability | JSON logs, Flask traces, low-cardinality request metrics, local Grafana backends and provisioning | `observability.py`, `observability/` |

## 5. Request and interaction flows

### 5.1 Chat request

```mermaid
sequenceDiagram
    actor Client
    participant API as Flask API
    participant Chat as ChatService
    participant Vector as VectorStoreService
    participant OpenAI as OpenAI API
    participant Tools as ToolExecutor
    participant Logs as JSON and OTLP logs

    Client->>API: POST /chat (user, prompt, parameters)
    API->>API: Parse JSON and enforce request size
    API->>Chat: process_chat(request)
    Chat->>Chat: Validate request and resolve configured user/role
    alt Invalid request or unresolved/inactive user
        Chat-->>API: Error and HTTP status
        API-->>Client: Error response
    else Valid request
        Chat->>Vector: Save user message
        Chat->>Vector: Read recent history and appointments
        Chat->>Vector: Search hospital knowledge
        Vector->>OpenAI: Create query embedding
        OpenAI-->>Vector: Embedding
        Vector-->>Chat: Relevant context
        Chat->>OpenAI: Chat completion with prompt and context
        OpenAI-->>Chat: Assistant response or tool calls
        loop Up to 2 tool turns, when requested
            Chat->>Chat: Validate tool call and arguments
            Chat->>Tools: Execute approved tool
            Tools->>Vector: Search, book, or cancel
            Vector-->>Tools: Tool result
            Tools-->>Chat: Tool result
            Chat->>OpenAI: Continue completion with tool result
            OpenAI-->>Chat: Assistant response or tool calls
        end
        loop At most one response retry
            Chat->>Chat: Check for empty output and validate response JSON
            alt Candidate has valid schema and non-empty answer
                Chat->>OpenAI: Review claims against retrieved evidence and tool outcomes
                OpenAI-->>Chat: Grounding verdict, conflicts, unsupported claims, promises
            else Empty or invalid candidate
                Chat->>Chat: Record empty-response or schema finding
            end
            alt Candidate is empty, invalid, or flagged
                Chat->>Logs: Emit redacted review event with hashes and issue types
                alt Retry is available
                    Note over Chat: Retry includes original request, candidate, and conflicts; tools are disabled
                    Chat->>OpenAI: Generate one corrected response
                    OpenAI-->>Chat: Corrected candidate
                    Chat->>Chat: Validate and review corrected candidate
                    opt Corrected candidate remains empty or flagged
                        Chat->>Logs: Emit redacted review event
                        Chat->>Chat: Select safe fallback response
                    end
                else Retry already used or unavailable
                    Chat->>Chat: Select safe fallback response
                end
            else Candidate accepted
                Chat->>Chat: Continue with verified response
            end
        end
        Chat->>Vector: Save assistant response
        Chat-->>API: Response payload and HTTP status
        API-->>Client: JSON response
    end
```

1. The client sends `POST /chat` with JSON containing `user` and `prompt`, and optionally generation parameters. The API rejects invalid JSON and enforces a configured maximum request size.
2. `ChatService` validates field types and lengths, checks generation bounds, and resolves `user` as a configured active username or display name. The supplied value is an identifier, not proof of identity.
3. The user message is written to the `chat_history` namespace. The service reads recent messages and appointment records, filters appointment context by the configured role, and searches `hospital_knowledge` for relevant references.
4. The service sends a system instruction, prior history as user/assistant messages, the current request, and the authorized context to the OpenAI chat-completions API.
5. If the model requests a tool, the service validates the call and applies per-turn call/argument limits. `ToolExecutor` handles knowledge search, booking, or cancellation. Mutating tools require explicit intent; booking also enforces configured doctor availability, date/time rules, break periods, and duplicate-slot checks.
6. `ChatService` validates the response schema and reviews factual claims against retrieved hospital references, caller-authorized appointments, and actual tool results. The review also checks unsupported completed-action claims and future promises; a model judge supplements deterministic booking/cancellation checks, but is not a formal proof of truth.
7. Empty, invalid, contradictory, unsupported, or overpromising answers are logged as structured review events and get at most one corrective generation. The retry receives the original request, prior candidate, and findings, with tools disabled to prevent duplicate mutations. If the retry is still empty or flagged, the service returns a static safe fallback instead of the candidate.
8. Only a candidate that passes the configured checks, or the safe fallback, is saved as the assistant message and returned as the existing `data.result` JSON payload.

The public success payload currently follows `data.result`, with `text`, `appointment`, and `sources` fields. Errors are returned as an `error` object with an appropriate HTTP status where handled.

### 5.2 Hospital-data indexing and refresh

At service initialization, `ChatService` loads hospital data through `ConfigManager` and calls `VectorStoreService.index_hospital_data`. The initializer script can also explicitly load and index the same JSON source. The refresh endpoint repeats the service load/index operation and responds with a success flag; it does not return the hospital data. However, `ConfigManager` caches `hospital_data.json`, and the refresh flow does not invalidate that cache, so it should not be assumed to read edits made to the file after startup.

Indexing derives records for users, doctors, validation/process/formatting rules, the reference response, and hospital information. Stable IDs are used where entity identity is available; records previously indexed from these categories but absent from the source snapshot are deleted in batches.

## 6. Data and vector-store design

### 6.1 Pinecone layout

One Pinecone index is configured by `PINECONE_INDEX_NAME` (default `vector-chat`) with cosine similarity. Its configured embedding dimension defaults to `1536` and is checked against the existing index during service initialization. The vector service creates the index if it is missing.

The index is divided into namespaces:

| Namespace | Stored records | Read/write behavior |
| --- | --- | --- |
| `hospital_knowledge` | User/doctor reference records, hospital rules, response reference, hospital information | Rebuilt/upserted from configured hospital data; semantic search used for context |
| `chat_history` | User and assistant messages with role, identity, timestamp, content, and message ID metadata | Appended during chat; fetched and sorted to construct recent conversation history |
| `appointments` | Appointment details, status, and lifecycle metadata | Created and updated by tool operations; enumerated for authorization and slot checks |

Pinecone metadata contains both searchable text and structured fields. User and appointment entities are intended to be represented by one vector each. Other long text is tokenized with a default maximum chunk size of 400 tokens and 40-token overlap; user and appointment records are rejected if they exceed the configured single-chunk limit. Embedding and vector writes are batched.

Embeddings use the configured OpenAI embedding model, defaulting to `text-embedding-3-small`. Queries are embedded using the same model before Pinecone similarity search. Changing the embedding model or dimension requires a compatible Pinecone index and a planned re-embedding/re-indexing operation.

### 6.2 Source of truth

The current source for hospital reference data is `config/hospital_data.json`. Pinecone currently stores the operational appointment records and chat history as well as searchable reference vectors. There is no transactional relational store in the active vector-service path. The SQL statements present in `config/config.ini` are configuration text and do not establish a SQL-backed runtime in this application.

## 7. API surface

| Method and path | Purpose | Notes |
| --- | --- | --- |
| `POST /chat` | Validate a chat request, run orchestration, return structured JSON | Main application endpoint |
| `GET /` | Return a basic service health response | Does not establish downstream OpenAI/Pinecone readiness |
| `GET /metrics` | Expose HTTP counters and latency histograms for Prometheus | Labels use method, route template, and status; metrics requests are excluded |
| `POST /refresh-hospital-data` | Re-index the hospital data currently provided by `ConfigManager` | Does not invalidate the JSON cache; no authentication/authorization is implemented |

`config/api_config.json` also names a `/cancel-appointment` endpoint, but `app.py` does not register that route. Cancellation is currently available through the chat tool path, not through a standalone HTTP endpoint.

## 8. Configuration and external dependencies

- OpenAI chat credentials are loaded through `utils/read_config.py` from `config/config.ini`; `OPENAI_MODEL` defaults to `gpt-5.4` and `OPENAI_EMBEDDING_MODEL` defaults to `text-embedding-3-small`.
- Pinecone credentials and index settings are loaded from environment variables: `PINECONE_API_KEY`, `PINECONE_INDEX_NAME`, `PINECONE_CLOUD`, `PINECONE_REGION`, and `PINECONE_DIMENSION`.
- Chunk size/overlap are configurable with `VECTOR_CHUNK_SIZE` and `VECTOR_CHUNK_OVERLAP`.
- API limits and defaults are in `config/api_config.json`; system instructions and tool schemas are in `config/messages.json` and `config/tool_definitions.json`.
- JSON logs include trace/span correlation and are exported with OTLP when `OTEL_EXPORTER_OTLP_ENDPOINT` is configured; Flask traces use the same Collector.
- Prometheus request metrics are exposed at `/metrics` (`PROMETHEUS_METRICS_PATH` can override the path). The local stack and Grafana provisioning are in `observability/`.
- Runtime availability depends on the Flask process, valid OpenAI credentials/service, Pinecone credentials/service, and compatible index dimensions.

## 9. Security, privacy, and reliability considerations

### Current controls

- JSON/type/length validation and a configured maximum request-body size.
- User resolution against configured active users; role-aware appointment context filtering.
- Retrieved knowledge is restricted to selected record types, and history/retrieved text is treated as untrusted context.
- Tool arguments, output structure, tool-call count, and mutation intent are bounded or validated.
- Response content is schema-checked and reviewed against retrieved evidence and successful tool outcomes; false appointment completion claims and unsupported future commitments are flagged, with one tools-disabled retry before a safe fallback. The optional `guardrails.response_review_model` setting selects the judge model; otherwise it uses the configured chat model.
- Review logs include request/response hashes, issue categories, and counts by default. Raw request, answer, and conflict text is omitted unless `guardrails.include_review_content_in_logs` is explicitly enabled.
- Booking checks availability and serializes check-and-create within one process.

### Known limitations and recommended actions

1. **Authentication and authorization:** A caller can submit a known username/display name. Resolving it in the local data file does not authenticate the caller. Bind identity and role to a verified principal (for example, an authenticated gateway/token) and authorize every read/write server-side before production use.
2. **Appointment consistency:** The booking lock is process-local, and appointments are stored in a vector database. Multiple service instances can race, and Pinecone does not provide the relational transaction/unique-slot semantics required for robust scheduling. Use a transactional database as the appointment source of truth, enforce a unique doctor/date/time constraint, and use Pinecone only for semantic knowledge retrieval.
3. **Credential management:** A credential is currently present in `config/config.ini`. Rotate any credential committed or shared in source, remove it from tracked configuration, and load secrets from a managed secret store or deployment environment.
4. **Sensitive data in vectors:** User contact details and appointment/patient fields may be included in embedded text or Pinecone metadata. Minimize indexed personal data, define retention/deletion rules, restrict Pinecone access, and assess encryption, residency, and applicable healthcare privacy requirements.
5. **Endpoint protection and CORS:** The refresh endpoint has no authorization check, and CORS is enabled without an explicit origin allowlist. Restrict refresh to administrators and configure allowed origins; apply authentication, rate limiting, and transport security at the service boundary.
6. **Operational resilience:** The health route reports process health rather than downstream readiness. JSON stdout logs, OTLP traces/log forwarding, and Prometheus HTTP request latency/status metrics are implemented; the Compose stack is local-development only. The LLM-as-judge review is probabilistic and adds latency/cost; it can miss or overflag claims and must not replace domain rules, source-quality controls, or human review for high-impact decisions. Add dependency-aware readiness checks, bounded timeouts/retries, domain/dependency metrics, alerting, and production-grade backend security/retention. Keep raw review content disabled unless the log sink has suitable access control and retention, and review automatically captured span attributes before production use.
7. **Refresh semantics:** `ConfigManager` caches `hospital_data.json`, but the refresh route does not clear that cache. Add explicit cache invalidation/reload if operators need file changes to take effect without restarting the process.
8. **Index lifecycle:** Startup can create an index and requires correct embedding dimensions. Manage production index creation/migration explicitly, version the embedding/chunk configuration, and plan re-indexing when these values change.

## 10. Deployment view and scaling

The application currently starts a Flask server on port `5001` when run directly. `observability/docker-compose.yml` runs only the local telemetry backends; the Flask application is started separately and exposes `/metrics` for Prometheus. No application container, load-balancer, or production WSGI deployment definition is included in this project area. A production deployment should use a production WSGI server behind TLS termination and an authenticated API gateway, inject secrets at runtime, and separate liveness from readiness checks.

The Flask service can be replicated for stateless chat orchestration only after transactional appointment state and identity management move to shared, correctly coordinated services. Pinecone and OpenAI are external managed dependencies; monitor their latency, failures, usage, and costs independently.

## 11. Key design decisions

- Use one Pinecone index with namespace separation for knowledge, chat history, and appointments.
- Use OpenAI embeddings and model-driven tool selection, while keeping mutation validation and persistence in server-side Python.
- Use token-aware chunks (400-token default, 40-token overlap) for long searchable content and one record per user/appointment entity.
- Keep the implementation simple for the current sample/application scope; production scheduling requires stronger identity and transactional storage than this design currently provides.