# Sentinel AI

An IT incident investigation platform that diagnoses faults in a simulated company, cites its evidence, and carries out allowlisted fixes after human approval. It is a portfolio project, so it must be understandable, measurable and honest about its limits.

## Start of every session

1. Read [PROGRESS.md](PROGRESS.md) for the current state and next task.
2. Read the relevant part of [ARCHITECTURE.md](ARCHITECTURE.md) and [PROJECT_PLAN.md](PROJECT_PLAN.md).
3. Inspect the existing code before changing it.

The plan and architecture are accepted. Record any departure from them in PROGRESS.md.

## Rules that must not be broken

- Model output is untrusted. Validate it before use.
- Never execute model-generated commands. Actions come only from the allowlisted catalogue.
- The backend enforces approval, bound to the exact action, target and parameters.
- Verification uses independent measurements and never a model.
- No component gets Docker daemon access or an unrestricted shell.
- Scenario answers never reach the investigation workflow, its prompts or the platform images.
- External model providers stay off unless explicitly enabled.
- Never commit secrets, and never invent results. Label simulated data.
- Ask before spending money, creating cloud resources or changing the operating system.

## Working method

- Build one milestone at a time in small, reviewable changes.
- **Before an important component**, explain what it is, why it is needed, how it works, the alternatives and what an interviewer might ask.
- **Afterwards**, give a summary, the important files, how to run and test it, expected behaviour, ways it can fail, concepts to learn, three interview questions and one exercise.
- Leave small, meaningful pieces for the developer to write.
- Challenge weak decisions and explain the trade-off.
- Update PROGRESS.md after each milestone. Mark work complete only when its acceptance criteria are met, and separate implemented, tested, planned and unverified.

## Conventions

- Python 3.13, managed by uv. Type hints throughout, checked by Pyright. Formatted and linted by Ruff.
- Modules follow the layout in ARCHITECTURE.md section 12. Business rules live in services, not in route handlers or workflow steps.
- Schema changes go through migrations.
- Never hold a database transaction open during a model or network call.
- Tests cover failures as well as successes, and the main suite runs without a model or API key. Never weaken a valid test to make it pass.
- Documentation uses Australian English.

## Commands

Run from `backend/`, or from `demo/` for the simulated company. [README.md](README.md) explains the test database.

| Task | Command |
|---|---|
| Install | `uv sync` |
| Format, lint, types | `uv run ruff format .`, `uv run ruff check .`, `uv run pyright`. In `backend/`, add `../evals` to both Ruff commands. |
| Unit tests | `uv run pytest tests/unit` |
| All tests | `uv run pytest` with `SENTINEL_TEST_DATABASE_URL` set |
| New migration | `uv run alembic revision --autogenerate -m "description"` |
| Run the platform (from the root) | `docker compose up --build --detach --wait` |
| Run the simulated company (from the root) | `docker compose -f compose.demo.yaml up --build --detach --wait` |
| Score the development cases (from the root, Ollama running) | `evals/run.sh` |
| Live fault tests (from `demo/`, stack running) | `uv run pytest tests/live` |
