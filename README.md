# Sentinel AI

[![CI](https://github.com/MZ2839/sentinel-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/MZ2839/sentinel-ai/actions/workflows/ci.yml)

Sentinel AI investigates IT incidents in a small simulated company. It gathers evidence from logs, metrics and runbooks, explains the likely cause with citations, proposes a fix from a fixed list, and acts only after a person approves. It then measures whether the fix worked.

![The page of one incident. A repair waits for a decision, with the exact action and target, above the diagnosis and the evidence that it cites.](docs/images/decision.png)

*The picture is from the browser tests, where a prepared answer takes the place of the AI, and recorded evidence is replayed as if it had just happened.*

The company, its customers and its faults are simulated. That is deliberate: because every fault is injected, its true cause is known, so the accuracy of each diagnosis can be measured.

## Status

The first version is nearly complete: one repair is still missing. This table is the honest state of the project, and [PROGRESS.md](PROGRESS.md) has the detail.

| Part | State |
|---|---|
| Incident API with enforced state transitions and an append-only timeline | Working |
| Login with three roles, and an append-only audit log | Working |
| Simulated company with metrics, logs and six reversible faults in two families | Working |
| Operations service that can carry out three repairs and nothing else | Working |
| Evidence from metrics and logs, compared with what was usual | Working |
| Runbook search, using the report and whatever the metrics and logs show to be unusual | Working |
| Investigations that run in the background and keep numbered evidence that cannot be changed | Working |
| AI diagnosis by a local model, with citations that are checked and weak answers given to a person | Working. Right in 16 of 20 held-out cases, so **not reliable enough to act alone**: see [the results](#results-so-far). |
| Repairs that need a person's approval and are judged by measurements | Working for three: resume the worker, restart the bookings API, roll back its settings. All three have been tried with the real AI, a few times each. |
| Limits on time, questions, tokens and cost, checked before each question | Working |
| A cloud model instead of the local one | Off by default. Built and tested without a real key, so never used. |
| A written report of each incident, made from stored records and without AI | Working |
| Evaluation against baselines, with confidence intervals | Done with [forty cases](evals/README.md), half of them kept aside and scored once |
| Web page to report, follow, approve and read an incident | Working, and tested in a real browser with a prepared answer in place of the AI |

## How it works

```mermaid
flowchart LR
    operator([Operator]) --> api[Incident API]
    api --> db[(PostgreSQL)]

    subgraph company[Simulated company]
        customers[Customers] --> parcels[Bookings API]
        parcels --> supplier[Address service of another company]
        parcels --> queue[(Redis queue)]
        queue --> worker[Notification worker]
        injector[Fault injector] -.-> queue
        injector -.-> parcels
        injector -.-> supplier
    end

    subgraph telemetry[Telemetry]
        prom[Prometheus]
        loki[Loki]
    end

    parcels --> prom
    worker --> prom
    parcels --> loki
    worker --> loki

    investigator[AI investigator] --> prom
    investigator --> loki
    investigator -->|diagnosis with citations| db
    investigator --> model[Local AI model]
    investigator -->|approved repairs only| ops[Repair service]
    ops -->|resume| worker
    ops -->|restart, roll back| parcels
```

### One symptom, three causes

The investigator has to gather evidence to tell the faults of a family apart, because the symptom alone is not enough.

**Booking emails are late, and the queue grows**

| True cause | Worker up? | Emails sent? | Bookings |
|---|---|---|---|
| Worker paused | Yes | None | Normal |
| Malformed message crashes the worker repeatedly | Mostly down | None | Normal |
| Traffic surge | Yes | Full speed | About 10 times normal |

**Bookings are slow or fail**

| True cause | Database connections | Wait for the address service | Settings |
|---|---|---|---|
| Connections are never given back | All in use | Normal | Unchanged |
| The address service is slow | Normal | 3 seconds, the limit | Unchanged |
| A wrong time limit was deployed | Normal | 3 thousandths of a second | Just changed |

## Engineering decisions worth a look

| Decision | Where |
|---|---|
| A test walks every route in the app, so an endpoint added without protection fails the build | [test_access.py](backend/tests/integration/test_access.py) |
| Sessions can be ended and roles changed at once, and the database holds only hashes of the tokens | [auth/service.py](backend/src/sentinel/auth/service.py) |
| State rules name **who** may make each move, so an API client cannot skip approval | [state_machine.py](backend/src/sentinel/incidents/state_machine.py) |
| Two people editing one incident cannot overwrite each other | [service.py](backend/src/sentinel/incidents/service.py) |
| A database trigger makes incident timelines append-only | [0001_incidents.py](backend/migrations/versions/0001_incidents.py) |
| Faults are defined as queries, so tests can check that each one appears, is distinct and resets | [scenarios/](scenarios/README.md) |
| Tests check that telemetry never reveals the simulation, and that the investigator's network cannot reach the fault injector | [test_live.py](demo/tests/live/test_live.py) |
| Evidence tests replay real recordings of each fault, with the expected findings written first | [test_evidence_recordings.py](backend/tests/unit/test_evidence_recordings.py) |
| Runbooks are versioned, and changed text under an old version is refused, so a citation always points to what it quoted | [service.py](backend/src/sentinel/knowledge/service.py) |
| The job queue is a PostgreSQL table, so an incident and its investigation are saved together or not at all | [service.py](backend/src/sentinel/investigations/service.py) |
| The repair service's Redis user can undo two things and ask for one restart, so a bug in it cannot start any other fault | [ops_control.py](demo/src/kookaburra/ops_control.py) |
| The model picks a cause from a list and cites evidence. Ordinary code checks the citations and decides whether they are enough. | [diagnosis.py](backend/src/sentinel/investigations/diagnosis.py) |
| An approval covers one exact request by its hash, and everything is checked again just before the repair | [remediation/service.py](backend/src/sentinel/remediation/service.py) |
| Only measurements can show that a repair worked, never the model or the repair's own reply | [checks.py](backend/src/sentinel/remediation/checks.py) |
| The incident report says whether a measurement or only a person called it resolved, and hostile text cannot add a link to it | [render.py](backend/src/sentinel/reports/render.py) |
| The browser tests run the built page, the real API and a real database, and found a mistake that the unit tests had missed | [incident.spec.ts](frontend/e2e/incident.spec.ts) |
| The page's types are made from the API's own description, and a test fails when the two differ | [openapi.py](backend/src/sentinel/api/openapi.py) |
| No component can use the Docker socket, including log collection | [compose.demo.yaml](compose.demo.yaml) |

## Results so far

**Sentinel names the right cause in 16 of 20 incidents that were kept aside until the end** (95% interval: 58% to 92%). That is useful and not yet reliable, so a person approves every repair.

**Twenty held-out cases, scored once** ([full tables](evals/results/2027-01-02T052409Z-held-out.md))

| Method | Right | 95% interval | Email faults | API faults | Nothing wrong | Wrong, but looked well supported |
|---|---|---|---|---|---|---|
| About 30 lines of rules, no AI | 9 of 20 | 26% to 66% | 5 of 9 | 0 of 7 | 4 of 4 | 0 |
| AI without runbooks | 15 of 20 | 53% to 89% | 6 of 9 | 5 of 7 | 4 of 4 | 4 |
| **AI with runbooks, as Sentinel works today** | **16 of 20** | 58% to 92% | 5 of 9 | 7 of 7 | 4 of 4 | 3 |
| Rules first, and the AI if no rule fits (worked out, not built) | 19 of 20 | 76% to 99% | 8 of 9 | 7 of 7 | 4 of 4 | 0 |

- **On the cases used for development it was 14 of 20, and the rules had 16.** The rules were written by someone who knew those cases. On new ones they missed three of four paused workers, two of them because another fault had come before and one because the pause was more than ten minutes old.
- **The API faults turned out to be easy for it.** In three of the seven, one log line nearly states the cause.
- **One fault was never found.** When a single bad message crashes the worker, the AI blames the code or the worker, in all five cases of both halves.
- **It never says that nothing is wrong.** Ordinary code notices that the support is too weak.
- Everything is simulated, and one author wrote the faults, the runbooks, the cases and the answers.

The predictions were written first and were mostly wrong: 11 was expected. [The guide](docs/learning/phase-8-evaluation.md#what-the-held-out-cases-showed) looks at each mistake, and at the versions that came before.

**Searching the runbooks.** Keyword search, vector search and both together were compared on 42 questions, with the rule for choosing written first. Keyword search stays: vector search was better for questions in other words (14 of 14 against 4) and much worse for real incidents (3 of 14 against 8). [The comparison](evals/retrieval/README.md) has the numbers.

**In the running system, with the real AI**

Measured on 2 January 2027. Each run began with a person's report and ended with a written one.

| Fault | The system before it | Right diagnosis, repaired and confirmed by measurements |
|---|---|---|
| The email worker is paused | Five separate copies, each after 75 quiet minutes | 5 of 5, about 90 seconds after the report |
| Database connections are not given back | Ten minutes after another fault | 2 of 2 |
| A wrong time limit was deployed | Ten minutes after another fault | 1 of 2. [In the other one](docs/examples/wrong-setting-missed.md) it describes the wrong setting and then blames the address company, so a person had to take over. |
| The address company is slow | Ten minutes after another fault | Right in 1 of 1. There is no repair for this, so it went to a person, as it should. |

[One of the reports](docs/examples/paused-worker.md) shows what comes out at the end. These are a few examples and not an accuracy rate. An earlier version got the paused worker wrong **seven times out of seven**, because a crash from an hour before misled it. [The history](docs/test-history.md) has that and every other failed trial.

A wrong diagnosis must not end as a success. A wrong repair that a person approved, a repair that did not help, and a restart that never happened were all tried. Each went to a person and was not marked as resolved.

## Tests

| Suite | Tests | Runs in CI |
|---|---|---|
| Platform, unit and PostgreSQL integration | 819 | Yes |
| Web page, unit | 23 | Yes |
| Web page in a real browser, with the real API and database | 7 | Yes |
| Simulated company, unit | 66 | Yes |
| Live faults and their repairs, in the running stack | 13 | No, they take about 9 minutes and run locally |

One of the 819 is expected to fail. It marks a runbook that the search ranks too low, and it has been left alone on purpose.

The Python projects are also checked by Ruff and by Pyright in strict mode, and the page by Biome and TypeScript.

## Run it

You need Docker, and a Linux, macOS or WSL terminal.

```bash
git clone https://github.com/MZ2839/sentinel-ai.git && cd sentinel-ai

# Copy the settings, and fill in each empty password and token with random characters.
test -e .env || awk '/(PASSWORD|TOKEN)=$/ { c = "openssl rand -hex 32"; c | getline v; close(c); $0 = $0 v } 1' .env.example > .env
docker compose up --build --detach --wait
```

An `.env` that exists is left alone. Keep it, because the databases keep the passwords that they were first started with.

There is no public sign-up, so create an account. This asks for a password of at least 12 characters. The roles are `viewer`, `operator` and `approver`.

```bash
docker compose exec api sentinel-user create --email you@example.com --name "Your Name" --role operator
```

Open <http://localhost:8080> and sign in. That page needs nothing else.

To use the API without the page, open <http://localhost:8000/docs> and run `POST /api/v1/auth/login`, or use the command line:

```bash
curl -c cookies.txt localhost:8000/api/v1/auth/login -H "Content-Type: application/json" \
  -d '{"email": "you@example.com", "password": "<password>"}'
curl -b cookies.txt localhost:8000/api/v1/incidents -H "Content-Type: application/json" \
  -d '{"title": "Delayed notifications", "description": "No emails since 9 am.", "service": "notifier-worker"}'
rm cookies.txt        # anyone with this file can act as you until you sign out
```

The page and the API only accept connections from your own computer.

Investigations need two more things:

- **A local AI model.** Install [Ollama](https://ollama.com) and run `ollama pull ministral-3:14b` (9.1 GB). It needs about 12 GB of memory on the graphics card. To use another model, set `SENTINEL_LLM_MODEL` in `.env`. Without a model, evidence is still collected and kept.
- **The worker**, which reads the simulated company's metrics and logs and carries out approved repairs. Start that company first, as described below, then:

```bash
docker compose --profile investigate up --build --detach --wait
```

To approve a repair, sign in with an account that has the `approver` role. [The guide](docs/learning/phase-3-repairs.md) goes through it step by step.

Stop everything with `docker compose --profile investigate down`. Adding `--volumes` also erases the data.

## Break the simulated company

Kookaburra Parcels is a fictional company with its own services, metrics and logs. It runs separately:

```bash
docker compose -f compose.demo.yaml up --build --detach --wait
docker compose -f compose.demo.yaml exec fault-injector fault status
docker compose -f compose.demo.yaml exec fault-injector fault start kp-q1
docker compose -f compose.demo.yaml exec fault-injector fault reset
```

Watch the effect in Prometheus at <http://localhost:9090> by graphing `notification_queue_depth`. [scenarios/](scenarios/README.md) explains each fault. All of its data is simulated.

## Measure the diagnosis

This replays recorded incidents and scores the answers. It needs Docker and the local model, and not the simulated company:

```bash
evals/run.sh                 # every development case, a few minutes
evals/run.sh --only rules    # the simple rules alone, in seconds and without the model
```

[evals/README.md](evals/README.md) explains the cases, how they are scored and what they cannot show.

## Develop

You need [uv](https://docs.astral.sh/uv/), which installs the right Python version. From `backend/`:

```bash
uv sync
uv run ruff format . ../evals && uv run ruff check . ../evals && uv run pyright
uv run pytest tests/unit                       # no database needed
```

Integration tests need a database whose name ends in `_test`, because they erase its contents:

```bash
docker compose exec db createdb -U sentinel sentinel_test       # once
export SENTINEL_TEST_DATABASE_URL="postgresql+psycopg://sentinel:<password>@localhost:5432/sentinel_test"
uv run pytest
```

The page is in `frontend/`. With Node 26: `npm ci`, then `npm run check`, `npm test` and `npm run dev`. The browser tests need only Docker:

```bash
docker compose -f frontend/e2e/compose.yaml run --build --rm tests
docker compose -f frontend/e2e/compose.yaml down
```

The simulated company is a separate project in `demo/`, with the same commands. Its live tests start each fault in the running stack and take a few minutes:

```bash
uv run pytest                # fast, needs nothing running
uv run pytest tests/live     # needs the simulated company running
```

## Documents

- [ARCHITECTURE.md](ARCHITECTURE.md): design, technology choices, database and security
- [PROJECT_PLAN.md](PROJECT_PLAN.md): scope, roadmap and costs
- [PROGRESS.md](PROGRESS.md): what is done and what is next
- [docs/demo.md](docs/demo.md): how to show it in ten minutes, and what not to claim
- [docs/learning/phase-8-evaluation.md](docs/learning/phase-8-evaluation.md): guided tour of how the diagnosis is measured, and of every mistake in the final test
- [docs/learning/phase-1.md](docs/learning/phase-1.md): guided tour of the backend, with interview questions
- [docs/learning/phase-2.md](docs/learning/phase-2.md): guided tour of the simulated company and its faults
- [docs/learning/phase-3-login.md](docs/learning/phase-3-login.md): guided tour of login and roles
- [docs/learning/phase-3-ops-control.md](docs/learning/phase-3-ops-control.md): guided tour of the operations service
- [docs/learning/phase-3-evidence.md](docs/learning/phase-3-evidence.md): guided tour of evidence from metrics and logs
- [docs/learning/phase-3-runbooks.md](docs/learning/phase-3-runbooks.md): guided tour of runbooks and search
- [docs/learning/phase-3-investigations.md](docs/learning/phase-3-investigations.md): guided tour of the worker and stored evidence
- [docs/learning/phase-3-diagnosis.md](docs/learning/phase-3-diagnosis.md): guided tour of the AI diagnosis and its checks
- [docs/learning/phase-3-repairs.md](docs/learning/phase-3-repairs.md): guided tour of approval, repair and measurement
- [docs/learning/phase-3-report.md](docs/learning/phase-3-report.md): guided tour of the written incident report
- [docs/learning/phase-5-limits.md](docs/learning/phase-5-limits.md): guided tour of the limits and of the cloud provider that stays off
- [docs/learning/phase-5-api-faults.md](docs/learning/phase-5-api-faults.md): guided tour of the faults that make bookings fail, and of two more repairs
- [docs/learning/phase-6-web.md](docs/learning/phase-6-web.md): guided tour of the web page
- [docs/learning/phase-9-security.md](docs/learning/phase-9-security.md): guided tour of the security review, and of what it found
- [docs/BRIEF.md](docs/BRIEF.md): the original brief
