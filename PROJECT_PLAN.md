# Sentinel AI: Project Plan

**Status:** Accepted on 26 December 2026. [PROGRESS.md](PROGRESS.md) has the current state.
**Last updated:** 26 December 2026
**Companion document:** [ARCHITECTURE.md](ARCHITECTURE.md) covers the technology stack, system design, database and repository layout.

## 1. Summary

Sentinel AI investigates incidents in a small simulated company, produces a diagnosis backed by cited evidence, proposes a fix from a fixed list, waits for a human to approve it, carries it out, and checks with independent measurements that it worked.

The full brief is about 290 hours of work, or roughly six months at 12 hours a week. The proposed first version (v1) is about 120 hours and fits in 10 weeks, with 2 weeks of contingency. It keeps the investigation workflow, the approval system and the evaluation framework, and cuts breadth everywhere else.

The largest change to the brief's order is that evaluation moves from Phase 8 to straight after the first working investigation. Without it, every later decision about retrieval, prompts or models is a guess.

## 2. Development environment

Inspected on 26 December 2026 with read-only commands.

| Item | Found | Consequence |
|---|---|---|
| OS | Windows 11 Home, build 26300 | Docker Desktop's WSL2 engine works on Home. Hyper-V containers do not, and are not needed. |
| CPU, RAM, disk | Ryzen 7 9700X (8 cores), 32 GB, 1.3 TB free | Comfortable for the whole stack. |
| GPU | RTX 5070 Ti, driver 621.47, 16,303 MiB | About 1,970 MiB was already used by desktop apps, so plan for roughly 14 GiB, not 16. |
| Virtualisation | Enabled in firmware | No BIOS change needed. |
| WSL2 | **Not installed** | Needs an administrator install and probably a restart. |
| Git, Docker, Node, Ollama | **Not installed** | See the setup list below. |
| Python | uv is installed, with CPython 3.15.3 | uv is not on every shell's PATH. The project will pin its own Python 3.13 and leave 3.15 alone. |
| VS Code | Installed, with the WSL, Ruff, Python and Containers extensions | Ready for WSL development. |
| Project folder | **Inside OneDrive**, which is running | Must move. See below. |

### The project should leave OneDrive

OneDrive would upload `.env` files containing secrets, lock files while Git and package managers are writing them, and sync tens of thousands of dependency files. The recommended location is the WSL2 filesystem, `~/projects/sentinel-ai`. Docker bind mounts are much faster there than across the Windows boundary, and Linux matches the deployment target.

### Compatibility notes

- **Ollama runs natively on Windows**, and containers reach it over HTTP. Docker then never needs GPU access, and the same setup works on the MacBook, where containers cannot use the GPU at all.
- **CUDA toolkit is not needed.** Ollama and PyTorch wheels bundle what they use. Only the driver matters, and it is current.
- **Python 3.13** is the newest version that every planned library declares support for. LangGraph 1.3.6 lists 3.11 to 3.13. Python 3.13 receives security fixes until October 2029.
- **Docker Desktop is free** for personal and educational use.

### Setup list

| Step | Needed for | Changes the OS? |
|---|---|---|
| WSL2 with Ubuntu | Everything | Yes: admin rights, probable restart |
| Docker Desktop | Phase 1 | Yes: background service |
| Git and uv inside Ubuntu | Phase 1 | No, contained in WSL |
| Ollama for Windows and one model | Phase 3 | Yes: background service, 7 to 14 GB per model |
| Node 26 LTS inside Ubuntu | Phase 6 | No, contained in WSL |

## 3. Assessment

### Strengths as a portfolio project

- **It can be measured.** Injected faults have known causes, so accuracy is a fact and not an impression. Most portfolio AI projects cannot say this.
- **It handles the consequences of being wrong.** Allowlisted actions, approval bound to exact parameters and independent verification are what production teams worry about.
- **It leads to good interview conversations.** State machines, idempotency, prompt injection, evaluation design and cost control all come up naturally.
- **It extends existing experience.** It goes well past a Streamlit and ChromaDB RAG application without discarding that knowledge.

### Weaknesses and how the plan responds

| Weakness | Response |
|---|---|
| Breadth hides depth. Ten half-finished pages look worse than three finished ones. | Three pages and six faults in v1. |
| The same author writes the faults, the runbooks and the tests, so diagnosis can collapse into looking up a matching document. | Faults are designed in **symptom families** (below). The runbook collection includes irrelevant and conflicting documents. Some faults appear only in the held-out set. |
| Evaluation arrives in Phase 8, after all the decisions it should inform. | Evaluation follows the first investigation. |
| Twenty cases cannot separate two designs. | At 80% accuracy on 20 cases, the 95% confidence interval is about 58% to 92%. On 60 cases it is about 68% to 88%. Results will carry intervals, use paired comparisons and avoid overclaiming. |
| Results come from a simulation. | Stated plainly in every report. No claim that they transfer to real infrastructure. |

**Symptom families** are the most important design idea in the demonstration environment. One symptom has several possible causes, so the system has to gather evidence to tell them apart:

| Visible symptom | v1 causes |
|---|---|
| Queue backlog, delayed notifications | Worker paused; worker crash-looping on a malformed message; traffic surge with a healthy worker (no fix available, should escalate) |
| Slow or failing API | Database connection pool exhausted; third-party dependency timing out; faulty configuration deployed |

### Requirements to change

| Requirement in the brief | Recommendation | Reason |
|---|---|---|
| 15 incident scenarios | 6 faults in v1, varied into about 40 cases | Variation in evidence matters more than the number of faults. |
| 10 frontend pages | 3 in v1: incidents, investigation, simulation lab | The investigation page is the product. |
| Specialised agents | One workflow with 3 to 4 model calls | Most listed components are queries or rules. See ARCHITECTURE.md section 4. |
| Redis for the platform | Leave out | PostgreSQL can run the job queue. Redis still appears in the demo company. |
| Qdrant | pgvector | The collection will be hundreds of chunks, and one database is simpler to run. |
| Next.js | React with Vite | An authenticated dashboard gains nothing from server rendering, and Next.js adds a second server to deploy. |
| Roles and permissions tables | A role column and a permission map in code | Three fixed roles do not need an administration system. |
| OpenTelemetry, MLflow, Terraform | Later, each with its phase | Nothing in v1 depends on them. |
| Autoencoders, forecasting | Only if simpler methods fall short | The brief already says this, and it is right. |
| "Learning from resolved incidents" | Describe it as retrieval of past incidents | No model is trained by it, and an interviewer will ask. |
| Expired certificate, DNS and disk faults | Defer | They need special simulation work for little extra AI value. |
| AI Assistant chat page | Defer | It is the part most like a chatbot wrapper. |

## 4. Minimum viable product

The MVP is one incident handled from start to finish: a paused background worker.

A user reports delayed notifications. The system reads queue and worker metrics, reads worker logs, finds the runbook, names the cause with citations, recommends resuming the worker, waits for approval, performs the action, confirms the queue is draining, and writes the report.

**It counts as done when:**

1. It works five times in a row from a clean start with a real local model.
2. Every claim in the diagnosis links to a stored piece of evidence.
3. Execution without a valid approval is refused by the backend, proven by a test.
4. If the worker is resumed but the queue does not drain, the incident does not become Resolved.
5. The test suite passes with no model and no API key.

### Essential and optional features

| Essential (v1) | Optional (after v1) |
|---|---|
| Incident API with enforced state transitions | Dashboard, assistant, audit and settings pages |
| Demo company, 6 reversible faults | Remaining 9 faults |
| Bounded investigation workflow with cited evidence | Isolation Forest and other learned detectors |
| Hybrid retrieval with measured configurations | PDF ingestion, document management page |
| Approval, execution and verification | Automatic rollback |
| Local model, plus one cloud provider | Third provider, streaming tokens |
| About 40 evaluation cases with baselines | 100 or more cases, judge model |
| Login, three roles, audit log, threat model | Full user administration |
| Continuous integration | AWS deployment with Terraform |

## 5. Roadmap

Phase numbers match the brief. The order is different.

| Order | Milestone | Phase | Hours | Weeks |
|---|---|---|---|---|
| 1 | Review plan, set up machine | 0 | 5 | 1 |
| 2 | Backend foundation | 1 | 12 | 1 to 2 |
| 3 | Demo company and first 3 faults | 2 | 12 | 2 to 3 |
| 4 | **First complete investigation (MVP)** | 3 | 18 | 3 to 4 |
| 5 | **Evaluation harness, 20 cases, baselines** | 8a | 12 | 5 |
| 6 | Retrieval and retrieval evaluation | 4 | 10 | 6 |
| 7 | Hardened workflow, 3 more faults, cloud provider | 5 | 12 | 6 to 7 |
| 8 | Frontend, three pages | 6 | 18 | 7 to 9 |
| 9 | 40 cases, comparisons, error analysis | 8b | 10 | 9 |
| 10 | Security review, documentation, demo | 9, 11 | 11 | 10 |
| | **v1 total** | | **120** | **10** |
| 11 | Contingency, or anomaly detection experiment (about 16 h) | 7 | | 11 to 12 |
| 12 | AWS deployment | 10 | | After v1 |

If time runs short, cut in this order: the simulation lab page, faults 5 and 6, then the cloud provider. Do not cut evaluation.

At 8 hours a week, v1 takes about 15 weeks. In that case, stop after milestone 6 for the 8 to 12 week window and use a very plain interface.

### Acceptance criteria

| Milestone | Done when |
|---|---|
| Backend foundation | `docker compose up` gives a healthy API and database. Every valid state transition is accepted and every invalid one rejected, by tests. Migrations run up and down. CI passes. |
| Demo company | Each fault can be started, observed in metrics and logs, and reset automatically. Resetting returns metrics to baseline. The AI-facing components cannot see the injected cause. |
| First investigation | The five MVP conditions in section 4. |
| Evaluation harness | One command runs all cases from recorded evidence and writes a results file with the configuration used. A no-retrieval baseline and a rules-only baseline have been run. |
| Retrieval | Keyword, vector and hybrid search compared on one labelled query set. The choice is recorded with its numbers, even if the simplest wins. |
| Hardened workflow | Each limit (time, calls, tokens, cost) stops a run cleanly, by tests. Changing provider is a configuration change. External providers are refused unless enabled. |
| Frontend | A full investigation can be launched, watched live, approved and read in the browser. An end-to-end test covers it. |
| Evaluation round two | Held-out cases run once on the final configuration. Results reported with confidence intervals and a written failure analysis. |
| Security and documentation | Threat model reviewed against the code. A new developer can start the project from the README alone. |

## 6. Estimated hours by phase

These are **your** hours: reading, deciding, reviewing changes, running things, doing the exercises and labelling evaluation cases. Claude Code writes most of the code, and that is a small part of the elapsed time. Treat each figure as uncertain by about 35%.

| Phase | Full brief | v1 |
|---|---|---|
| 0 Planning | 5 | 5 |
| 1 Backend foundation | 14 | 12 |
| 2 Demo infrastructure | 28 | 12 |
| 3 First investigation | 18 | 18 |
| 4 Retrieval | 24 | 10 |
| 5 Orchestration | 20 | 12 |
| 6 Frontend | 45 | 18 |
| 7 Machine learning | 28 | 0 (16 as a stretch) |
| 8 Evaluation | 40 | 22 |
| 9 Security | 22 | 5 |
| 10 Deployment | 32 | 0 |
| 11 Portfolio | 14 | 6 |
| **Total** | **290** | **120** |

## 7. Operating costs

Converted at A$1 = US$0.6519 (Reserve Bank of Australia, 24 December 2026). GST is excluded.

### Local

Software is free. Electricity for a 480-run evaluation is estimated at about A$1.

### Cloud models

Assumes 40,000 input and 4,000 output tokens per investigation. This is a planning guess to be replaced by measurements in milestone 4.

| Model | Per investigation | 120 runs | 480 runs |
|---|---|---|---|
| Claude Haiku 5.5 | A$0.009 | A$1.10 | A$4.40 |
| Claude Sonnet 5.6 | A$0.18 | A$22 | A$88 |
| Claude Opus 5.6 | A$0.37 | A$44 | A$177 |

480 runs is 40 cases, 4 configurations and 3 repeats. 120 runs is the final configuration only.

**Claude Max includes API credits.** The brief assumes it does not. Anthropic's documentation says Max subscribers can claim US$100 of API credit each month by linking a Console organisation. Credits expire monthly, and the link cannot be changed without contacting support. That would cover every row above except the full 480-run matrix on Opus. The project still works without it: tests use a fake model and development uses a local one.

### AWS (after v1, Sydney region)

| Option | Monthly cost | Notes |
|---|---|---|
| One `t4g.large`, run about 40 hours a month | About A$10 | **Recommended.** Start it for interviews, stop it afterwards. |
| One `t4g.medium`, always on | About A$58 | 4 GB is tight for the full stack. |
| One `t4g.large`, always on | About A$105 | |
| ECS Fargate, load balancer, RDS and NAT gateway | Roughly A$170 to A$230 | Standard enterprise layout. Worth designing, not worth running. |
| Add a GPU instance (`g4dn.xlarge`), always on | About A$766 | Not justified. The cloud demo should call a model API. |

Instance and RDS prices come from AWS's published price feed. Disk, IP address, load balancer, Fargate and NAT figures are estimates and must be rechecked before any deployment.

## 8. Technical challenges

| Challenge | Approach |
|---|---|
| Small local models produce invalid or poorly reasoned output | Schema-constrained output, short focused prompts, one repair attempt, then escalate |
| 14 GiB of usable VRAM limits model and context size | Summarise logs before the model sees them. Benchmark three candidates. |
| The answer leaks into the evidence | Faults produce realistic symptoms and never log their own name. An automated test scans prompts for scenario identifiers. |
| Models give different answers each run | Three repeats per case, and variation reported |
| Evaluation is slow if every case needs live containers | Record evidence once, then replay it |
| Prompt injection through logs or documents | The model can only choose from the allowlist, so the worst outcome is a bad suggestion shown to a human |
| Restarting services without giving anything Docker access | Services expose narrow control endpoints and Docker's restart policy does the restarting |
| Accepting generated code without understanding it | Small changes, and an exercise for you in each milestone |

## 9. Concepts to learn

| When | Concepts |
|---|---|
| Phase 1 | Dependency injection, transactions, optimistic locking, state machines, migrations, integration testing |
| Phase 2 | Container networking, Prometheus counters, gauges and histograms, PromQL, structured logging, queues |
| Phase 3 | Structured output, tool calling, job queues, idempotency, approval binding by hash, Server-Sent Events |
| Phase 8 | Ground truth, held-out sets, confidence intervals, paired tests, error analysis |
| Phase 4 | Embeddings, BM25, approximate nearest neighbour search, rank fusion, reranking, Recall@K and MRR |
| Phase 5 | Quantisation, KV cache sizing, context budgets, prompt injection, provider abstraction |
| Phase 6 | Server state in React, streaming updates, accessibility |
| Phase 7 | Time-based splits, data leakage, z-scores, Isolation Forest, detection delay |
| Phases 9 and 10 | Threat modelling, least privilege, IAM, infrastructure as code |

## 10. Decisions

The developer left these to the recommendations on 26 December 2026. The weekly hours are still an assumption.

| # | Decision | Recommendation |
|---|---|---|
| 1 | Scope | Approve the 120-hour v1 |
| 2 | Project location | Move to `~/projects/sentinel-ai` in WSL2 |
| 3 | Machine setup | Approve WSL2 and Docker Desktop now. Leave Ollama and Node until needed. |
| 4 | Frontend | React with Vite in place of Next.js |
| 5 | Orchestration | LangGraph for the investigation only. Approval and execution stay in the backend. |
| 6 | Weekly hours | Confirm 12, or the schedule changes as described in section 5 |

## 11. Sources

- [Python version status](https://devguide.python.org/versions/), [PostgreSQL versioning](https://www.postgresql.org/support/versioning/), [pgvector](https://github.com/pgvector/pgvector)
- Library versions: the PyPI, npm and nodejs.org registries, queried directly on 26 December 2026
- [Docker Desktop licence](https://docs.docker.com/subscription/desktop-license/), [Docker virtual machine options](https://docs.docker.com/desktop/features/vmm/), [Docker GPU support](https://docs.docker.com/desktop/features/gpu/)
- [Claude API pricing](https://platform.claude.com/docs/en/about-claude/pricing), [API credits for subscribers](https://platform.claude.com/docs/en/about-claude/api-credits-for-subscribers)
- Ollama library: [gpt-oss](https://ollama.com/library/gpt-oss), [qwen3.5](https://ollama.com/library/qwen3.5), [gemma4](https://ollama.com/library/gemma4), [qwen3.8](https://ollama.com/library/qwen3.8/tags), [qwen4](https://ollama.com/library/qwen4)
- [Promtail end of life](https://grafana.com/docs/loki/latest/send-data/promtail/)
- [RBA exchange rates](https://www.rba.gov.au/statistics/frequency/exchange-rates.html), [AWS EC2 pricing](https://aws.amazon.com/ec2/pricing/on-demand/), [AWS RDS for PostgreSQL pricing](https://aws.amazon.com/rds/postgresql/pricing/)
