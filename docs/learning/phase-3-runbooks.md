# Phase 3, step 3b: runbooks and search

A guided tour of how Sentinel AI finds the company's own written knowledge. Allow about an hour.

## What it does

Metrics and logs show what is happening. Runbooks explain how the system is meant to work and how to repair it safely. Thirteen short ones are loaded into PostgreSQL and split into sections. A search returns the best sections as evidence, each with its runbook and version.

Nothing uses the results yet. Storing evidence with an investigation is step 3c, and the AI arrives in step 4.

## Try it

From the project folder:

```bash
docker compose up --build --detach --wait
docker compose exec api sentinel-runbooks search "customers never got the confirmation email"
docker compose exec api sentinel-runbooks search "messages waiting in the queue"
```

Both describe the same problem. Compare the results before reading on.

After changing a runbook, load it with `docker compose up --detach runbooks`, then read `docker compose logs runbooks`.

## Read the code in this order

| File | What to look for |
|---|---|
| `knowledge/README.md` | The rules that stop a runbook from giving away the answer |
| `backend/src/sentinel/knowledge/documents.py` | `parse_runbook`, which refuses a badly written file and says why |
| `backend/src/sentinel/knowledge/service.py` | `load_runbooks`: everything is saved or nothing is |
| `backend/src/sentinel/knowledge/search.py` | One query, and the reason for each number |
| `backend/src/sentinel/evidence/runbooks.py` | Where the search words come from |
| `backend/tests/integration/test_runbook_search.py` | What each fault must find |

## Five ideas worth understanding

**1. The first design failed.** It searched with the words of the incident report. The expected runbooks were written down first, and none of the three was in the five sections that it returned. Customers write "email" and "never arrived". Engineers write "queue", "message" and "worker". The best match for the customers' words was the support team's page of suggested replies.

The search now also uses the headline of every metric and log line that is unusual. This is where the needed runbook came among the 11 current ones:

| Search words | `kp-q1` | `kp-q2` | `kp-q3` |
|---|---|---|---|
| Report only | 10th | 6th | 4th |
| Metrics and logs only | 2nd | 7th | 1st |
| Both | 3rd | 5th | 2nd |

**2. Three cases cannot tune a search.** Six runbooks are returned, because one that is missed can never be cited and an extra one costs about 100 tokens. That is a judgement and not a measured optimum. Trying settings until three cases look perfect would only fit those three. Phase 4 compares methods on a larger labelled set.

**3. A version is a promise.** Evidence will say "Pausing and resuming, version 2". That is worth nothing if the text can change underneath it. Loading compares a hash of the text and refuses a change under an old number. Old versions stay in the database and are never searched.

**4. Matching any word, safely.** PostgreSQL's usual search needs every word to match, and a whole incident report never does. The search lets PostgreSQL turn the text into plain words first, then changes "and" to "or". Nothing in the text can act as a search operator, which matters because log lines are part of it.

**5. A mistake in a runbook must not stop the platform.** If one is badly written, loading fails, the old set stays, and `docker compose up` reports an error. The API still starts, because people must be able to report incidents.

## Would vector search be better?

It was measured on 2 January 2027, with the rule for choosing written first. Vector search turns a text into numbers, so that "the app hangs" and "requests time out" end up close together. For questions in other words it was far better: 14 of 14 in the first three, against 4. For real incidents it was far worse: 3 of 14, against 8. Sentinel searches for incidents, so keyword search stays. [The comparison](../../evals/retrieval/README.md) has the numbers, and what is still weak about keyword search.

## How it can fail

| Situation | What happens |
|---|---|
| The right runbook is found but not its most useful section | Only two sections of each are returned. For `kp-q1` the section on what to check before resuming is left out. Step 4 should be able to open a whole runbook by name. |
| The telling log line is more than about 70 minutes old | Its words are no longer in the search. With metrics alone, the runbooks for `kp-q1` and `kp-q2` came 6th, which is the last place returned. |
| Many more runbooks are added | PostgreSQL does not give rare words more weight than common ones, so similar runbooks crowd each other out. |
| A runbook is wrong | It is returned like any other. Nothing here can tell. The diagnosis has to weigh it against measurements. |
| A runbook contains instructions for the AI | It is passed on as evidence. Step 4 has to treat all evidence as data. |
| Someone deletes a runbook file | It is retired at the next load. An empty folder is refused, so a mistyped path does not retire everything. |

## Interview questions

Try each one aloud before opening the answer.

<details><summary>1. There are thirteen runbooks. Why not give the model all of them?</summary>

At this size that could work, and it is the baseline to beat. Search has to show that it gives equal or better diagnoses with fewer tokens. If it does not, the simpler way wins. Search becomes necessary when the collection no longer fits.
</details>

<details><summary>2. What happens when two runbooks disagree?</summary>

If one is an old version, it is retired and never returned. If both are current, both are returned and nothing in the search decides between them. The diagnosis needs support from a metric or a log as well, and the result of any repair is measured. A wrong runbook can cause a bad suggestion, but it cannot make the system claim that a repair worked.
</details>

<details><summary>3. You wrote the faults and the runbooks. Does this prove anything?</summary>

It proves less than it would with someone else's documents. Runbooks may not say which cause a symptom means, some are irrelevant, and a test checks that no cause code appears. The evaluation will also run without runbooks, to show how much they contribute. The results still only describe this simulated company.
</details>

## Your exercise

Write the runbook that is current but wrong. Every real company has one.

1. Create `knowledge/notifier-emails-stopped.md`, about 15 lines, with `service: notifier-worker` and `version: 1`. Give advice that sounds reasonable and does not work. "Restart the worker" is a good choice. Why does it not fix `kp-q1`?
2. Follow the rules in [knowledge/README.md](../../knowledge/README.md). Be wrong about the repair, and do not name a cause code.
3. Run the search tests. In a trial, a runbook like this moved the one needed for `kp-q2` from 5th to 6th, the last place. If yours pushes it out, a test fails. That is a real finding, so work out what to do about it and do not change the expected runbook.
4. In step 4, watch whether the AI believes it.

When you finish `quarantine_message` from the [previous guide](phase-3-ops-control.md), `notifier-bad-messages.md` will be out of date. Update it to version 2.
