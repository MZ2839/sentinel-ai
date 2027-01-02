# Phase 9: security review

A guided tour of how the finished platform was checked against its own promises, and of what was wrong. Allow about an hour.

## What it is

[ARCHITECTURE.md](../../ARCHITECTURE.md#11-security) has a table of threats and controls. It was written before most of the code. A review asks two questions of each row: is it true, and how do I know? There were three ways to find out:

1. **Measure a running copy.** Many sign-ins were sent at the same moment.
2. **Read the code against the table.** A separate AI agent that had not written the code did this. It was told what was known already and asked for evidence, with a file and a line. Each finding was checked here before anything was changed, most of them with a test that failed.
3. **Show each new check something bad.** A search for secrets that finds nothing may only be broken, so it was also given a made-up key that had been committed and deleted.

No person with security experience has looked at it.

## What was wrong

| Found | How | What could have happened |
|---|---|---|
| Forty guesses at once: ten were tried, and the rule allows five | Measured | Passwords guessed twice as fast, or more with a faster computer |
| Forty sign-ins at once need about 2.5 GB. With a memory limit on the container, they stopped the API. | Measured | Anyone who can reach the page stops it for everybody |
| A failed repair wrote the secret repair token into the log | Read | Whoever is sent a log can ask for repairs |
| An address such as `https://ollama.com` was accepted for the "local" model | Read | Logs leave the company with the switch off |
| The example passwords worked and were public | Read | Another program on the computer opens the database |
| A report could contain a copy of our own evidence format | Read | The model believes in evidence that does not exist |
| One log line with a thousand fields stopped every investigation for an hour | Read | One bad line, and nobody gets a diagnosis |
| A late worker could overwrite "nobody knows" with "done" | Read | A repair gets a better report than it deserves |
| A restart counted as done when the API had never seen the request | Read | The same |
| The documents promised checks in CI that did not exist | Read | Everybody believes that somebody else is looking |

What held: nobody without the approver role could approve anything, no repair could run without its approval, and nothing that the model writes reaches a command, a query or a parameter.

## Try it

From `backend/`:

1. `uv run pytest tests/unit/test_logging.py tests/unit/test_passwords.py`
2. In `src/sentinel/core/logging.py`, replace `_EXCEPTIONS` in the list with `structlog.processors.dict_tracebacks` and run them again. Read what the failed test shows. Undo it.
3. With the platform running, look at what a container may do: `docker compose exec api sh -c 'id; touch /app/x; grep CapEff /proc/1/status'`

## Read the code in this order

| File | What to look for |
|---|---|
| `backend/src/sentinel/auth/service.py` | `log_in`: the lock is taken before the failures are counted |
| `backend/src/sentinel/core/logging.py` | Two lines, and the reason for them |
| `backend/src/sentinel/core/db.py` | `get_locked`, and why `populate_existing` is there |
| `backend/src/sentinel/investigations/diagnosis.py` | `_as_plain_text`: what it stops, and what it says it cannot |
| `compose.yaml` | `x-hardening` |
| `.github/workflows/security.yml` | Why the whole history is searched |

## Four ideas worth understanding

**1. Check, then act, is two steps.** "Are there fewer than five failures?" and "record a failure" were both correct. Between the two, thirty-nine other requests asked the same question. Anything that is counted and then decided needs a lock, or a rule in the database. A test that sends requests one after another can never find this.

**2. A slow password check is also a weapon.** Argon2 uses 64 MB on purpose, so that guessing is expensive for a thief. It is as expensive for us. A limit on how many run at once turns "the server dies" into "the next one waits a moment".

**3. Secrets leak through the helpful parts.** Nobody wrote `log(token)`. The logging library added the variables of each function to an error, because that helps when looking for a mistake. `SecretStr` did not help, because the header has to contain the real value.

**4. Waiting for a lock does not refresh what you hold.** PostgreSQL gave the worker the new row. SQLAlchemy saw that it already had an object for that row and kept the old values. This is the kind of mistake that needs two workers and a bad moment, so the test creates that moment.

## Alternatives

| Alternative | Why not |
|---|---|
| A captcha, or blocking addresses | All visitors have one address behind Docker. A public service would do this in front of the platform. |
| Encrypting evidence in the database | The same program would hold the key. It helps against a stolen disk, which encryption of the disk also does. |
| Separate processes for the model and for repairs | Better, and named in the architecture. The worker holds the repair token, but the model's words never reach the code that uses it. |
| A separate database login for each process | Would protect the audit log from a taken-over API. Worth doing before real use. |
| A paid scanner | The three free ones found nothing to fix, and the mistakes above are not of a kind that a scanner finds. |

## How it can still fail

- A sentence in a log that persuades the model. The checks make sure that the evidence exists and not that the conclusion is right. A person decides, and sees the evidence.
- A secret with a shape that nobody thought of, if a cloud model is switched on.
- An account whose owner has left the company. It cannot be disabled yet.
- A weakness that is not on any list yet.

## Interview questions

**"How did you know that your login was safe?"**
I did not, so I measured it. I sent forty guesses at the same moment and counted how many were really compared with the password. It was ten, and my rule said five. Each request had read the count before the others had written theirs. I take a lock for that email first now, and a test sends 24 at once.

**"What does prompt injection mean here, and what do you do about it?"**
Logs and reports are written by other people and end up in the question to the model, so they can contain instructions. I assume that this will work one day. The model can only choose a cause from a list and cite evidence that exists. Ordinary code turns the cause into one of three repairs, and a person has to approve that exact one. The worst result is a wrong suggestion with the real evidence beside it.

**"You found a secret in a log. What do you do?"**
First I find out whether it ever happened, and who could have read it. Here it never had. If it had, I would replace the secret before anything else, because deleting a log does not take it back. Then I stop the cause, and not only that one line: errors are now logged without any variables.

## Exercise

`TRUNCATE` empties a table without calling the trigger that protects it. Write a migration that refuses it for `audit_log`, with a test that fails first. The tests themselves clean up with `TRUNCATE`, so you will also have to decide how they may. Begin with `backend/migrations/versions/0002_users.py` and `backend/tests/integration/conftest.py`.
