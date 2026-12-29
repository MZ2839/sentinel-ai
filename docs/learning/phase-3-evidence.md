# Phase 3, step 3a: evidence from metrics and logs

A guided tour of how Sentinel AI turns raw telemetry into facts that can be cited. Allow about an hour.

## What it does

It reads eight metrics and two services' logs, and writes a few lines about each. Every item says where it came from, so a person can run the same query and check. No AI is involved, which means that the same input always gives the same evidence.

Nothing is stored yet. Runbooks arrive in step 3b, and storing evidence with an investigation in step 3c.

## Try it

With the simulated company running, from `backend/`:

```bash
uv run python -m sentinel.evidence
```

Start `kp-q1` as described in the [phase 2 guide](phase-2.md), wait a minute and run it again. Before you look at the logs, find the fault using only the metrics. Then decide which single item would convince you most.

## Read the code in this order

| File (in `backend/`) | What to look for |
|---|---|
| `src/sentinel/evidence/catalogue.py` | The complete list of what may be read |
| `src/sentinel/evidence/sources.py` | `EvidenceSource`: three questions that anything can answer, live or recorded |
| `src/sentinel/evidence/metrics.py` | `summarise`, which decides what is unusual |
| `src/sentinel/evidence/logs.py` | `rank_kinds`, which decides what is worth reading first |
| `tests/unit/test_evidence_recordings.py` | What each fault must look like, using real recordings |

## Six ideas worth understanding

**1. Names, not queries.** The AI will ask for `queue_length` and not write PromQL. A query written by a model is untrusted input, could be slow enough to hurt the monitoring system, and could be subtly wrong in a way that nobody notices. The cost is that it can only look at what we thought of.

**2. Compare a system with itself.** "100 messages waiting" means nothing alone. Each metric's last minute is compared with a full hour that ended ten minutes ago, using the middle half of those readings. The minimum change stops tiny differences from looking important.

The length of those periods matters more than it seems. The first version compared five minutes with the 20 before. Measured, it stopped noticing a paused worker after seven minutes, because by then the fault itself looked usual. The present version manages 25.

**3. Missing is not zero.** When the worker crashes it reports nothing. Calling that "0 emails a second" would claim a measurement that nobody made. The same goes for history: with too little of it, the evidence says that it cannot compare. An early version called every log line "new" on a system that had just started, which was false.

The recordings caught a third case. Just after the worker was paused, only one of the last minute's four email delay readings existed, taken before the pause took effect. The code averaged that one reading and called the delay usual. Now a metric whose two newest readings are missing is reported as stopped.

**4. Let the log store count.** A surge writes thousands of lines in minutes. Loki counts them by kind, and only the newest 20 of each kind are fetched. Fields that never change are stated once. In `kp-q2` that turns a pile of tracebacks into one line that matters: every failure has the same `message_id`.

**5. Record reality, then replay it.** The tests use real answers from Prometheus and Loki, saved while each fault was active. Invented test data would only prove that the code handles what its author imagined. The expected findings were written down before the recordings were made.

**6. Say what is happening now, and what is over.** This was added on 29 December 2026, after the [first evaluation](phase-8-evaluation.md). Until then, a crash that had ended an hour ago was marked as unusual and came first, while a second pause within the hour was not marked at all. Now an error is unusual only while it still happens, a rare line is unusual whenever it is recent, and everything unusual comes first. Each kind of line also says how long ago the newest one was written, and a metric that is recovering says since when.

## How it can fail

| Situation | What happens |
|---|---|
| Prometheus or Loki is down | An error, never an empty result. "I could not look" and "I looked and found nothing" are different. |
| The fault began more than about 25 minutes ago | It starts to look usual, because it is now part of the comparison. This is the main weakness of comparing with the recent past, and a test records it. |
| Emails stopped less than about 90 seconds ago | Email delay still looks usual, because it is measured over the minute before each reading. The email rate and the queue show the problem sooner. |
| The system started less than about 12 minutes ago | The evidence says that it cannot compare |
| Something crashed many times and then recovered | Its errors lose their mark, but frequent lines around them, such as `worker_started`, are called stopped. Counts cannot tell a routine that has stopped from a burst that is over. |
| A service writes lines that are not JSON | They are counted together as having no event name, and shown as plain text |
| A log line contains instructions for the AI | It is passed on as evidence, because hiding it would be worse. Step 4 has to treat all evidence as data. |

## Interview questions

Try each one aloud before opening the answer.

<details><summary>1. How do you fit an hour of logs into a prompt?</summary>

You do not. Most lines are the same few kinds repeated. Count each kind in the log store, compare the counts with an earlier period, and show one or two examples. What is new, what is rare, what has stopped and which errors still happen come first. If anything is left out, say so.
</details>

<details><summary>2. Why not use machine learning to find anomalies?</summary>

There is not yet a measured problem that this simple rule fails to solve. It can be explained in one sentence and needs no training data. Phase 7 is an experiment that compares learned methods with this one. They will have to win.
</details>

<details><summary>3. What are the limits of testing against recordings?</summary>

A recording answers only the questions that were asked when it was made. If the code starts asking something new, the replay has no answer, so misses are counted and fail the tests. Recordings also cannot show how the system reacts to an action, which is why the live tests still exist.
</details>

## Your exercise

The evidence does not say directly that the worker keeps restarting. Add a metric that does.

1. Prometheus has `process_start_time_seconds` for each service. First try the obvious query, the worker's uptime: `time() - process_start_time_seconds{service="notifier-worker"}`.
2. Print the evidence on a healthy system. What does it say about uptime, and why is that wrong?
3. Find a query whose usual value stays the same on a healthy system. Look up the PromQL function `changes`.
4. Choose `min_change` and be ready to defend it.
5. Start `kp-q2` and see what you get. The worker often dies before Prometheus can reach it. What does that tell you about relying on this metric alone?
