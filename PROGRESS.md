# Progress

**Last updated:** 31 December 2026
**Current phase:** Phase 8a, evaluation. The runner, the scorer and two baselines are built on the branch `evaluation`. On the ten development cases, simple rules got 10 right and the full version 5. After changes to the evidence and to the checks, the full version gets 7. The held-out cases are not recorded. All five steps of Phase 3 are merged. A paused worker is handled from the report to a measured recovery. The written incident report is built on the branch `incident-report` and not merged. The first part of Phase 7, limits and a cloud provider that stays off, is built on the branch `model-limits` and not merged. The diagnosis can still be wrong.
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
| 6. Written incident report | Implemented and tested with a database. Not merged, and not yet tried in the running stack. See [the guide](docs/learning/phase-3-report.md). |

## Phase 8a acceptance criteria

| Criterion | State |
|---|---|
| One command runs all cases from recorded evidence and writes a results file with the configuration used | **Partly met.** It works for the ten development cases. The ten held-out cases have no recordings yet. |
| A no-retrieval baseline and a rules-only baseline have been run | Met on the development cases |

| Step | State |
|---|---|
| 1. Twenty cases, half of them kept aside | Written. See [evals/README.md](evals/README.md). |
| 2. The right answer for each case | Written by Claude at the developer's request, before any scoring, and read again by Claude on 31 December 2026. No second person has checked them. |
| 3. Recordings | Development: done. Held out: not made. They need 6 hours 51 minutes, unattended. |
| 4. Runner, scorer and baselines | Implemented and tested. Not merged. See [the guide](docs/learning/phase-8-evaluation.md). |

## Phase 7 acceptance criteria

| Criterion | State |
|---|---|
| Each limit (time, calls, tokens, cost) stops a run cleanly | Tested, with a stand-in for the model. Tokens are also tested with a database. |
| Changing provider is a configuration change | Tested with a stand-in for Anthropic's servers. **Never tried with a real key.** |
| External providers are refused unless enabled | Tested |
| Three more faults | Not started |

See [the guide](docs/learning/phase-7-limits.md).

## Test results

31 December 2026, limits and the second provider:

- 680 platform tests passed: 520 unit and 160 integration. Ruff and Pyright (strict): no errors.
- 40 parts of the new code were broken one at a time in a copy. The tests noticed 34. Tests were added for the other six, and then all 40 were noticed.
- The first version of the redaction let 13 of the examples tried through, such as `DB_PASSWORD=`, and its time grew with the square of the length of a word. Both are fixed and tested. The longest report that is accepted would have taken 0.1 seconds.
- Redaction changes nothing in the questions for the ten development cases or in the runbooks.
- Nothing was sent to Anthropic and nothing was spent.

31 December 2026, the written incident report:

- 592 platform tests passed: 434 unit and 158 integration. Ruff and Pyright (strict): no errors.
- 16 parts of the report code were broken one at a time in a copy. The tests noticed 15. Counting accepted answers as refused was missed, a test was changed, and then all 16 were noticed.
- Reports were written for the five incidents in the development database, read only. None of those was resolved. The one that was read in full had a wrong diagnosis, and it is quoted with the warning that "supported" does not mean right.
- Not tried yet: the report at the end of a live repair, through the running API.

31 December 2026, a second reading of the answers, before any held-out case was scored:

- **No main answer changed.** The developer left the open questions to Claude, which also wrote the answers, so this is not an independent check.
- `dev-10` now also accepts `messages_lost`. The report asks whether anything is still wrong, and several hundred emails really were deleted. **This label was changed after the case had been scored**, on the developer's instruction to do what is best, because its reason overlooked that question. No saved score changes, because no answer in any results file named that cause first.
- The rule for choosing an answer contradicted two of them. It asked for the cause of what the report describes, which for `dev-09` and `held-05` is a pause that has ended. It now asks what is still wrong. Both answers stay `none`.
- The report of `held-02` said that a customer waited three minutes. Four minutes into that surge, the longest finished wait is about two, so the report now says two. Its evidence is not affected.

30 December 2026, a change to the checks, scored on the development cases:

- A second or third suggestion that repeats a cause or has nothing in support is dropped, and no longer refuses the whole answer. The leading cause must still pass every check, and invented evidence anywhere is still refused.
- **6 of 10 with evidence changes A and B, and 7 of 10 with A alone.** Single answers: 18 and 22 of 30. Nothing was refused in either. The prediction, written first, was 6 for both. [A and B](evals/results/2026-12-30T065815Z-development.md), [A](evals/results/2026-12-30T070204Z-development.md).
- All three paused workers are right in every repeat. Still wrong with A alone: one of the two bad messages, the surge after other faults, and the pause that is over. All three are `supported`.
- Change B shows no benefit. Over both rounds, the bad-message cases were right in 5 of 12 answers with A alone and in none of 12 with A and B. That is a hint and not a proof. **It was removed.** The code is now identical to the version that scored 7, so it was not scored again.
- The rules still get 10 of 10, and the full version has not been right on any case that they got wrong.
- 554 platform tests passed after the removal: 399 unit and 155 integration. Ruff and Pyright (strict): no errors. Eight parts of the check were broken one at a time in a copy, and the tests noticed all eight.

30 December 2026, two changes to the evidence, scored on the development cases:

- **No improvement: 5 of 10 before, 5 with change A and 5 with changes A and B.** The predictions, written first, were 5, 6, and 6 or 7. Single answers: 15, 17 and 15 of 30. [Before](evals/results/2026-12-30T061509Z-development.md), [A](evals/results/2026-12-30T061938Z-development.md), [A and B](evals/results/2026-12-30T062442Z-development.md).
- Change A: a line is unusual if it is recent and rare, or if it has stopped. An error is unusual only while it still happens. Change B: each kind of line says how long ago the newest was, and a recovering metric says since when. The prompt and the labels were not changed.
- Change A stopped the model from blaming an old crash: `dev-04` went from wrong three times to right three times.
- **The checks now refuse good answers.** Refusals rose from 2 to 15 and 12. All were for naming a cause twice or for a cause with nothing in support, and none for invented evidence. With both changes `dev-04` got no answer in any repeat. Asked once more by hand, all three refused answers named the right cause first.
- **Repeats must be shuffled.** `dev-02` was refused three times in [a first try of change A](evals/results/2026-12-29T101632Z-development.md) and answered correctly when asked alone. Every repeat had used the same order, which hid this. The runner now shuffles. Measured again, the old evidence still gets 5 of 10.
- 554 platform tests passed: 399 unit and 155 integration. Ruff and Pyright (strict): no errors. 12 parts of the evidence code were broken one at a time in a copy. The tests noticed 11, one test was added, and then all 12 were noticed.

29 December 2026, first scored run, [ten development cases](evals/results/2026-12-29T093448Z-development.md):

- **Rules 10 of 10, model without runbooks 4 of 10, full version 5 of 10.** The prediction, written first, was 9 or 10 for the rules and about 5 for the full version. The rules were written by someone who knew the faults.
- Of the five cases that the full version got wrong, two blamed a fault that was over (`dev-04`, `dev-08`), two missed the bad message (`dev-05`, `dev-06`), and one gave a cause for a system that had recovered (`dev-09`). All five were `supported`. In the four that were faults, the right cause was second.
- Two of its five wrong answers, `dev-08` and `dev-09`, were `worker_paused`, so a person would have been asked to approve a repair that changes nothing.
- The model never answered `unknown` in 60 tries. The two healthy cases that count as right were saved by the rule in `judge`.
- One mark is arguable. In `dev-09` the model explained the earlier pause correctly, and the label is `none`. It was not changed after the scores were seen.
- Each case was asked three times. The full version repeated itself exactly. Without runbooks, the first answer always differed in wording from the other two, and once in its cause.
- 530 platform tests: 375 unit and 155 integration. Ruff and Pyright (strict): no errors. 15 parts of the evaluation code were broken one at a time in a copy. The tests noticed 13, two tests were added for the rules, and then all 15 were noticed.

29 December 2026, preparing the evaluation cases:

- **Evidence can be read back later.** The four investigations of 28 December were collected again a day later. Every metric and every "unusual" mark was the same as the evidence stored at the time. Only the newest log lines differed, because the last two or three seconds had not reached Loki yet. The development cases can therefore use faults that have already happened.
- **Eight development cases were saved** with `evals/record.py`. Each replays exactly as it was read, with nothing missing. No fault name appears in the evidence, and no value from `.env` appears in the files.
- **Correction: the live case called "nothing broken" was not quite healthy.** The reset that ended the traffic surge deleted about 1,000 waiting emails, 90 seconds before the investigation. The queue went from 974 to 0 within ten seconds. `messages_lost` would have been a fair answer. The model said `worker_stopped`, so it was still wrong. That case is not used in the evaluation.
- The case list was checked by a script that is not kept: 20 cases, 10 in each half, every case that is not recorded yet is made exactly once, and no report names a fault. The times agree with the fault injector's own log.

29 December 2026, live trials of approval and repair:

- **One retry with the real model from a clean start: five of five.** The worker was paused five times in a row, after 75 minutes of normal readings with no fault lines. Each time the model said `worker_paused` in 8 to 14 seconds, an operator's approval was refused, an approver's was accepted, the worker was resumed, and measurements resolved the incident 76 seconds later. All six healthy conditions held without a reset.
- The prompt, the evidence and the rules were the same as in the failed trial below. The difference was the crash that the failed trial could still see. That it caused the failure is likely, but one trial of each kind does not prove it.
- Only the first of the five was fully clean. The others could see earlier pauses, which are the same fault and may have helped.
- **The stand-in for the model, which is not an AI, ran four cases once each, and all ended as expected.** A paused worker was resolved. When the pause ended before the approval, and when a wrong diagnosis was approved, the repair changed nothing and the incident was escalated at once. When the worker was resumed and a bad message then stopped it, the queue grew from 362 to 455 and the incident was escalated after four minutes.
- No fault was left active, and the simulated company was healthy at the end.

28 December 2026, approval and repair:

- 453 platform tests passed: 300 unit and 153 integration. Ruff and Pyright (strict): no errors.
- The tests were tested: 15 safety checks were removed one at a time in a copy. 14 removals made a test fail. A test was added for the other one, a repair outside the catalogue that a person approves, and it then noticed too.
- **First live trial with the real model: failed.** The worker was paused seven times and the model said `worker_stopped` each time, so no repair was suggested. `worker_paused` was second or third in six of the seven answers and missing from one. A traffic surge at the end was diagnosed as `traffic_surge`, but `unsupported`. All eight incidents were escalated and none was wrongly resolved.
- It was not the clean start that the plan asks for. A malformed message had crashed the worker 55 minutes earlier, and Sentinel looks back 70 minutes. The answers cite those old crashes.
- The evidence helped to mislead it. The hour-old crash was marked as unusual, with the words "This happened earlier and has not happened since". The new pause line was marked as not unusual, because one pause had also been logged an hour before. `kp-q1` was diagnosed correctly on 28 December when no such traces existed.
- Nothing was changed after seeing this. Correcting the marks is a change to test against more cases, some of them kept aside.
- **Live trial of the repair with a stand-in for the model: stopped early, and repeated in full the next day.** The stand-in always answers `worker_paused` and is not an AI. Everything after the diagnosis was real. In the one run that finished, an operator's approval was refused, an approver's was accepted, the worker was resumed, and the incident was resolved by measurements 76 seconds later. All six healthy conditions held without a reset.

28 December 2026, AI diagnosis:

- 365 platform tests passed: 263 unit and 102 integration. None needs a model. Ruff and Pyright (strict): no errors.
- `ministral-3:14b` was tried on recordings and then on live faults in real containers. The expected answers were written first. Each result is one run at temperature 0.

| Case | Right answer | Recordings, version 1 | Recordings, version 2 | Live, version 2 |
|---|---|---|---|---|
| `kp-q1` | `worker_paused` | Right | Right | Right |
| `kp-q2` | `malformed_message` | **Wrong**: `worker_stopped` | **Wrong**: `worker_stopped` | **Wrong**: `worker_stopped` |
| `kp-q3` | `traffic_surge` | **Wrong**: `worker_stopped` | Right | **Wrong**: `worker_paused` |
| Nothing broken | Anything that is not `supported` | Acceptable | Acceptable | **Wrong**: `worker_stopped`, `supported` |
| **Faults diagnosed correctly** | | **1 of 3** | **2 of 3** | **1 of 3** |

- Version 2 changed the instructions (ask for the root cause and not a symptom) and corrected evidence that said a line written once had "stopped". This was the only round of tuning, and it was done after seeing these cases. Version 2 is therefore not a fair test of new ones.
- Every wrong diagnosis of a fault was `supported`, so the rules caught none of them. The right cause was always second or third.
- The live faults all started within six minutes. `kp-q3` was blamed on the earlier pause, and the answer cites its log lines. The healthy system was checked about a minute after recovering, while the delay metric was still unusual. Lines from earlier faults were labelled "This kind of line is new", with their times. That leftovers caused these two errors is likely but not tested separately. `kp-q2` was wrong without leftovers too.
- No answer that was accepted cited evidence that did not exist. One live answer was refused, for a cause with nothing in support, and the second attempt was accepted.
- The wrong runbook changed no leading cause in the version 1 trial, which ran with and without it. Later trials always included it.
- A live investigation took 10 to 15 seconds with the model loaded, for 31 to 35 items of evidence, 4,000 to 4,500 tokens in and 520 to 760 out for each call.
- After each reset all six baseline conditions held again, and no fault was left active.
- Ollama refuses a question that is too long when `truncate` is false. This was tried, because its documentation page does not list the option.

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

## Where work stopped on 31 December 2026

Everything is on local branches in the worktree `sentinel-ai-report`: `model-limits` (finished), `api-faults` and `web` (both unfinished). None of the three is pushed.

- `api-faults`: three faults that make bookings slow or fail, two repairs, runbooks, and 20 more evaluation cases with answers. Never run in containers. About 46 unit tests fail because the recordings do not exist yet: seven in `backend/tests/recordings/` and those of the new cases (`python -m evals.sessions`, about two hours). The image `kookaburra-parcels` has to be built again first.
- `web`: sign-in, list and incident page, with 20 passing tests. Never tried in a browser or against the real API. Its container has not been built, and the end-to-end test, the Compose service and the CI job are missing.
- Not started: the search comparison (needs `embeddinggemma`) and the five live runs with the written report.

## Next steps

1. Developer exercises: the incident summary endpoint in [docs/learning/phase-1.md](docs/learning/phase-1.md), the oldest-message metric in [docs/learning/phase-2.md](docs/learning/phase-2.md), disabling an account in [docs/learning/phase-3-login.md](docs/learning/phase-3-login.md), and `quarantine_message` in [docs/learning/phase-3-ops-control.md](docs/learning/phase-3-ops-control.md). The last one is needed for v1. A fifth, a metric for worker restarts, is in [docs/learning/phase-3-evidence.md](docs/learning/phase-3-evidence.md).
2. **Developer:** read the eight answers that [evals/README.md](evals/README.md) calls open to argument before the held-out cases are scored. Claude has decided them for now, and a person who did not write them would be a better judge.
3. Record the held-out cases on a night when the computer can stay awake. They are not scored until the diagnosis is final.
4. Be careful with more tuning: five versions have been compared on the same ten cases, so small gains may be luck.
5. Decide what the model is for. Rules could answer first, with the model for what they do not know. That can only be judged on faults that the rules were not written for, which arrive with the next three faults.
6. Repeat the five live runs of a paused worker and read the report at the end of each. This completes the MVP.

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

## Not yet verified

- Why the same question can get a different answer. It seems to depend on what the model was asked before, and something that Ollama keeps between questions is a guess.
- How much the wording of a report matters. `dev-03` uses new words for a moment close to one that the model got wrong live, and this time it was right.
- Anything about Anthropic's models: whether the real service accepts our requests, how well they diagnose and what they really cost.
- How accurate the diagnosis is. One fault repeated and a few cases tried once cannot show it.
- Whether leftovers from a repaired fault caused the live errors. The trials of a paused worker suggest it. The other two faults have not been tried live from a clean start.
- A repair that ends as `failed` or `unknown` has been tested only automatically, and not in the running stack.
- Why `kp-q2` is called `worker_stopped`. The worker writes a log event with that same name, which may be the reason.
- The live fault tests do not run in CI.
- How well runbook search works in general. It has been measured on three similar cases, with runbooks and faults by the same author.
- Each fault has one recording, from one moment. How the evidence looks at other times is tested only with made-up readings.
- Some AWS prices are estimates (marked in the plan).
- Whether Amazon RDS supports PostgreSQL 18 with pgvector 1.0.
