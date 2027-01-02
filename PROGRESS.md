# Progress

**Last updated:** 2 January 2027
**Current phase:** the end of Phase 8 and Phase 9. Everything in version 1 is built except one repair that is left for the developer (`quarantine_message`). What remains is measuring: the twenty new cases are being recorded, then the searches are compared, and then the held-out cases are scored once. The diagnosis can still be wrong.
**Branches:** each is built on the one before it: `evaluation`, `incident-report`, `retrieval`, `model-limits`, `api-faults`, `web`, `security-review`. The first three are on GitHub. None is merged.
**Repository:** <https://github.com/MZ2839/sentinel-ai> (public)
**Project location:** `~/projects/sentinel-ai` in WSL (Ubuntu). The OneDrive copy is out of date and should not be edited.

## Phase 1 acceptance criteria

| Criterion | State |
|---|---|
| `docker compose up` gives a healthy API and database | Tested |
| Every valid state transition accepted, every invalid one rejected | Tested |
| Migrations run up and down, and match the models | Tested on PostgreSQL 18 |
| CI passes | Passed on 26 December 2026, [first run](https://github.com/MZ2839/sentinel-ai/actions/runs/51880101141) |

## Phase 2 acceptance criteria

| Criterion | State |
|---|---|
| Each fault can be started, seen in metrics and logs, and reset automatically | Tested live for all three |
| Resetting returns metrics to baseline | Tested live for all three |
| The AI-facing components cannot see the injected cause | Tested live for logs, metrics and network access. A unit test checks the model's question for all three faults. |

The first three faults are the whole queue-backlog family: worker paused, malformed message, traffic surge.

## Phase 3 steps

The acceptance criteria are the five MVP conditions in [PROJECT_PLAN.md](PROJECT_PLAN.md) section 4.

| Condition | State |
|---|---|
| 1. Works five times in a row from a clean start with a real local model | **Partly met.** Five of five were diagnosed, repaired and resolved on 29 December 2026. The plan's description also ends with a written report. That is built since 31 December 2026 and was not part of those five runs, so they have to be repeated with it. |
| 2. Every claim in the diagnosis links to stored evidence | Met for each cause: an answer that cites nothing, or something that does not exist, is refused. Nothing checks that the wording of an explanation agrees with what it cites. |
| 3. Execution without a valid approval is refused by the backend | Tested |
| 4. Not resolved if the worker is resumed but the queue does not drain | Tested, and seen live |
| 5. The test suite passes with no model and no API key | Tested |

| Step | State |
|---|---|
| 1. Login and roles | Merged. See [the guide](docs/learning/phase-3-login.md). |
| 2. `ops-control`, which can resume the worker | Merged. See [the guide](docs/learning/phase-3-ops-control.md). |
| 3a. Evidence from metrics and logs | Merged. See [the guide](docs/learning/phase-3-evidence.md). |
| 3b. Runbooks, and search over them | Merged. See [the guide](docs/learning/phase-3-runbooks.md). |
| 3c. Evidence stored with each investigation | Merged. Tested in real containers with a healthy system and with all three faults live. See [the guide](docs/learning/phase-3-investigations.md). |
| 4. AI diagnosis with checked citations | Merged. **Not reliable**: 1 of 3 different live faults, and misled by traces of an earlier fault. See [the guide](docs/learning/phase-3-diagnosis.md). |
| 5. Approval, action and measured verification | Merged. Tested live. See [the guide](docs/learning/phase-3-repairs.md). |
| 6. Written incident report | Implemented and tested with a database and in a browser. Not merged, and not yet read at the end of a live repair with the real model. See [the guide](docs/learning/phase-3-report.md). |

## Phase 4 acceptance criteria, search

| Criterion | State |
|---|---|
| Keyword, vector and hybrid search compared on one labelled query set | Done on 2 January 2027 with 42 questions. In the first three: keyword 26, vector 31, hybrid 29. |
| The choice is recorded with its numbers, even if the simplest wins | Done. The simplest won: keyword search stays, by the rule that was written first. Vector search is much better for questions in other words and much worse for incidents. See [evals/retrieval/README.md](evals/retrieval/README.md). |

## Phase 6 acceptance criteria, web page

| Criterion | State |
|---|---|
| An investigation can be launched, watched live, approved and read in the browser | Tested in a real browser, with a prepared answer in place of the AI |
| An end-to-end test covers it | Six browser tests, also a CI job. That job has never run on GitHub, because the branch is not pushed. |

See [the guide](docs/learning/phase-6-web.md).

## Phase 7 acceptance criteria

| Criterion | State |
|---|---|
| Each limit (time, calls, tokens, cost) stops a run cleanly | Tested, with a stand-in for the model. Tokens are also tested with a database. |
| Changing provider is a configuration change | Tested with a stand-in for Anthropic's servers. **Never tried with a real key.** |
| External providers are refused unless enabled | Tested |
| Three more faults, and two more repairs | Tested live: each fault appears, is distinct, resets, and is repaired if it has a repair. Not yet tried with the AI model. |

See the guides to [the limits](docs/learning/phase-7-limits.md) and to [the faults](docs/learning/phase-7-api-faults.md).

## Phase 8 acceptance criteria, evaluation

| Criterion | State |
|---|---|
| One command runs all cases from recorded evidence and writes a results file with the configuration used | Met for all forty cases |
| A no-retrieval baseline and a rules-only baseline have been run | Met on all forty cases |
| Held-out cases run once on the final configuration, with confidence intervals and a written failure analysis | Met on 2 January 2027. 16 of 20 (58% to 92%), against 9 for the rules. [Every mistake is explained](docs/learning/phase-8-evaluation.md#what-the-held-out-cases-showed). |

The answers were written by Claude at the developer's request, before any scoring, and read again by Claude on 31 December 2026. No second person has checked them. See [evals/README.md](evals/README.md) and [the guide](docs/learning/phase-8-evaluation.md).

## Phase 9 acceptance criteria, security and documentation

| Criterion | State |
|---|---|
| Threat model reviewed against the code | Reviewed by measuring and by a separate AI agent, and never by a person with security experience. Twelve problems are fixed and tested. What is left is listed in [ARCHITECTURE.md](ARCHITECTURE.md#11-security). See [the guide](docs/learning/phase-9-security.md). |
| A new developer can start the project from the README alone | Tried on 2 January 2027 in a fresh copy, by Claude and not by a new developer. Every command worked, from making `.env` to the worker and the test suites. Names and ports were changed, because the usual ones were in use. The images and libraries came from this computer's cache. |

## Test results

[docs/test-history.md](docs/test-history.md) has every run, newest first.

## Machine setup

| Item | State |
|---|---|
| WSL 3.0.5, Ubuntu 26.04, Docker Desktop 4.103.0, Git, uv | Working |
| Test database `sentinel_test` | Created |
| Pushing to GitHub | Working, with a deploy key limited to this repository |
| Demo passwords and the operations token in `.env` | Added, randomly generated |
| Docker commands inside Ubuntu | Working. Docker Desktop connects to the default WSL distribution, which is Ubuntu. |
| Ubuntu password for `sudo` | Not set. From Windows: `wsl -d Ubuntu -u root passwd manue` |
| Ollama 0.40.26 on Windows, with `ministral-3:14b` (9.1 GB) | Working. Cloud features are off (`OLLAMA_NO_CLOUD=1`). It listens on this computer only, and containers reach it through `host.docker.internal`. It starts with Windows. |
| Node | Not installed, and not needed: the page is built and tested in containers. |
| `embeddinggemma` in Ollama | Added on 2 January 2027 for the search comparison |

## Where work stopped

The last branch is `security-review`, in the worktree `sentinel-ai-report`. A second worktree, `sentinel-ai-recording`, only exists for the recording and can be removed afterwards.

## Next steps

1. Developer exercises: the incident summary endpoint in [docs/learning/phase-1.md](docs/learning/phase-1.md), the oldest-message metric in [docs/learning/phase-2.md](docs/learning/phase-2.md), disabling an account in [docs/learning/phase-3-login.md](docs/learning/phase-3-login.md), and `quarantine_message` in [docs/learning/phase-3-ops-control.md](docs/learning/phase-3-ops-control.md). The last one is needed for v1. A fifth, a metric for worker restarts, is in [docs/learning/phase-3-evidence.md](docs/learning/phase-3-evidence.md).
2. **Developer:** read the eight answers that [evals/README.md](evals/README.md) calls open to argument before the held-out cases are scored. Claude has decided them for now, and a person who did not write them would be a better judge.
3. Save the new recordings, and compare the searches by the rule that is already written.
4. Score all twenty development cases, settle the final version, and score the held-out cases once. Small gains may be luck, because five versions have already been compared on the same ten cases.
5. Decide what the model is for. Rules could answer first, with the model for what they do not know. The three API faults, which have no rule, are the first fair evidence for that.
6. Repeat the five live runs of a paused worker and read the report at the end of each. This completes the MVP.
7. Start the project from a fresh copy with the README alone.

## Decisions

On 26 December 2026 the developer left the open decisions to the recommendations in [PROJECT_PLAN.md](PROJECT_PLAN.md): 120-hour first version, WSL2, React with Vite, and LangGraph for the investigation only. Weekly hours are assumed to be 12.

Changed during Phase 1:

- The `users` table moves to Phase 3 and arrives with login, because nothing uses it earlier. Until then the API listens only on the local computer.
- Transition rules record who may make each move, so an API client cannot skip approval.
- A database trigger makes timelines append-only. Permissions alone would not stop the table's owner.

Changed during Phase 2:

- The fault injector publishes no port and is controlled by a command inside its container. The architecture had the API calling it. Testing showed that any container could reach a published port through `host.docker.internal`. The simulation lab (Phase 6) will need an authenticated route.
- `ops-control` moves to Phase 3, where the first approved action uses it.
- `parcels-web` waits until a fault needs it. Simulated customers call the API directly.
- Scenario IDs are codes such as `kp-q1`, because names such as `worker_paused` are also valid diagnoses and would confuse the leak test.

Changed during Phase 3:

- Development starts with `ministral-3:14b`, chosen by the developer, and not with `qwen3.5:9b`. It leaves less memory for context. The evaluation will still compare models.
- Accounts and login live in their own `auth` module and not in `core`, because they have tables and rules of their own.
- `users` gains a name, so that timelines can show who made a change without showing an email address.
- `ops-control` needs a token as well as its own network. The architecture relied on separate credentials and networks without saying how callers prove who they are.
- `ops-control` starts with one action. The others arrive with the faults that need them.
- Step 3 is split into three parts, so that each can be reviewed alone.
- Runbooks are searched with the incident report and the unusual evidence together, not with the report alone. This means that metrics and logs must be collected first.
- The worker is behind the Compose profile `investigate`, because Docker will not start a container on a network that does not exist yet.
- `evidence` has no content hash, because a trigger already blocks changes.
- LangGraph is left out, as agreed with the developer. The investigation makes one model call, with no classification or planning step, so plain Python is enough. It is reconsidered if the model can ask for more evidence.
- Ollama is called through its own API, because the OpenAI-compatible one cannot set the context size and the default on this card is 4,096 tokens.
- The model provider returns text and the caller validates it, so that refused answers are recorded and counted.
- The model is not asked for quotations, because each piece of evidence is short.
- A supported diagnosis needs an unusual metric and a log line, not any two sources. Runbooks never count.
- `model_calls` belongs directly to an investigation. The tables for steps and tool calls wait until the model can ask for more evidence.
- The model does not choose the repair, as agreed with the developer. The architecture had it pick an action and parameters. A fixed table from cause to action does this, because the model has already chosen the cause and each cause has at most one repair.
- A supported diagnosis without a permitted repair is escalated, as the architecture said. Until step 5 it stayed in Investigating.
- `remediation_requests` has no hash column. The hash is worked out from the row each time, so it cannot disagree with it. The approval keeps its own copy.
- An execution can also end as `refused` or `unknown`, and a repair that changed nothing is not verified.
- The written incident report contains no summary by a model. The architecture had one. Nothing could check its sentences, and the first section already says how the incident ended.
- The report is not stored. It is written again each time from records that cannot be edited.
- `audit_log` arrives with login and not later, because the limit on failed logins counts its entries.

Changed during Phase 7:

- An investigation that reaches a limit ends as `limit_reached` and not as inconclusive, so that the reason can be seen. Running out of time used to look like refused answers.
- Anthropic's official library is used. Automatic retries are off, because they could pass the time limit and would not be counted.
- Anthropic can let another model answer when the first one declines. That is not used, because a result has to belong to one known model.

Changed during Phase 8a:

- The baseline in which the model sees only the report is not built. The rules refuse any cause without evidence, so it could never give one.
- Development cases come mostly from faults that have already happened, read back from Prometheus and Loki. Held-out cases are all new.
- The held-out set has one situation that development does not, `held-10`, in which waiting emails are deleted. It needs no new fault, because a reset really does delete them.

Changed during Phase 7, second part:

- The new repairs are `restart_api` and `roll_back_configuration`. The address service of another company has no repair, so a person takes over.
- The API restarts itself when the repair service asks through Redis. Nothing was given access to Docker.
- `kp-a3` is only in the held-out half, so that one fault is never tuned for.

Changed during Phase 6:

- The simulation lab page is not built. The plan allowed cutting it first, and the faults can be started with one command. An authenticated route to the fault injector would have been needed.
- The worker's job queue is a PostgreSQL table of our own and not Procrastinate, which the architecture still listed.

Changed during Phase 9:

- The platform's containers cannot change their own files and have limits for memory, processes and CPU. The databases are not included, because their images start as root.
- Sign-in attempts for one email wait for each other, and only four passwords are checked at a time. nginx limits how many arrive.
- `.env.example` has no passwords any more. A command in the README fills in random ones. An `.env` that exists keeps working.
- A restart is refused when the API does not take the request, and the request is withdrawn.

## Not yet verified

- Why the same question can get a different answer. It seems to depend on what the model was asked before, and something that Ollama keeps between questions is a guess.
- How much the wording of a report matters. `dev-03` uses new words for a moment close to one that the model got wrong live, and this time it was right.
- Anything about Anthropic's models: whether the real service accepts our requests, how well they diagnose and what they really cost.
- How accurate the diagnosis is on cases that nobody has tuned for.
- What the AI model makes of the three API faults. No model has seen them yet.
- Whether leftovers from a repaired fault caused the live errors. The trials of a paused worker suggest it. The other two faults have not been tried live from a clean start.
- A repair that ends as `failed` or `unknown` has been tested only automatically, and not in the running stack.
- Why `kp-q2` is called `worker_stopped`. The worker writes a log event with that same name, which may be the reason.
- The live fault tests do not run in CI.
- How well runbook search works in general. It has been measured on three similar cases, with runbooks and faults by the same author.
- Each fault has one recording, from one moment. How the evidence looks at other times is tested only with made-up readings.
- Some AWS prices are estimates (marked in the plan).
- Whether Amazon RDS supports PostgreSQL 18 with pgvector 1.0.
