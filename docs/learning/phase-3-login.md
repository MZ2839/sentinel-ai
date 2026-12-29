# Phase 3, step 1: login and roles

A guided tour of how Sentinel AI knows who is asking. Allow about an hour.

## What it does

Every request except signing in, signing out and health checks now needs a known person. Each person has one role:

| | Read | Report and change incidents | Approve actions |
|---|---|---|---|
| Viewer | Yes | | |
| Operator | Yes | Yes | |
| Approver | Yes | Yes | Yes |

The approver role is used by [step 5](phase-3-repairs.md). It needs this first, because an approval from "someone" is worth nothing.

## Try it

From the project folder. The second command asks for a password of at least 12 characters.

```bash
docker compose up --build --detach --wait
docker compose exec api sentinel-user create --email you@example.com --name "Your Name" --role operator
```

Open <http://localhost:8000/docs>, run `POST /api/v1/auth/login`, then try the incident routes. Your browser keeps the cookie. Then create a viewer, sign in as them and try to report an incident.

## Read the code in this order

| File (in `backend/`) | What to look for |
|---|---|
| `src/sentinel/auth/permissions.py` | The whole permission system, in one table |
| `src/sentinel/auth/service.py` | `log_in`: count failures, check the password, store only a hash of the token |
| `src/sentinel/api/dependencies.py` | `require`, which turns a permission into something a route can ask for |
| `src/sentinel/core/audit.py` | The second append-only log, and why it is separate from incident timelines |
| `tests/integration/test_access.py` | The test that checks every route in the app |

## Five ideas worth understanding

**1. Sessions, not JWTs.** A JWT carries the person's role inside it, signed so that it cannot be altered. No database lookup is needed, but it stays valid until it expires. If you remove someone's approver role, their token still says approver. Here the role is read from the database on each request, so changes apply at once. The cost is one small query per request.

**2. Two kinds of hash.** Passwords use Argon2id, which is slow and needs a lot of memory, because people choose passwords that can be guessed. Session tokens use SHA-256, which is fast, because nobody can guess 256 random bits. Using the slow one for tokens would slow every request and add nothing.

**3. Not revealing who has an account.** A wrong email and a wrong password give the same message, and both do the same slow hash, so the time taken does not give it away either.

**4. A cookie is sent by the browser, not by the person.** If you are signed in and visit a hostile page, that page can make your browser send requests here. `SameSite=Strict` stops other websites, but browsers count every port on localhost as the same site. So the API also checks `Sec-Fetch-Site`, a label that browsers add and page scripts cannot change.

**5. Test the rule, not the examples.** Checking that three routes need a login says nothing about the fourth. `test_access.py` asks the app for its full list of routes and checks them all. Its first version found no routes, because this FastAPI version stores them differently, and would have passed. A line that says "the list must include these known routes" is what caught it.

## How it can fail

| Situation | What happens |
|---|---|
| Five wrong passwords for one email | 429 for 15 minutes, even with the right password. People already signed in are not affected. |
| Someone does that to you on purpose | You cannot sign in for 15 minutes. This is the price of a limit per email. |
| Many wrong logins for many emails | Each one uses about 64 MB while it is checked, and nothing limits the total. This has to be solved before the API is open to the internet. |
| The API is served over plain HTTP elsewhere | Browsers ignore the login cookie, because it is HTTPS-only unless `SENTINEL_COOKIE_SECURE` is `false` |
| Someone leaves the team | **There is no way to disable an account yet.** That is your exercise. |

## Interview questions

Try each one aloud before opening the answer.

<details><summary>1. An attacker gets a copy of your database. What can they do?</summary>

They can read incidents, names and email addresses. They cannot sign in with the session table, because it holds only hashes of the tokens. They can try to guess passwords, but each guess costs time and memory, so long passwords should hold. Everyone should still change theirs.
</details>

<details><summary>2. Why check permissions in the backend when the interface will hide the buttons?</summary>

The interface is only one client, and anyone can call the API directly. Hiding a button is a convenience, and the backend check is the control.
</details>

<details><summary>3. Why keep the audit log and the incident timeline apart?</summary>

They answer different questions for different readers. A timeline says what happened to one incident, and everyone working on it reads it. The audit log says who signed in or was refused across the whole system, and holds email addresses that a timeline should not show.
</details>

## Your exercise

Make it possible to disable an account: `sentinel-user disable --email sam@example.com`.

1. Write the tests first in `tests/integration/test_auth_service.py`. A disabled person cannot sign in, **and** is signed out everywhere at once.
2. Add a `disabled_at` column with a migration. Why a time and not a yes or no?
3. Decide what message a disabled person sees when they sign in with the right password, and be ready to defend it.
4. Record it in the audit log.

Why not delete the account? Try it in the database and read the error.
