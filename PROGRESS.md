# Progress

**Last updated:** 26 December 2026
**Current phase:** Phase 1 finished except for its first CI run. Phase 2 is next.
**Project location:** `~/projects/sentinel-ai` in WSL (Ubuntu). The OneDrive copy is out of date and should not be edited.

## Phase 1 acceptance criteria

| Criterion | State |
|---|---|
| `docker compose up` gives a healthy API and database | Tested |
| Every valid state transition accepted, every invalid one rejected | Tested |
| Migrations run up and down, and match the models | Tested on PostgreSQL 18 |
| CI passes | **Not run yet.** The workflow file is valid and its checks pass locally, but there is no GitHub repository. |

## Test results

26 December 2026, Ubuntu 26.04, Python 3.13.18, PostgreSQL 18.7 in Docker:

- 134 unit tests and 21 integration tests passed
- Ruff and Pyright (strict): no errors
- With the database stopped, `/health/live` returned 200 and `/health/ready` returned 503. After it restarted, the API was ready in 0.3 seconds and existing data was intact.
- All five Mermaid diagrams in ARCHITECTURE.md render

## Machine setup

| Item | State |
|---|---|
| WSL 3.0.5, Ubuntu 26.04, Docker Desktop 4.103.0, Git, uv | Working |
| Test database `sentinel_test` | Created |
| Docker commands inside Ubuntu | Working. Docker Desktop connects to the default WSL distribution, which is Ubuntu. |
| Ubuntu password for `sudo` | Not set. From Windows: `wsl -d Ubuntu -u root passwd manue` |
| Ollama, Node | Not installed. Needed in Phases 3 and 6. |

## Next steps

1. Create a GitHub repository, push, and confirm that CI passes. This completes Phase 1.
2. Begin Phase 2: the demo company and its first three faults.
3. Developer exercise: the incident summary endpoint in [docs/learning/phase-1.md](docs/learning/phase-1.md).

## Decisions

On 26 December 2026 the developer left the open decisions to the recommendations in [PROJECT_PLAN.md](PROJECT_PLAN.md): 120-hour first version, WSL2, React with Vite, and LangGraph for the investigation only. Weekly hours are assumed to be 12.

Changed during Phase 1:

- The `users` table moves to Phase 3 and arrives with login, because nothing uses it earlier. Until then the API listens only on the local computer.
- Transition rules record who may make each move, so an API client cannot skip approval.
- A database trigger makes timelines append-only. Permissions alone would not stop the table's owner.

## Not yet verified

- Token use per investigation is an assumption.
- Licences for `qwen3.5` and `gemma4` need checking before use.
- Some AWS prices are estimates (marked in the plan).
- Whether Amazon RDS supports PostgreSQL 18 with pgvector 1.0.
