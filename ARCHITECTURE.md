# Sentinel AI: Architecture

**Status:** Accepted. The incident API (Phase 1), the demo company (Phase 2), and login, `ops-control`, evidence from metrics, logs and runbooks, the worker that stores it, the diagnosis, and approved repairs with measured results (Phase 3, steps 1 to 5) are built. [PROGRESS.md](PROGRESS.md) has the current state.
**Last updated:** 28 December 2026
**Companion document:** [PROJECT_PLAN.md](PROJECT_PLAN.md) covers scope, schedule and costs.

## 1. Design principles

1. **The model proposes, the backend decides.** Model output is untrusted input. It is validated before it affects anything.
2. **Use a model only where judgement is needed.** Queries, arithmetic, permissions and verification are ordinary code.
3. **Every claim points to stored evidence.** A diagnosis without citations is treated as a failure.
4. **The investigator never sees the answer.** Scenario definitions live outside everything the AI can reach.
5. **Live and recorded evidence are interchangeable.** The same workflow runs against real containers or a saved recording.

## 2. System overview

One backend codebase runs as two processes: a web API and a background worker. This is a modular monolith. The demonstration company is a separate set of containers on its own network.

```mermaid
flowchart LR
    operator([Operator]) --> web[Web page, served by nginx]
    web -->|passes /api on| api

    subgraph platform[Sentinel platform]
        api[FastAPI app]
        worker[Background worker]
        db[(PostgreSQL and pgvector)]
        api --> db
        worker --> db
    end

    subgraph models[Model providers]
        ollama[Ollama on host GPU]
        cloud[Cloud provider]
    end

    worker --> ollama
    worker -.->|only when enabled| cloud

    subgraph demo[Demo company]
        traffic[traffic] --> papi
        papi --> pdb[(parcels-db)]
        papi --> redis[(Redis)]
        papi --> lookup[address-lookup, another company]
        redis --> notifier[notifier-worker]
        control[ops-control]
        faults[fault-injector]
    end

    subgraph telemetry[Telemetry]
        prom[Prometheus]
        loki[Loki]
    end

    papi -.-> prom
    notifier -.-> prom
    papi -.-> loki
    notifier -.-> loki
    worker -->|read only| prom
    worker -->|read only| loki
    worker -->|approved actions only| control
    control --> redis
```

The demo company is a fictional parcel service, "Kookaburra Parcels". Customers book parcels through the API, which queues notification messages for a worker to send.

**No component has access to the Docker daemon.** `ops-control` offers a few fixed endpoints, such as resuming the worker. To restart a service, it asks the service to exit and Docker's restart policy brings it back. `fault-injector` is separate and has different credentials, so the path that repairs things cannot break them.

**The web page** is built into static files, and nginx passes `/api` on. Everything has one address, so the login cookie is first-party and the API needs no permission for other websites. The page asks for news every two seconds while Sentinel works and every 15 seconds otherwise. It decides nothing: the API checks every request again.

**Not built.** `parcels-web`, because no fault needs it. `traffic` calls the API directly. The simulation lab page was cut, as the plan allows, so nothing that people can reach can start a fault.

**Keeping the answer hidden.** Sentinel's worker joins `kookaburra-telemetry`, which holds Prometheus and Loki. It also joins `kookaburra-control`, which holds only `ops-control`. It joins no others, and the API joins neither. The fault injector is not scraped, its logs are not collected, and it accepts commands only from inside its own container. It publishes no port, because Docker Desktop lets any container reach published ports through `host.docker.internal`.

**Another company's service.** `address-lookup` stands for a supplier. Bookings depend on it, and nothing about it is collected, because nobody can read a supplier's logs. The investigator sees only how long the bookings API waited for it.

**Carrying out repairs.** `ops-control` has one route for each of its three actions. It needs a secret token. Its Redis user can delete the pause flag and the deployed settings, and leave or withdraw a request for a restart. A fault in its code therefore cannot pause the worker, deploy a setting, read a message or empty the queue. It reports what it did and never that a problem is solved. Only Sentinel's worker has the token. The API has neither the token nor a route to the service, so it cannot call it. It does write the approvals that the worker acts on, so somebody who had taken over the API could approve a repair from the list. They could not do anything that is not on it.

**Collecting logs.** Services write JSON logs to a shared volume, which Alloy mounts read-only. Reading container output directly would need the Docker socket.

## 3. Investigation workflow

```mermaid
sequenceDiagram
    actor Op as Operator
    participant API as FastAPI
    participant DB as PostgreSQL
    participant W as Worker
    participant T as Prometheus, Loki, runbooks
    participant M as Model
    participant C as ops-control

    Op->>API: Report delayed notifications
    API->>DB: Create incident and queue job
    W->>M: Classify and plan evidence
    W->>T: Collect metrics, logs, runbooks
    W->>DB: Store evidence
    W->>M: Rank causes, citing evidence
    opt Evidence is insufficient, at most 2 rounds
        W->>T: Collect requested evidence
        W->>M: Rank again
    end
    W->>W: Check citations and allowlist
    W->>DB: Store diagnosis and proposed action
    API-->>Op: Live progress
    Op->>API: Approve this exact action
    API->>DB: Record approval and queue execution
    W->>DB: Recheck approval, hash and expiry
    W->>C: Resume worker
    W->>T: Measure queue depth over time
    W->>DB: Record verification
    Op->>API: Read the written report
```

**Built so far** is the shortest path through this diagram: collect everything in the catalogue, save it, ask the model once, check the answer. If there is a permitted repair for the cause, it waits for approval. The written report is made from the stored records whenever someone reads it. The model does not classify, plan or ask for more evidence yet, so LangGraph is not used. It arrives if a second round of evidence proves worthwhile.

**Limits.** These starting values will be tuned from measurements. Before each question, the most that it could use is added to what has been used. If that is past a limit, the question is not asked, the investigation ends as `limit_reached` and a person takes over. Three refused answers end it as `answer_refused`, also with a person. The limits on tool calls and extra rounds wait until the model can ask for more evidence, and the limit on model calls is 3 until then.

| Limit | Starting value |
|---|---|
| Total time | 180 seconds |
| Tool calls | 15 |
| Model calls | 10 |
| Extra evidence rounds | 2 |
| Retries per model call | 2 |
| Total tokens | 60,000 |
| Estimated cost | US$0.25 |

**Collecting evidence is ordinary code.** The model will choose metrics and services by name from a fixed catalogue and never write a query. The last minute of each metric is compared with an hour that ended ten minutes ago. Logs are counted by kind inside Loki, with a few examples of each. Missing data is reported as missing and never as zero. A fault older than about 25 minutes begins to look usual, which is a known weakness of comparing with the recent past.

**Escalation is decided by rules, not by the model's stated confidence**, which is unreliable. The workflow escalates when the leading cause is `unknown`, when it lacks support from at least two independent sources (for example, a metric and a log), or when no permitted action applies.

As built, the leading cause must cite a metric that is unusual now and a log line. This is stricter than two sources, because a log line can be left over from a fault that has been repaired. It is still not enough: in a live test, one metric that was slow to settle and some old log lines were accepted while no fault was active. Runbooks never count. The outcome `supported` means that this rule was met. **It does not mean that the diagnosis is right**, and [PROGRESS.md](PROGRESS.md) records cases where it was not.

**Citation checking is ordinary code.** Each cited label must exist in this investigation, including any that an explanation mentions. The model is not asked for quotations, because each piece of evidence is only a few lines long. A refused answer is explained to the model, which may try twice more. A second or third suggestion that repeats a cause or has nothing in support is dropped, and the rest of the answer is kept. Invented evidence anywhere, or a leading cause without support, still refuses the whole answer. This catches invented evidence. It does not catch real evidence that is misinterpreted, which evaluation has to measure.

## 4. Which components need AI?

The brief lists nine possible agents. None needs to be an autonomous agent.

| Component | Implementation | Uses a model? |
|---|---|---|
| Orchestrator | Plain Python for now, LangGraph if the model can ask for more evidence | No |
| Classification | One structured call: category, service, severity suggestion | Yes |
| Log analysis | Query, group similar lines, count, keep examples | No |
| Metrics analysis | Query, compare with a baseline period, flag deviations | No |
| Knowledge retrieval | Search service | Embeddings only |
| Root cause analysis | Structured call that ranks causes from a fixed list with citations | Yes, the central step |
| Remediation planning | A fixed table from cause to action. The model was to choose, but it has already chosen the cause. | No |
| Verification | Measured conditions for each action | **Never** |
| Report | Template filled from stored records. A short summary by a model was planned and left out, because nothing could check it. | No |

Causes come from a list of about 20, far more than the faults that exist, plus `unknown`. This lets code score accuracy exactly. It also makes the task easier than open-ended diagnosis, which must be stated with the results.

A multi-agent version can be tested later as an experiment. It would need to beat this workflow on the same cases to be adopted.

## 5. Incident states

```mermaid
stateDiagram-v2
    [*] --> Open
    Open --> Investigating
    Open --> Escalated
    Open --> Closed: duplicate or invalid
    Investigating --> AwaitingApproval: action proposed
    Investigating --> Resolved: human confirms no action needed
    Investigating --> Escalated: inconclusive
    AwaitingApproval --> Remediating: approved
    AwaitingApproval --> Investigating: rejected or expired
    AwaitingApproval --> Escalated
    Remediating --> Verifying: action completed
    Remediating --> Escalated: action failed
    Verifying --> Resolved: checks passed
    Verifying --> Escalated: checks failed
    Escalated --> Investigating
    Escalated --> Resolved: human resolves
    Resolved --> Closed
    Resolved --> Investigating: reopened
    Closed --> [*]
```

Transitions are defined in one table in code and enforced by the incident service. The table also names who may make each move. Steps that depend on an approval or a measurement, such as Awaiting Approval to Remediating, are reserved for the system, so an API client cannot skip them. Each change also checks a version number, so two people acting at once cannot overwrite each other.

## 6. Remediation and approval

An action moves through four separate records: **recommended, approved, executed, verified**. None implies the next.

1. The backend looks up the action for the cause. The model never names one.
2. The backend stores the request with an expiry time, 15 minutes later. A SHA-256 hash of the request, incident, action, target, parameters and expiry is calculated each time it is read.
3. The approver sees exactly those values and sends the hash back. The approval records it.
4. Before executing, the worker recalculates the hash and checks the approval, expiry, the approver's role, the catalogue and the incident's status. A request can have only one execution.
5. Verification reads Prometheus directly. It does not trust the action's own success message. It needs four good readings in a row, and gives up after four minutes. It ignores the first 30 seconds after resuming the worker and the first 75 after a change to the API, because the rates that it reads look back that far.
6. A repair that changed nothing is not verified, because it cannot be the reason for an improvement. The incident is escalated. A restart counts only once the API has taken the request.
7. `roll_back_configuration` has no parameters. It removes whatever settings are deployed at that moment, also if they were deployed after the approval. The approver is told that every deployed setting is undone.

An execution ends as `done`, `failed` (certainly not carried out), `unknown` (nobody can tell) or `refused` (the approval no longer held). Only `done` is verified, and none is repeated automatically. One person may start an investigation and also approve its repair. A rule that requires two people is left as an exercise.

| Permitted action | Verified by |
|---|---|
| `resume_worker` | Queue length falling or short in four readings in a row, and emails sent in each |
| `restart_api` | Parcels are booked, almost no request fails and answers take less than a second, in four readings in a row |
| `roll_back_configuration` | The same three |
| `quarantine_message` | **Not built.** Worker stays up and the queue drains |

## 7. Technology stack

Versions were read from the package registries on 26 December 2026. Exact versions will be pinned in lock files when each is installed.

### Needed for v1

| Technology | Purpose here | Alternatives | Why this one | Limits and scaling | From |
|---|---|---|---|---|---|
| **Python 3.13** | Backend language | 3.14, 3.15 | Newest version every planned library declares support for | Upgrade when LangGraph lists 3.14 | Phase 1 |
| **uv** 0.14 | Python versions, packages, lock file | Poetry, pip-tools | Fast, already installed, handles all three | Young tool, but uses standard `pyproject.toml` | Phase 1 |
| **FastAPI** 0.168 | HTTP API, validation, API docs | Django, Litestar | Typed, common in AI roles, small | No built-in admin or login. Scales by adding processes. | Phase 1 |
| **SQLAlchemy** 2.1, **Alembic** 1.20 | Database access and migrations | SQLModel, raw SQL | Mature, with full control of transactions | Learning curve. Used synchronously for simplicity. | Phase 1 |
| **PostgreSQL 18** | All platform data | MySQL, SQLite | Relational data, JSON, text search and queueing in one place, with room for vectors | 19.0 is brand new, so stay on 18. Scales with larger instances and read replicas. | Phase 1 |
| **A PostgreSQL table** | Background jobs | Procrastinate, Celery, ARQ | The job and the incident are saved together or not at all, and nothing more has to run. Procrastinate was planned, and one table with `SKIP LOCKED` turned out to be enough. | The worker asks for work every two seconds. Suits a few jobs a minute. | Phase 3 |
| **Prometheus** | Metrics store and queries | InfluxDB, CloudWatch | Industry standard, realistic for operations work | Single node | Phase 2 |
| **Loki and Alloy** | Log store and collection | OpenSearch, files | Light, with label-based queries. Alloy replaces Promtail, which reached end of life in March 2026. | Weak at full-text search over huge volumes | Phase 2 |
| **LangGraph** 1.3 | Runs the investigation steps | Plain Python, Temporal, Pydantic AI | See below | Fast-changing API | Only if the model can ask for more evidence |
| **Ollama** | Local model server | llama.cpp, vLLM, LM Studio | Simple on Windows and Mac, supports schema-constrained output | One user at a time in practice. vLLM is better for concurrency. | Phase 3 |
| **pgvector** 1.0 | Vector search | Qdrant, Chroma | No second database to keep in step | Standard vectors index up to 2,000 dimensions. Consider Qdrant at millions of chunks. | Measured in Phase 4 and not used |
| **React** 19, **Vite** 8, **TypeScript**, **Tailwind** 4, **TanStack Query** 5 | Web interface | Next.js, Vue | See below | No server rendering. No component library and no charts: six small components were enough. | Phase 6 |
| **Pytest, Ruff, Pyright, Vitest, Playwright, GitHub Actions** | Tests and quality checks | mypy, Jest, Cypress | Standard and fast | | Phase 1, 6 |

### Two choices that need explaining

**LangGraph, later or not at all.** The investigation makes one model call, so it is plain Python. LangGraph was the original choice because it makes the branching and the evidence loop explicit, streams progress, and is widely used by employers. Those reasons apply once the model can ask for more evidence. Each step is an ordinary function, so it can be added then, and the graph would end at the recommendation. Approval and execution live in the database and backend. LangGraph can pause for human input, but relying on that would keep a security control inside the AI framework and create a second record of approval state.

**Vite in place of Next.js.** Next.js is most useful for public pages that need server rendering or search indexing. This is a private dashboard with its own Python API. Next.js would add a Node server to run, secure and pay for. Vite produces static files. If Next.js experience is a specific goal for job applications, that is a fair reason to choose it, at the cost of some complexity.

### Deferred

| Technology | Introduced when |
|---|---|
| Scikit-learn, MLflow | Phase 7, when there are experiments to compare |
| PyTorch, Sentence Transformers | Reranking experiments. Kept out of the API image because of its size. |
| Terraform, AWS | Phase 10 |
| Grafana | When humans need dashboards beyond the application |
| OpenTelemetry | When requests cross enough services to need tracing |
| Redis (platform) | If caching or rate limits must be shared between API processes |

### Local models

About 14 GiB of VRAM is realistically free. The model's weights and its KV cache must both fit. The cache grows with context length:

`bytes = 2 x layers x KV heads x head dimension x context tokens x bytes per value`

| Candidate | Download | Fit | Licence |
|---|---|---|---|
| `qwen3.5:9b` | 6.6 GB | Comfortable, with room for long context | Apache 2.0 |
| `gemma4:12b` | 8.0 GB | Comfortable | Apache 2.0 |
| `ministral-3:14b` | 9.1 GB | Fits. About 12 GB in use with 16,384 tokens of context, measured. | Apache 2.0 |
| `gpt-oss:20b` | 14 GB | Very tight. Close GPU-using desktop apps first. | Apache 2.0 |
| `qwen3.8:27b` | 18 GB | Does not fit | |
| `qwen4:35b-a3b` | 37 GB | Does not fit | Apache 2.0 |

Development uses `ministral-3:14b`, chosen by the developer. `qwen3.5:9b` would leave more room for context. No other model has been scored on the evaluation cases. Published rankings disagree and do not measure this task.

### Model interface

Providers implement one small interface: ask once, with instructions, a question and a schema, and return text with token counts. The caller validates it, so that the cost of a refused answer is counted too. The adapter for Ollama uses its own API, because the OpenAI-compatible one cannot set the context size and the default on this card is only 4,096 tokens. A scripted stand-in serves tests. The adapter for Anthropic uses its official library, without automatic retries, because a retry could pass the time limit and would not be counted.

Each provider is marked local or external. **External providers are refused unless explicitly enabled**: a second switch, a key and a model with a known price are all needed. Text passes through redaction inside the provider before it leaves the machine. Redaction finds passwords, keys, email addresses and phone numbers by their shape. It cannot find names. This provider has been tested only with a stand-in, never with a real key.

## 8. Retrieval

1. Markdown runbooks are split by heading, with title, service and version kept as metadata. Changed text needs a new version, and old versions are kept but never searched.
2. The search words are the incident report and the headline of each unusual metric or log line. With the report alone, the three runbooks needed in testing came 10th, 6th and 4th of 11, because customers and engineers use different words.
3. PostgreSQL full-text search ranks the sections.
4. The top results become evidence, with document version and section recorded.

**Vector search was planned and measured, and it is not used.** On 42 questions, keyword search had the needed runbook in the first three for 26, vector search for 31 and both together for 29. The rule written beforehand asked for six more and no lost incidents. Vector search was much better for questions in other words and much worse for incidents, which is what Sentinel searches for. [The comparison](evals/retrieval/README.md) explains it. So no embedding is stored. The database image still contains pgvector, and nothing uses it.

PostgreSQL's text ranking is not BM25. A BM25 implementation and reranking are possible experiments, and neither is assumed to help.

## 9. Database

Tables arrive with the phase that needs them. Phase 1 creates `services`, `incidents` and `incident_events`. Phase 3 adds `users`, `user_sessions` and `audit_log` first.

```mermaid
erDiagram
    USERS ||--o{ INCIDENTS : reports
    USERS ||--o{ USER_SESSIONS : signs_in
    USERS |o--o{ INCIDENT_EVENTS : makes
    SERVICES ||--o{ INCIDENTS : affects
    INCIDENTS ||--o{ INCIDENT_EVENTS : records
    INCIDENTS ||--o{ INVESTIGATIONS : has
    INVESTIGATIONS ||--o{ INVESTIGATION_STEPS : contains
    INVESTIGATION_STEPS ||--o{ TOOL_CALLS : makes
    INVESTIGATIONS ||--o{ MODEL_CALLS : makes
    TOOL_CALLS ||--o{ EVIDENCE : yields
    INVESTIGATIONS ||--o{ HYPOTHESES : ranks
    HYPOTHESES ||--o{ HYPOTHESIS_EVIDENCE : cites
    EVIDENCE ||--o{ HYPOTHESIS_EVIDENCE : supports
    INVESTIGATIONS ||--o{ REMEDIATION_REQUESTS : proposes
    REMEDIATION_REQUESTS ||--o| APPROVALS : receives
    USERS ||--o{ APPROVALS : decides
    REMEDIATION_REQUESTS ||--o| REMEDIATION_EXECUTIONS : runs
    REMEDIATION_EXECUTIONS ||--o{ VERIFICATIONS : checked_by
    KNOWLEDGE_DOCUMENTS ||--o{ DOCUMENT_CHUNKS : splits_into
    DOCUMENT_CHUNKS |o--o{ EVIDENCE : quoted_in
    USERS |o--o{ AUDIT_LOG : performs

    USERS {
        uuid id PK
        text email UK
        text name
        text password_hash
        text role
    }
    USER_SESSIONS {
        text token_hash PK
        uuid user_id FK
        timestamptz expires_at
    }
    SERVICES {
        uuid id PK
        text slug UK
        text name
    }
    INCIDENTS {
        uuid id PK
        bigint number UK
        text title
        text severity
        text status
        uuid service_id FK
        uuid reported_by FK
        int version
        timestamptz opened_at
    }
    INCIDENT_EVENTS {
        bigint id PK
        uuid incident_id FK
        text event_type
        text actor
        uuid user_id FK
        jsonb payload
        timestamptz created_at
    }
    INVESTIGATIONS {
        uuid id PK
        uuid incident_id FK
        uuid requested_by FK
        text status
        text end_reason
        text detail
        text outcome
        timestamptz started_at
        timestamptz finished_at
    }
    INVESTIGATION_STEPS {
        uuid id PK
        uuid investigation_id FK
        int sequence
        text stage
        text status
        text summary
    }
    TOOL_CALLS {
        uuid id PK
        uuid step_id FK
        text tool
        jsonb arguments
        text status
        int duration_ms
    }
    MODEL_CALLS {
        uuid id PK
        uuid investigation_id FK
        text model
        int prompt_version
        int input_tokens
        int output_tokens
        int milliseconds
        numeric cost_usd
        text refused
    }
    EVIDENCE {
        uuid id PK
        uuid investigation_id FK
        uuid tool_call_id FK
        uuid chunk_id FK
        int number
        text kind
        text source_ref
        text content
        boolean unusual
    }
    HYPOTHESES {
        uuid id PK
        uuid investigation_id FK
        int rank
        text cause
        text explanation
    }
    HYPOTHESIS_EVIDENCE {
        uuid hypothesis_id PK
        uuid evidence_id PK
        text stance
    }
    REMEDIATION_REQUESTS {
        uuid id PK
        uuid incident_id FK
        uuid investigation_id FK
        text action
        text target
        jsonb parameters
        text status
        timestamptz expires_at
    }
    APPROVALS {
        uuid id PK
        uuid request_id FK
        uuid decided_by FK
        text decision
        text request_hash
        text note
        timestamptz decided_at
    }
    REMEDIATION_EXECUTIONS {
        uuid id PK
        uuid request_id FK
        text status
        boolean changed
        text detail
        timestamptz started_at
        timestamptz finished_at
    }
    VERIFICATIONS {
        uuid id PK
        uuid execution_id FK
        text check_key
        jsonb observed
        boolean passed
    }
    KNOWLEDGE_DOCUMENTS {
        uuid id PK
        text slug
        int version
        text title
        uuid service_id FK
        text content_hash
        text status
    }
    DOCUMENT_CHUNKS {
        uuid id PK
        uuid document_id FK
        int position
        text heading
        text content
        tsvector search_text
    }
    AUDIT_LOG {
        bigint id PK
        uuid actor_id FK
        text action
        text object_type
        text object_id
        jsonb payload
        timestamptz created_at
    }
```

**Not built yet.** `investigation_steps` and `tool_calls` wait until the model can ask for more evidence. Until then `evidence` and `model_calls` belong directly to their investigation. `hypotheses`, `hypothesis_evidence` and `model_calls` are append-only, like `evidence`.

**The job queues** are the `investigations` and `remediation_executions` tables. The worker claims the oldest queued row with `FOR UPDATE SKIP LOCKED`, and takes repairs first because approvals expire. An investigation that has been running for more than three minutes is ended as interrupted. A repair that started more than a minute ago without a result is ended as unknown.

**Keys.** Primary keys are UUIDs, which are safe to expose in URLs. The two append-only logs use increasing integers because order matters. Unique foreign keys on `approvals.request_id` and `remediation_executions.request_id` make the database itself refuse a second decision or a second execution.

**Deletion.** Foreign keys restrict deletion. Incidents, evidence and approvals are never deleted by the application.

**Indexes**

| Index | Supports |
|---|---|
| `incidents (status, severity, opened_at)` | Incident list and filters |
| `incident_events (incident_id, id)` | Timelines |
| `audit_log (action, object_id, created_at)` | Counting recent failed logins |
| `investigation_steps (investigation_id, sequence)`, unique | Live progress and correct order |
| `investigations (incident_id)`, unique where active | One active investigation for each incident |
| `investigations (status, created_at)` | Claiming the next one |
| `evidence (investigation_id, number)`, unique | Loading a diagnosis, and labels such as `E7` |
| `remediation_requests (status, expires_at)` | Pending approvals and expiry |
| `remediation_requests (incident_id)`, unique where pending | One question at a time for each incident |
| `remediation_executions (status, created_at)` | Claiming the next one |
| `knowledge_documents (slug, version)`, unique | Document versions |
| `knowledge_documents (slug)`, unique where current | One current version of each runbook |
| `document_chunks` GIN on `search_text`, HNSW on `embedding` | Hybrid search. HNSW can wait until the collection is large enough to need it. The `embedding` column arrives in Phase 4. |

**Transaction boundaries**

- A status change and its incident event commit together.
- An approval, the status change and the queued execution job commit together, so an approval can never be lost between steps.
- No transaction stays open during a model or network call. Results are saved after each step.
- An execution is recorded as started before the action is called. If the process dies midway, the record shows an unknown outcome for a human to check, and the action is not repeated blindly.

**Immutable records.** `incident_events`, `evidence`, `approvals`, `verifications` and `audit_log` are insert-only for the code: a database trigger rejects updates and deletions. It is a guard against mistakes and not against an intruder. The platform has one database login, which owns the tables, so it could remove the trigger or empty a table with `TRUNCATE`. `incident_events` tells the story of one incident. `audit_log` covers security-relevant activity across the system, including logins, approvals and repairs.

**Retention.** Incidents and audit records are kept. Evidence stores short excerpts, not whole logs. Prometheus and Loki keep about 7 days of raw data. Prompts and responses are not stored by default. Only token counts, timing and structured results are kept.

**Differences from the brief.** Roles are a column, not three tables. Model configuration is in settings files so it is versioned. Evaluation cases and results are files in Git, which makes them reviewable and keeps the answers out of the platform database.

## 10. Evaluation design

```mermaid
flowchart LR
    scenarios[Scenario definitions] --> record[Record evidence once]
    record --> recordings[(Recorded evidence)]
    scenarios --> answers[(Known answers)]
    recordings --> workflow[Investigation workflow]
    workflow --> output[Diagnosis]
    output --> scorer[Scorer]
    answers --> scorer
    scorer --> results[Results with configuration]
```

- The workflow reads evidence through one interface with a live and a recorded implementation. Recorded runs need no containers and give every configuration identical evidence.
- Recording has a limit. If the model asks for something that was not recorded, it receives "no data". Recordings are therefore broad, and such misses are counted. There were none.
- Cases are divided equally into development and held-out sets. The held-out set includes a cause that is absent from development and was scored once, for the final result.
- Baselines: a rules-only diagnosis, and the model without runbooks. A model with the report alone was planned and has not been run. [The results](docs/learning/phase-8-evaluation.md#what-the-held-out-cases-showed) include where simple rules do better.
- Results include repeats, confidence intervals and the exact configuration.

## 11. Security

| Threat | Control |
|---|---|
| Harmful or wrong queries written by a model | Queries come from a fixed catalogue. Text taken from logs is quoted before it is used in one. |
| Instructions hidden in logs, reports or documents | Evidence has labels, and text from outside cannot contain a copy of one or start a section of its own. That does not stop a sentence that persuades the model, so its answer must match a schema and cite real evidence, actions come only from the allowlist, and a human approves. |
| One strange log line stops or fills every investigation | Each value, each line and the number of kinds are limited. A line that cannot be read is kept as text. |
| Approving one action and running another | Hash of the exact request, rechecked at execution |
| Replayed or stale approval | Expiry, and one execution per request enforced by the database |
| Stolen or misused account | Argon2 password hashing, HTTP-only session cookies, three roles: viewer, operator, approver. Sessions are stored in the database, so signing out and role changes apply at once. |
| Password guessing | Five failures for one email block it for 15 minutes, also when many guesses arrive at once. The same answer is given whether or not the account exists. |
| A flood of sign-ins | Each check needs 64 MB, so four are done at a time. nginx lets five sign-ins through each second, and a short burst of ten. |
| Hostile text in a report, a log line or an answer reaches someone's browser | The page shows text as text. HTML, links and pictures are left out of the written report. A Content Security Policy allows only the page's own scripts and no other address. |
| Another website using a signed-in browser | `SameSite=Strict` cookie, and changes are refused when the browser's `Sec-Fetch-Site` label shows another origin |
| An endpoint added without protection | A test checks every route in the app, and fails if a part of it is not an ordinary route. Only the health checks, signing in and out, and the description of the API are open. |
| A repair service that is misused or has a bug | Fixed routes and no free-form input, a secret token, no published port, and a Redis user that can only delete the pause flag and the deployed settings, and ask for a restart |
| Private logs sent to a cloud provider | Off by default, with a second switch. Passwords, keys, email addresses and phone numbers that have a recognisable shape are removed first. Names cannot be found. Every question is recorded with its cost, and one without an answer with the most that it can have cost. An Ollama model whose name ends in `cloud` is always refused, and so is an Ollama address outside this computer and its own network. |
| Runaway cost or loops | The limits in section 3, checked before each question with a generous estimate of its size. They are for one investigation. There is no limit for a day yet. |
| Secrets in Git | `.env` is ignored. `.env.example` has empty passwords, and nothing starts without them. CI searches every commit. |
| Secrets in logs | Settings that are secret hide their value. Errors are logged without the variables of the functions that were running. |
| Faults reaching the host | No Docker socket, no privileged containers, memory and CPU limits, separate network |
| A program that has been taken over | The platform's own containers run without any rights, cannot change their files, and have limits for memory, processes and CPU. The databases have limits only in the simulated company. |
| Vulnerable dependencies | Lock files. CI compares them with lists of known weaknesses for each change and every week. |

**Known limitations.** All of these matter more as soon as the platform is open to a network.

- Anyone who knows a person's email can keep them from signing in, with five wrong guesses every 15 minutes. Someone who is signed in already is not affected.
- Docker gives all visitors the same address, so the limit on sign-ins is one limit for everybody. Port 8000 goes past nginx and has no such limit. It listens on this computer only.
- Accounts cannot be disabled yet.
- Every signed-in person can read every incident. That is a decision, because the company is small.
- The list of events of one incident has no pages, so an operator could make it very long.
- A local Ollama model can be a copy of a cloud model under another name. Setting `OLLAMA_NO_CLOUD=1` where Ollama runs is the only complete switch.
- Loki refuses to count more than 500 kinds of line. A service that invents a new event name for each line would stop investigations. Event names are fixed in this code.

The code that calls the model and the code that executes approved actions run in the same worker process. This suits a demonstration. A production system would separate them so that the model-facing process holds no operational credentials.

## 12. Repository structure

```text
sentinel-ai/
├── README.md, ARCHITECTURE.md, PROJECT_PLAN.md
├── PROGRESS.md, CLAUDE.md, SECURITY.md
├── .env.example
├── compose.yaml                 Platform services
├── compose.demo.yaml            Demo company and telemetry
├── backend/
│   ├── pyproject.toml, uv.lock
│   ├── migrations/
│   ├── src/sentinel/
│   │   ├── api/                 Routes and request models
│   │   ├── auth/                Accounts, login sessions, permissions
│   │   ├── core/                Settings, database, logging, audit log
│   │   ├── incidents/           Incident service and state rules
│   │   ├── investigations/      Workflow, steps, limits
│   │   ├── evidence/            Live and recorded sources, summaries
│   │   ├── knowledge/           Ingestion and search
│   │   ├── llm/                 Provider interface and adapters
│   │   ├── remediation/         Catalogue, approval, execution, checks
│   │   ├── reports/
│   │   └── worker.py
│   └── tests/                   unit/ and integration/
├── demo/                        Company services, control, faults
├── scenarios/                   Fault definitions and answers
├── knowledge/                   Runbooks and articles
├── evals/                       Cases, answers, recordings, runner, scorer, results
├── frontend/                    Web page, its nginx settings, and browser tests in e2e/
├── docs/                        Decision records and guides
└── .github/workflows/
```

`scenarios/` and the known answers in `evals/` are never copied into the platform's container images. A test confirms that prompts contain no scenario identifiers. The evaluation runs in a container of its own, with the answers mounted. It uses the platform's image and database, and loads the runbooks in a transaction that is always undone.

## 13. Decisions

This table is the decision record. A longer record goes in `docs/adr/` when a decision is changed or needs more explanation.

| # | Decision | Reconsider if |
|---|---|---|
| 1 | Modular monolith with an API and a worker process | Parts need to scale or be secured separately |
| 2 | PostgreSQL for data, vectors and jobs | Measured search or queue limits are reached |
| 3 | One bounded workflow, not multiple agents | A multi-agent version scores better on the same cases |
| 4 | Plain Python for the investigation. LangGraph was planned, and would add a dependency around a single model call. | The model can ask for more evidence |
| 5 | Approval enforced in the backend with request hashing | No foreseeable reason |
| 6 | No Docker daemon access for any component | No foreseeable reason |
| 7 | Recorded evidence for evaluation | Recordings miss too much of what models ask for |
| 8 | Ollama on the host, not in a container | Concurrent use becomes a requirement |
| 9 | React with Vite | Public or search-indexed pages are added |
| 10 | External model providers off by default | No foreseeable reason |
