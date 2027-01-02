# Phase 3, step 5: approved repairs, judged by measurements

A guided tour of how Sentinel AI goes from a diagnosis to a repair without trusting the model, the approver's memory or its own success message. Allow about an hour and a half.

## What it does

1. A supported diagnosis is looked up in a fixed list. `worker_paused` means `resume_worker`. A cause without a repair goes to a person.
2. A person with the approver role approves or rejects that exact repair within 15 minutes.
3. The worker checks the approval again, then asks `ops-control` to carry it out, once.
4. The worker measures the queue and the emails. Only good measurements resolve the incident.

Four separate records are kept: suggested, approved, carried out and measured. None of them implies the next.

## Try it

You need everything from the [previous guide](phase-3-diagnosis.md), and an account that may approve:

```bash
docker compose exec api sentinel-user create --email approver@example.com --name "Your Name" --role approver
```

1. Start `kp-q1`, wait two minutes, report an incident and investigate it. If the diagnosis is `worker_paused`, the incident moves to `awaiting_approval`.
2. Read `GET /api/v1/incidents/{incident_id}/remediations`. It shows what will be done, to what, and a `request_hash`.
3. Send `POST /api/v1/remediations/{request_id}/decision` with `{"decision": "approved", "request_hash": "..."}`.
4. Read the incident again. It moves through `remediating` and `verifying`, and reaches `resolved` about 75 seconds after the repair.
5. Finish with `fault reset`.

Now try to break it. Change one character of the hash. Approve it twice. Approve it as an operator. Move the incident to `resolved` by hand while it waits.

## Read the code in this order

| File (in `backend/`) | What to look for |
|---|---|
| `src/sentinel/remediation/catalogue.py` | Everything that Sentinel can ever do, on one screen |
| `src/sentinel/remediation/models.py` | `request_hash`, and the unique columns that stop a second decision or a second repair |
| `src/sentinel/remediation/service.py` | `decide`, and `_why_not`, which checks it all again |
| `src/sentinel/remediation/run.py` | Three different endings when a repair goes wrong |
| `src/sentinel/remediation/checks.py` | What "it worked" means, in numbers |
| `tests/integration/test_repairs.py` | Mostly tests of what must *not* happen |

## Six ideas worth understanding

**1. The model never names a repair.** It names a cause, and a table that you can read turns that into an action. This removes a whole kind of attack: text hidden in a log cannot ask for an action, because nothing listens for one.

**2. An approval belongs to one exact request.** The hash covers the request, incident, action, target, parameters and expiry. The approver sends back the hash of what they read. If anything changed in between, the hashes differ and the approval is refused. This stops someone from approving one thing and getting another.

**3. Check when you act, not only when you decide.** Time passes between the approval and the repair. The approval may expire, or the approver may lose the role. The worker therefore checks everything again just before it acts. It does not even trust its own queue.

**4. "I don't know" is a result.** If the connection fails, nothing was done. If the reply never arrives, nobody can tell. Those are different, and code that treats both as "failed, try again" may do something twice. Here the start is saved first, an unclear ending is recorded as `unknown`, and a person checks.

**5. Done is not fixed.** `ops-control` says that it removed the pause. That is not proof. The worker waits 30 seconds, so that no reading includes the time before the repair, and then needs four good readings in a row. A missing reading is never a good one.

**6. No credit for luck.** If the repair changed nothing, the incident goes to a person, even if things improve. Otherwise a wrong repair during a problem that ends by itself would look like a success, and people would learn to trust it.

## What the live trial showed

Two people signed in through the real API: an operator who reported and investigated, and an approver. The faults were real faults in the simulated company, and what to expect was written down before each trial.

**With the real model, on a paused worker**

| Start | Diagnosed correctly | Resolved |
|---|---|---|
| A different fault had crashed the worker 55 minutes earlier | **0 of 7** | 0 of 7. All were escalated. |
| Clean: 75 minutes of normal readings first | 5 of 5 | 5 of 5, each 76 seconds after the repair |

The first row came first, and it stays here because it matters. Sentinel looks back 70 minutes, and the model blamed the old crash instead of the new pause. The evidence helped to mislead it: the crash was marked as unusual and the new pause was not. No prompt or evidence was changed between the two trials.

**Repeated on 2 January 2027** with a better version, on five separate copies that were each fully clean: 5 of 5 again. Right after that, the two newer repairs were tried on the same copies. Restarting the API worked twice in two tries. Rolling back its settings worked once in two, because the second diagnosis blamed the address company.

So the model handles this fault on a quiet system and can be fooled when something else broke recently. Five similar runs of one fault are not an accuracy rate. Only the first of the five was fully clean, because each later run could still see the pauses before it.

**With a stand-in for the model**

The stand-in is a small script that always answers `worker_paused`. It is not an AI. It makes it possible to test what happens *after* a diagnosis, including a wrong one. Everything else was real. Each case ran once in this trial.

| Case | What the repair did | How it ended |
|---|---|---|
| The worker is paused | Resumed it | Resolved after 76 seconds |
| The pause ends and another fault starts before the approval | Nothing to change | Escalated at once |
| The worker is resumed, then a bad message stops it | Resumed it | Escalated after 4 minutes. The queue had grown from 362 to 455. |
| The diagnosis is wrong and a person approves it anyway | Nothing to change | Escalated at once |

In all nine of these runs where a repair was suggested, the operator's attempt to approve it was refused.

## How it can fail

| Situation | What happens |
|---|---|
| Nobody answers within 15 minutes | The request expires and the incident returns to Investigating |
| Someone changes the request after it was approved | The worker refuses it, records why, and a person takes over |
| `ops-control` cannot be reached | `failed`. Nothing was changed, and a person takes over. |
| `ops-control` does not answer, or the worker stops partway | `unknown`. It is never repeated automatically. |
| The repair works but Prometheus is away | Sentinel keeps trying for four minutes, then gives it to a person. It does not guess. |
| The repair works and the queue drains slowly | It is resolved while some customers are still waiting. The queue only has to be shrinking. |
| Something else fixes the problem at the same moment | Sentinel takes the credit. Measurements show that things got better, and not why. |
| Someone can write to the database directly | They could add an approval of their own. The hash protects against changes and mistakes, not against whoever controls the database. |

## Interview questions

Try each one aloud before opening the answer.

<details><summary>1. What if the AI is wrong and the person approves it anyway?</summary>

That will happen, so the design assumes it. The list holds only small repairs that are safe to do by mistake. If the repair changed nothing, or the queue does not drain, the incident goes to a person and is never marked as resolved. The approval lowers the risk. The short list and the measurements are what limit the damage.
</details>

<details><summary>2. Why hash the request? You could just store its ID with the approval.</summary>

An ID says which row was approved, and not what was in it at the time. If the target changed afterwards, the ID would still match. The hash covers the content, the approver sends it back, and the worker works it out again before acting. It is not a signature, though. Someone who controls the database could replace both.
</details>

<details><summary>3. The worker crashes just after asking for the repair. What happens when it starts again?</summary>

The start was saved before the request was sent, so the record says `started`. After a minute it becomes `unknown` and a person checks. It is not repeated. This repair would be safe to repeat, but the next one in the list may not be, and I did not want that to depend on someone remembering. Measuring is different: it only reads, so it carries on after a restart.
</details>

## Your exercise

One person can start an investigation and approve its repair. Many companies require a second person.

1. Write the test first, in `tests/integration/test_approval.py`: the person who asked for the investigation tries to approve, and is refused. Another approver succeeds.
2. Add the rule to `decide` in `service.py`. `Investigation.requested_by` holds the person. Which kind of error fits, and which HTTP status does it become?
3. Should that person be able to *reject*? Decide, and write a test that shows your answer.
4. What happens when the only approver on duty is also the person who reported it? Write two sentences about what you would tell a manager.
