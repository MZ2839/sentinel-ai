# Progress

**Last updated:** 28 December 2026
**Current phase:** Phase 3, the first complete investigation. Steps 1 to 3 are merged. A runbook that is current but wrong is on the branch `wrong-runbook`.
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
| The AI-facing components cannot see the injected cause | Tested live for logs, metrics and network access. The prompts do not exist yet, so scanning them is a Phase 3 task. |

The first three faults are the whole queue-backlog family: worker paused, malformed message, traffic surge.

## Phase 3 steps

The acceptance criteria are the five MVP conditions in [PROJECT_PLAN.md](PROJECT_PLAN.md) section 4. None is met yet.

| Step | State |
|---|---|
| 1. Login and roles | Merged. See [the guide](docs/learning/phase-3-login.md). |
| 2. `ops-control`, which can resume the worker | Merged. Sentinel does not call it yet. See [the guide](docs/learning/phase-3-ops-control.md). |
| 3a. Evidence from metrics and logs | Merged. See [the guide](docs/learning/phase-3-evidence.md). |
| 3b. Runbooks, and search over them | Merged. See [the guide](docs/learning/phase-3-runbooks.md). |
| 3c. Evidence stored with each investigation | Merged. Tested in real containers with a healthy system and with `kp-q1` live. The other faults were tested with recordings. See [the guide](docs/learning/phase-3-investigations.md). |
| 4. AI diagnosis with checked citations (needs Ollama) | Planned |
| 5. Approval, action and measured verification | Planned |

## Test results

28 December 2026, a runbook that is current but wrong:

- `notifier-emails-stopped` tells people to restart the worker, which does not end a pause. It was written once and not adjusted to suit the search. Claude wrote it at the developer's request, so this exercise was not done by the developer.
- All 310 platform tests still pass. The search returns the wrong page for all three faults, and ranks it above the needed one for `kp-q1` and `kp-q2`.
- The needed runbooks moved from 3rd, 5th and 2nd of 11 to 4th, 6th and 2nd of 12. Six are returned, so `kp-q2` now has nothing to spare: one more similar page could push out the one it needs.

27 December 2026, local model on the RTX 5070 Ti, called from the worker's container:

- `ministral-3:14b` in Ollama 0.40.26, with a context of 16,384 tokens, ran entirely on the GPU. It added about 12 GB, which left 3 GB free.
- The first call took 62 seconds, of which 33 were loading the model. The next four took about 2.5 seconds each, at 85 tokens a second. Ollama unloads a model after five idle minutes, so this wait will return.
- Given the stored evidence from the live `kp-q1` investigation (2,652 tokens with the instructions), all five answers matched the schema, cited only evidence that exists and named the right cause. This is not a measure of accuracy: it is one easy case asked five times, with a trial prompt and a list of 10 causes, and one log line nearly states the answer.

27 December 2026, first investigation of a live fault:

- 310 platform tests passed after the correction below: 219 unit and 91 integration. Ruff and Pyright (strict): no errors.
- `kp-q1` was investigated once in real containers, 100 seconds after it started. It took under two seconds and gave 25 items of evidence, about 8,300 characters. What to expect was written down first.
- As expected: email rate lower, email delay missing, queue higher, every other metric usual, and one new `consumption_paused` line. The runbook `notifier-pausing` came 3rd of 6. Nothing mentioned the simulation.
- Not as expected: the evidence said the email rate was first unusual at 11:02:01, but the fault started at 11:04:50. One low reading, which recovered at once, was taken as the start. The recordings did not show this. It is now corrected: with the readings from that fault, the evidence says 11:05:16.
- A healthy investigation just before it found every metric usual. Its only unusual items were four log lines from faults an hour earlier.
- After the reset, all six baseline conditions held again.
- The local database was upgraded from migration 0001 to 0005. It held no incidents, so this did not test upgrading real data.

27 December 2026, investigations:

- 306 platform tests passed: 215 unit and 91 integration. Ruff and Pyright (strict): no errors.
- Found in review: a log line containing a NUL character could not be saved, and the investigation stayed on "running" until it was called interrupted. Such characters are now replaced, and any failed save ends the investigation at once. This was tested with the test database and not in containers.
- Tried in real containers with temporary databases, reading the running simulated company while it was healthy: 38 items of evidence, about 9,000 characters, in under a second.
- With Prometheus unreachable, the investigation failed and named the source. With the simulated company's network missing, Sentinel still started without the worker.
- 14 log items were marked as unusual on that healthy system, because faults had been tested on it within the last 70 minutes. All of them correctly said that the lines had stopped.

27 December 2026, runbooks and search:

- 289 platform tests passed: 212 unit and 77 integration. Ruff and Pyright (strict): no errors.
- First run, searching with the incident report alone as designed: none of the three needed runbooks was found. The expected runbooks were not changed. The search now also uses unusual metrics and log lines, and all three are found.
- The needed runbooks came 3rd, 5th and 2nd of 11, and six are returned. A trial with one more similar runbook moved the 5th to 6th, so there is little to spare.
- Tried in real containers with temporary databases: runbooks load at start, loading again changes nothing, and with a badly written runbook the API still starts while `docker compose up` reports the error.

27 December 2026, evidence from metrics and logs:

- 252 platform tests passed: 197 unit and 55 integration. Ruff and Pyright (strict): no errors.
- Recordings were made of a healthy system and of each fault, about 90 seconds after it started. The expected findings were written first.
- On the first run, 11 of the 13 recording tests passed. The other two found a real error: just after emails stopped, one old reading was averaged alone and the email delay was called usual. The code was corrected and the expected findings were not changed.
- A second set of recordings, made 35 seconds later and not kept, gave the expected email delay for `kp-q1` and `kp-q2`.

27 December 2026, operations service:

- 37 unit tests passed for the simulated company. Ruff and Pyright (strict): no errors.
- 7 live tests passed in 4 minutes 24 seconds. The network tests were then made faster and passed again.
- First repair: `kp-q1` was started, the worker was resumed through `ops-control`, and every baseline measurement recovered without a reset.
- Wrong repair, tried by hand: the same action during `kp-q2` was accepted, reported no change, and the queue grew from 39 to 82 in about 15 seconds.

26 December 2026, login and roles:

- 203 platform tests passed: 148 unit and 55 integration. Ruff and Pyright (strict): no errors.
- Tried by hand in the real container with a temporary database: create an account, sign in, report an incident, sign out. Upgrading a database that already held an incident worked, and that incident shows no reporter.

26 December 2026, simulated company:

- 24 unit tests passed. Ruff and Pyright (strict): no errors.
- 5 live tests passed in 3 minutes 9 seconds, once, from empty volumes. The two telemetry tests passed again after a check was added to one of them.
- For each fault, starting it, seeing every symptom, resetting it and returning to baseline took 50 to 70 seconds in total.
- While each fault was active, the symptoms of the other two did not all hold.

26 December 2026, platform, Ubuntu 26.04, Python 3.13.18, PostgreSQL 18.7 in Docker:

- 134 unit tests and 21 integration tests passed
- Ruff and Pyright (strict): no errors
- With the database stopped, `/health/live` returned 200 and `/health/ready` returned 503. After it restarted, the API was ready in 0.3 seconds and existing data was intact.
- All five Mermaid diagrams in ARCHITECTURE.md render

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
| Node | Not installed. Needed in Phase 6. |

## Next steps

1. Developer exercises: the incident summary endpoint in [docs/learning/phase-1.md](docs/learning/phase-1.md), the oldest-message metric in [docs/learning/phase-2.md](docs/learning/phase-2.md), disabling an account in [docs/learning/phase-3-login.md](docs/learning/phase-3-login.md), and `quarantine_message` in [docs/learning/phase-3-ops-control.md](docs/learning/phase-3-ops-control.md). The last one is needed for v1. A fifth, a metric for worker restarts, is in [docs/learning/phase-3-evidence.md](docs/learning/phase-3-evidence.md).
2. Review and merge the pull request for `wrong-runbook`.
3. Phase 3, step 4: AI diagnosis with checked citations. Ollama and the model are ready. Set the context size in each request, because Ollama's default on this card is only 4,096 tokens and its OpenAI-compatible API cannot change it.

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
- The tables for steps, tool calls and model calls wait for step 4. `evidence` has no content hash, because a trigger already blocks changes.
- `audit_log` arrives with login and not later, because the limit on failed logins counts its entries.

## Not yet verified

- Token use per investigation is an assumption.
- Live investigations of `kp-q2` and `kp-q3`. `kp-q1` has been investigated live once.
- Whether traces of a repaired fault mislead the diagnosis. They stay in the evidence for about 70 minutes.
- The live fault tests do not run in CI.
- How well runbook search works in general. It has been measured on three similar cases, with runbooks and faults by the same author.
- Each fault has one recording, from one moment. How the evidence looks at other times is tested only with made-up readings.
- Some AWS prices are estimates (marked in the plan).
- Whether Amazon RDS supports PostgreSQL 18 with pgvector 1.0.
