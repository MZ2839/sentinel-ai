# Phase 3, step 3c: investigations with stored evidence

A guided tour of how Sentinel AI collects evidence in the background and keeps it. Allow about an hour.

## What it does

An operator starts an investigation of an incident. The API saves it as queued and replies at once. A separate process, the worker, takes it from the queue, reads metrics, logs and runbooks, and saves what it found as `E1`, `E2` and so on. Nobody can change that evidence afterwards, including the application.

There is no diagnosis yet. That is step 4, and it will cite these labels.

## Try it

The worker needs the simulated company's network, so start that first. From the project folder:

```bash
docker compose -f compose.demo.yaml up --build --detach --wait
docker compose --profile investigate up --build --detach --wait
```

Sign in at <http://localhost:8000/docs> as an operator. Report an incident, copy its `id`, and run `POST /api/v1/incidents/{incident_id}/investigations`. Then read the result with `GET /api/v1/investigations/{investigation_id}`. It normally takes less than a second.

Next, break something. Start `kp-q1`, wait two minutes and investigate again. Compare the items marked `"unusual": true`.

Then stop Prometheus with `docker compose -f compose.demo.yaml stop prometheus` and investigate a third time. Start it again afterwards.

## Read the code in this order

| File (in `backend/`) | What to look for |
|---|---|
| `src/sentinel/investigations/models.py` | What the database refuses, whatever the code does |
| `src/sentinel/investigations/service.py` | `claim_next`, which makes a table into a queue |
| `src/sentinel/investigations/run.py` | Where each database session opens and closes |
| `src/sentinel/worker.py` | A loop that survives a database restart and stops politely |
| `tests/integration/test_investigations.py` | Two people at once, two workers at once, and a worker that dies |

## Five ideas worth understanding

**1. A table can be a queue.** `FOR UPDATE SKIP LOCKED` locks one queued row and skips any that another worker has locked. The incident, its timeline and the job are saved in one transaction, so there is never an incident that says "investigating" with no job behind it. With a separate queue such as Redis, a crash between the two saves could cause exactly that.

**2. Let the database decide a race.** Two people can press the button at the same moment. Checking first does not help, because both can check before either one saves. A unique index that covers only active investigations lets one succeed and refuses the other.

**3. Hold nothing while waiting.** Prometheus could take five seconds to answer. A connection held for that long is one that the API cannot use, and an open transaction can block others. The worker copies what it needs, closes its session, does the slow work, then opens a new one. A test checks that no connection is in use while telemetry is being read.

**4. Give up, and ignore late results.** If the worker dies, nothing is left to say so. The next worker ends any investigation that has been running for more than three minutes. The first worker might only have been slow. When it finishes, it finds that its investigation has ended and its result is dropped.

**5. Half the evidence is worse than none.** If Loki is down, the metrics alone could look like a complete picture. The investigation fails, says which source failed, and keeps nothing. The incident stays in Investigating so that a person can try again.

## How it can fail

| Situation | What happens |
|---|---|
| No worker is running | Investigations stay queued. Nothing warns about this yet. |
| The simulated company has never been started | Sentinel starts normally without the worker. Asking for the worker gives an error that names the missing network. |
| Prometheus or Loki is down | Failed, with `evidence_source_unavailable` and the name of the source |
| The evidence cannot be saved | Failed at once, with `internal_error`. The details are in the worker's log. |
| The worker is killed partway through | Failed as `interrupted` after three minutes, once a worker is running again |
| A fault was repaired less than about 70 minutes ago | Its log lines still appear, marked as stopped. This is true, but it can distract. Remember it when you give a demonstration. |
| Someone breaks into the API | The API is not on the telemetry network. On Docker Desktop it can still read Prometheus and Loki through `host.docker.internal`, because their ports are published for you to look at. A real deployment would not publish them. |

## Interview questions

Try each one aloud before opening the answer.

<details><summary>1. Why use PostgreSQL as a job queue, and when would you stop?</summary>

There are a few jobs a day, and saving the job together with the incident removes a whole kind of failure. The cost is polling: the worker asks every two seconds, even when there is nothing to do. I would move to a real queue when there were many jobs a second, or many kinds of worker, or when a delay of two seconds mattered.
</details>

<details><summary>2. What happens if the worker crashes halfway through?</summary>

Nothing has been saved, because the evidence and the result are saved together at the end. The investigation still says "running", so after three minutes a worker marks it as interrupted. It is not started again automatically, because a person should decide whether the incident still needs it. Collecting evidence changes nothing, so trying again is safe. Repairs, in step 5, need more care.
</details>

<details><summary>3. Prometheus already has the data. Why copy it?</summary>

It keeps about seven days. A diagnosis may be questioned after that, and by then the same query would give a different answer or none. The copy is small, about 9,000 characters, and each item keeps the query it came from.
</details>

## Your exercise

There is no new one. The runbook that is current but wrong, from the [previous guide](phase-3-runbooks.md), is needed before step 4.

If you want to see idea 4 happen, start an investigation with no worker running and set its row to `running` with an old `started_at`. Then start the worker and read its log.
