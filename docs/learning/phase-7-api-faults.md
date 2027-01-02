# Phase 7, second part: a second family of faults

A guided tour of three faults that make bookings slow or fail, and of two new repairs. Allow about an hour. This page gives away what each fault is, so read it after you have tried one.

## What it does

The first three faults all delay booking emails. These three all look like "booking a parcel fails" to a customer, and have different causes:

| Fault | Cause | What tells it apart | Repair |
|---|---|---|---|
| `kp-a1` | One kind of request never gives its database connection back | All five connections in use, and requests that wait for one | Restart the API |
| `kp-a2` | Another company's address service answers too late | Slow answers from that service, and a wait of 3 seconds | None, so a person takes over |
| `kp-a3` | A wrong time limit was deployed | The settings changed just before, and the API waits only 3 milliseconds | Roll the settings back |

The last two write the same error, `address_lookup_timeout`. Counting errors cannot separate them.

## Try it

With the simulated company running (see the [README](../../README.md)):

1. `docker compose -f compose.demo.yaml exec fault-injector fault start kp-a1`
2. Open <http://localhost:9090> and graph `database_connections_in_use` beside `database_connections_limit`.
3. Book a parcel: `curl -i http://localhost:8100/parcels -H 'content-type: application/json' -d '{"recipient_email": "sam@example.com", "suburb": "Carlton"}'`. After three seconds the answer is 503.
4. `docker compose -f compose.demo.yaml exec fault-injector fault reset`

From `demo/`, `uv run pytest tests/live` starts every fault, compares it with the others and repairs the three that have a repair. It takes about nine minutes. To test several copies of the company at once, give each run its own `KOOKABURRA_PROJECT`.

## Read the code in this order

| File | What to look for |
|---|---|
| `demo/src/kookaburra/parcels_api.py` | `manifest`: the line that fails, and the line after it that is then skipped |
| `demo/src/kookaburra/settings.py` | What happens when new settings make no sense |
| `demo/src/kookaburra/ops_control.py` | How the API is restarted without any access to Docker |
| `backend/src/sentinel/remediation/catalogue.py` | `effect`: what a person is told before approving, also the bad parts |
| `backend/src/sentinel/remediation/checks.py` | `SETTLING_TIME`, and why three checks are needed |
| `evals/sessions.py` | How ten copies of the company run side by side |

## Four ideas worth understanding

**1. A leak is a missing `finally`.** A connection is borrowed and has to be given back on every path, including the one where something fails. `with pool.connection()` does that. The faulty method borrows by hand, and an error between the two lines loses the connection for good. Each loss is harmless, and the fifth one stops everything.

**2. A restart treats the symptom.** It gives all connections back, and the mistake is still in the code. That is why the approval text says "this can happen again". A tool that reported this incident as fixed for good would be wrong.

**3. A restart needs no power over Docker.** The repair service writes one key in Redis. The API sees it, removes it and stops itself, and Docker's own restart policy starts it again. Access to Docker would be access to the whole computer.

**4. "No errors" is not the same as "healthy".** An API that nobody can reach has no errors. So three things are measured after a repair: parcels are being booked, almost no request fails, and answers are quick.

## What only a real run showed

The unit tests passed and four things were still broken:

- **The leak never started.** After an unexpected error the web server hangs up, and the injector tried to use the same connection again. The stand-in in the unit tests was too polite. It now hangs up too.
- **Ten copies did not fit.** Docker has room for about thirty networks when it chooses their addresses, and ten copies need thirty.
- **A second fault after a repair was refused.** The injector does not hear about repairs, so it believed that the first fault was still active.
- **The error was empty**, because the program printed it to the other output.

The last three were found by a rehearsal that plays two hours of steps in three minutes. Without it, three of ten recordings would have failed after an hour and a half.

## Alternatives

| Alternative | Why not |
|---|---|
| Real database trouble, such as slow queries | Harder to start and stop the same way each time, which an evaluation needs |
| A tool that breaks networks, such as Toxiproxy | One more service. The address service is ours, so it can simply answer late. |
| Restart containers through the Docker API | Whoever controls Docker controls the computer |
| Give the model the whole configuration | It would be long, and may hold passwords. One log line says what changed. |

## How it can fail

| Situation | What happens |
|---|---|
| The restart key is written while the API is down | It is obeyed once after the start, or is gone after 30 seconds |
| The connections leak again within minutes | The checks see that requests fail, and the incident goes to a person |
| A deployment changed two settings and one was right | The rollback undoes both. The approval text says so. |
| The address service is slow and the time limit is wrong too | Only one cause can be repaired at a time. The checks fail and a person takes over. |

## Interview questions

Try each one aloud before opening the answer.

<details><summary>1. A service stops answering, but its processor is idle. Where do you look?</summary>

At what it is waiting for. A pool of connections that is used up looks exactly like this: every request waits for one and then fails, and the processor has nothing to do. I would compare connections in use with the limit, and look for requests that time out after the same number of seconds. Then I would ask whether the connections are busy, which means slow queries, or never given back, which means a leak.
</details>

<details><summary>2. How can your system restart a service if nothing may control Docker?</summary>

The service restarts itself. The repair service has a Redis user that can delete two keys and write a third, and read none of them. The third asks the API to stop, and Docker's restart policy brings it back. A stolen token could restart that service, end a pause or undo a deployment. With access to Docker it could do anything on the machine.
</details>

<details><summary>3. Your tests passed, but the feature did not work. What did you change?</summary>

I made the stand-in behave like the real thing, so the test fails with the old code. Then I added a rehearsal that runs the real containers quickly, because some mistakes only exist between programs: addresses, ports and the order of steps. I keep both. The unit tests are quick and say where the mistake is, and the rehearsal shows what I did not think of.
</details>

## Your exercise

Repair the leak itself, in `manifest`.

1. First write a test that fails: ask for the list of a suburb without parcels six times, and then expect `connections_in_use` to be 0. It needs a real PostgreSQL.
2. Repair it in the smallest way, and decide what the list of an empty suburb should contain.
3. `kp-a1` needs the mistake. Do this on a branch of your own, and write down what you would say in the pull request.
