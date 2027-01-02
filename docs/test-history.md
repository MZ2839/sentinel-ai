# Test history

What was run, when, and what it found, newest first. Each entry describes the code of that day and is not changed later. [PROGRESS.md](../PROGRESS.md) has the current state.

2 January 2027, a duration of days in the browser tests:

- The README's picture said that an investigation took 136 hours, and its timeline said one second. The test server started it at the time of the recording and ended it at the real time. The platform itself uses one clock.
- A new check of the duration failed in two browser tests before the fix. Afterwards all 7 browser tests and 644 unit tests passed. The tests that need a database were not run.

2 January 2027, live repairs with the real model, through the page's own address:

- **A paused worker, five of five**, each on its own copy of the company after 75 quiet minutes, with five different reports. The suggestion came 9 to 15 seconds after the report. An operator's approval was refused each time. Measurements resolved each incident 87 to 94 seconds after the report.
- **Four more runs, each about ten minutes after the pause.** What to expect was written first: all right.

| Fault | Diagnosis | End |
|---|---|---|
| `kp-a1`, twice | Right both times | Restarted and resolved after 145 and 142 seconds |
| `kp-a3`, first time | Right | Rolled back and resolved after 135 seconds |
| `kp-a3`, second time, same report | **Wrong**: `dependency_timeout`, supported. `bad_configuration` was second. | Given to a person, because that cause has no repair |
| `kp-a2` | Right | Given to a person, as expected |

- The wrong answer quotes the change from 3.0 to 0.003 and calls it unrealistically low. In the held-out cases the same fault was right three times out of three, so that was partly luck.
- **A restart that could not happen:** the API was stopped just before the approval. The repair ended as `failed`, the incident went to a person, and the report says that nothing was changed. The worker's log does not contain the repair token.
- All eleven reports were read, and each agrees with what was done. A script compared every piece of evidence that they quote with what the platform had stored, and all were identical.

2 January 2027, [the held-out cases, scored once](../evals/results/2027-01-02T052409Z-held-out.md):

- **16 of 20 for the full version**, 15 without runbooks, 9 for the rules. Predicted: 11, 12 and 11. Rules first would have had 19, and 16 was predicted. [The guide](learning/phase-8-evaluation.md#what-the-held-out-cases-showed) explains each mistake.
- No answer was refused by the checks, and nothing was asked for that is not in the recordings.

2 January 2027, [all twenty development cases](../evals/results/2027-01-02T050520Z-development.md):

- 14 of 20 for the full version, 16 without runbooks, 16 for the rules. Predicted: 12, 12 and 16. The model found all four API faults at the first try.

2 January 2027, a restart that did not happen:

- The repair service said that it had restarted the API even when the API was down and never saw the request. **With the old service, the new live test fails: `changed` is true.** With the new one, the repair is refused and the request is withdrawn.
- **All 13 live tests passed**, on three copies of the company. 66 unit tests and 7 browser tests passed.

2 January 2027, the recorded cases:

- Ten sessions ran side by side for two hours and gave 30 recordings. None failed. Six noted a missing sign, for a reason that [evals/README.md](../evals/README.md#two-halves) explains.
- The recordings contain no secret from this computer and no email address. The held-out ones were searched by a script that prints counts only.

2 January 2027, [three ways to search](../evals/results/2027-01-02T050359Z-retrieval.md):

- In the first three for 42 questions: keyword 26, vector 31, hybrid 29. Predicted: 30, 36 and 36. Keyword search stays, by the rule written beforehand. See [the comparison](../evals/retrieval/README.md).

2 January 2027, a fresh copy with the README alone:

- Every command worked, and 817 platform tests (one of them expected to fail) and 66 tests of the company passed in it.

2 January 2027, security:

- **Forty guesses at one password, sent at the same moment: ten were really tried, and the rule allows five.** Each attempt looked at the count before the others had been recorded. After the fix, five were tried.
- **Forty sign-ins with different emails at the same moment stopped the API**, because each check needs 64 MB and the container had just been limited to 512 MB. After the fix there was no restart, and the most memory used was 339 MB.
- Both were measured in real containers before and after. The new tests failed before the fix and pass after it.
- A separate AI agent, which had not written the code, compared the table of threats with it. It found ten more problems. [The guide](learning/phase-9-security.md#what-was-wrong) lists the important ones. Each was checked here before it was changed, most with a test that failed first.
- The secrets on this computer did not have to be replaced. No log of a running container and no recording contains one.
- After the changes to the evidence and the question, the questions for all 17 existing recordings are the same, byte for byte.
- No secret in any of 110 commits, and no known weakness in the locked libraries of the platform, the simulated company and the page. Each check was also shown something bad, and noticed it.

2 January 2027, the web page:

- 23 unit tests and 6 tests in a real browser passed. The browser tests use the built page, the real API and a real database, with a prepared answer in place of the AI.
- They found that a page could say "Resolved" above a repair that was still "waiting", for up to 15 seconds. Fixed. An ended login also left people on a page full of errors. Fixed.

2 January 2027, the second family of faults:

- **All 12 live tests passed**, on four copies of the company. Each fault appears, is different from the others, resets, and is repaired if it has a repair. 65 unit tests passed.
- A rehearsal of the ten recording sessions failed in three of them. After two corrections all ten finished.
- The first time in containers, `kp-a1` did not start at all, although its unit tests passed. [The guide](learning/phase-5-api-faults.md#what-only-a-real-run-showed) explains why.
- Runbook search finds the needed page for five of the six faults. For `kp-a3` it comes sixth or seventh of 16, and six are returned. This is a known failing test, and nothing was tuned for it.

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
- **6 of 10 with evidence changes A and B, and 7 of 10 with A alone.** Single answers: 18 and 22 of 30. Nothing was refused in either. The prediction, written first, was 6 for both. [A and B](../evals/results/2026-12-30T065815Z-development.md), [A](../evals/results/2026-12-30T070204Z-development.md).
- All three paused workers are right in every repeat. Still wrong with A alone: one of the two bad messages, the surge after other faults, and the pause that is over. All three are `supported`.
- Change B shows no benefit. Over both rounds, the bad-message cases were right in 5 of 12 answers with A alone and in none of 12 with A and B. That is a hint and not a proof. **It was removed.** The code is now identical to the version that scored 7, so it was not scored again.
- The rules still get 10 of 10, and the full version has not been right on any case that they got wrong.
- 554 platform tests passed after the removal: 399 unit and 155 integration. Ruff and Pyright (strict): no errors. Eight parts of the check were broken one at a time in a copy, and the tests noticed all eight.

30 December 2026, two changes to the evidence, scored on the development cases:

- **No improvement: 5 of 10 before, 5 with change A and 5 with changes A and B.** The predictions, written first, were 5, 6, and 6 or 7. Single answers: 15, 17 and 15 of 30. [Before](../evals/results/2026-12-30T061509Z-development.md), [A](../evals/results/2026-12-30T061938Z-development.md), [A and B](../evals/results/2026-12-30T062442Z-development.md).
- Change A: a line is unusual if it is recent and rare, or if it has stopped. An error is unusual only while it still happens. Change B: each kind of line says how long ago the newest was, and a recovering metric says since when. The prompt and the labels were not changed.
- Change A stopped the model from blaming an old crash: `dev-04` went from wrong three times to right three times.
- **The checks now refuse good answers.** Refusals rose from 2 to 15 and 12. All were for naming a cause twice or for a cause with nothing in support, and none for invented evidence. With both changes `dev-04` got no answer in any repeat. Asked once more by hand, all three refused answers named the right cause first.
- **Repeats must be shuffled.** `dev-02` was refused three times in [a first try of change A](../evals/results/2026-12-29T101632Z-development.md) and answered correctly when asked alone. Every repeat had used the same order, which hid this. The runner now shuffles. Measured again, the old evidence still gets 5 of 10.
- 554 platform tests passed: 399 unit and 155 integration. Ruff and Pyright (strict): no errors. 12 parts of the evidence code were broken one at a time in a copy. The tests noticed 11, one test was added, and then all 12 were noticed.

29 December 2026, first scored run, [ten development cases](../evals/results/2026-12-29T093448Z-development.md):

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
