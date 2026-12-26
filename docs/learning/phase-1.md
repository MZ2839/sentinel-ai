# Phase 1: the incident API

A guided tour of the first piece of Sentinel AI. Allow about an hour.

## What it does

The API records incidents, controls how they move from Open to Closed, and keeps a timeline that cannot be altered. The AI investigation in Phase 3 will use these same functions, so the rules here will also constrain the AI.

## Read the code in this order

| File (in `backend/src/sentinel/`) | What to look for |
|---|---|
| `incidents/state_machine.py` | Every permitted move, and **who** may make it |
| `incidents/models.py` | The tables, and the `version` column |
| `incidents/service.py` | `transition_incident`: check version, check rule, change, record, commit once |
| `api/routes.py` | How little the routes do |
| `backend/migrations/versions/0001_incidents.py` | The trigger that protects the timeline |
| `backend/tests/integration/test_database.py` | Proof that two simultaneous edits cannot overwrite each other |

## Four ideas worth understanding

**1. Rules that name the actor.** An operator cannot move an incident to Remediating. Only the system can, and in Phase 3 it will do so only after checking a recorded approval. If any client could request that state, the approval screen would be decoration.

**2. Optimistic locking.** Two people open the same incident and both click a button. Each request carries the version it read. The first save raises the version, so the second no longer matches and gets a 409 error. The alternative, locking the row while someone reads it, would block others for as long as they think.

There are two checks because there are two gaps. Comparing versions in code catches a change made while the *person* was reading. The `WHERE version = ...` that SQLAlchemy adds catches a change made in the milliseconds while the *request* was running.

**3. One transaction per action.** The status change and its timeline entry commit together. A crash cannot leave a change with no record of it.

**4. Guarantees in the database.** CHECK constraints reject unknown statuses, and a trigger rejects edits to the timeline. These hold even if application code has a bug or someone connects directly.

## A bug the tests caught

New incidents came back with times in UTC, but reading them again gave the database server's local time. Both were correct instants written differently. The tests found it because the first test database used Sydney time. A container set to UTC would have hidden it. The fix makes every connection use UTC (`core/db.py`).

## How it can fail

| Situation | What happens |
|---|---|
| Database down | `/health/live` stays OK and `/health/ready` returns 503. Other requests return 500. |
| Someone else changed the incident | 409 with code `version_conflict`. Reload and retry. |
| Move not permitted | 409 with code `invalid_transition` |
| Misspelt field name | 422, so the mistake is not silently ignored |

## Interview questions

Try each one aloud before opening the answer.

<details><summary>1. Why enforce state transitions in the backend when the interface can hide the buttons?</summary>

The interface is only one client. Anyone can call the API directly, and so will the AI workflow. Hiding a button is a convenience, and the backend check is the control.
</details>

<details><summary>2. When would you choose pessimistic locking?</summary>

When conflicts are common or a retry is expensive, such as many workers claiming jobs from one queue. Incident edits rarely collide, so an occasional 409 is cheaper than holding locks.
</details>

<details><summary>3. Why test against real PostgreSQL and not SQLite?</summary>

The guarantees being tested are PostgreSQL behaviour: triggers, JSONB, identity columns and transaction handling. SQLite would need different code and would prove nothing about production.
</details>

## Your exercise

Add `GET /api/v1/incidents/summary`, returning the number of incidents by status and by severity. The dashboard will need it.

1. Write the test first, including the case with no incidents.
2. Let the database count with `GROUP BY`. Do not load incidents into Python.
3. Decide whether a status with no incidents is reported as 0 or left out, and be ready to defend it.

Hint: if the new route returns a 422 error about an invalid UUID, look at the order the routes are declared in. Work out why that matters.
