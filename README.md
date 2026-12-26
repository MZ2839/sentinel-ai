# Sentinel AI

Sentinel AI investigates IT incidents in a small simulated company. It gathers evidence from logs, metrics and runbooks, explains the likely cause with citations, proposes a fix from a fixed list, and acts only after a person approves. It then measures whether the fix worked.

> **Status: early development.** The incident API and the simulated company work. The AI investigation and the web interface are planned and not built yet. See [PROGRESS.md](PROGRESS.md).

## Run it

You need Docker. From this folder:

```bash
cp .env.example .env        # then change the passwords inside
docker compose up --build --detach --wait
```

Open <http://localhost:8000/docs> to try the API. There is no login yet, so it only accepts connections from your own computer.

```bash
curl -X POST localhost:8000/api/v1/incidents -H "Content-Type: application/json" \
  -d '{"title": "Delayed notifications", "description": "No emails since 9 am.", "service": "notifier-worker"}'
```

Stop it with `docker compose down`. Adding `--volumes` also erases the data.

## Break the simulated company

Kookaburra Parcels is a fictional company with its own services, metrics and logs. It runs separately:

```bash
docker compose -f compose.demo.yaml up --build --detach --wait
docker compose -f compose.demo.yaml exec fault-injector fault status
docker compose -f compose.demo.yaml exec fault-injector fault start kp-q1
docker compose -f compose.demo.yaml exec fault-injector fault reset
```

Watch the effect in Prometheus at <http://localhost:9090> by graphing `notification_queue_depth`. [scenarios/](scenarios/README.md) explains each fault. All of its data is simulated.

## Develop

You need [uv](https://docs.astral.sh/uv/), which installs the right Python version. From `backend/`:

```bash
uv sync
uv run ruff format . && uv run ruff check . && uv run pyright
uv run pytest tests/unit                       # no database needed
```

Integration tests need a database whose name ends in `_test`, because they erase its contents:

```bash
docker compose exec db createdb -U sentinel sentinel_test       # once
export SENTINEL_TEST_DATABASE_URL="postgresql+psycopg://sentinel:<password>@localhost:5432/sentinel_test"
uv run pytest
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
- [docs/learning/phase-1.md](docs/learning/phase-1.md): guided tour of the backend, with interview questions
- [docs/learning/phase-2.md](docs/learning/phase-2.md): guided tour of the simulated company and its faults
- [docs/BRIEF.md](docs/BRIEF.md): the original brief
