# Phase 2: the simulated company

A guided tour of Kookaburra Parcels, the company that Sentinel AI will investigate. Allow about 90 minutes, including breaking it yourself.

## What it does

Fake customers book about two parcels a second. The API saves each booking and queues a message. A worker takes messages from the queue and "sends" emails. Prometheus collects metrics and Loki collects logs. A fault injector can break the system in three ways, and undo each one.

Because we choose the fault, we know the true cause. That is what will let Phase 8 score the AI's diagnoses.

## Try it

From the project folder:

```bash
docker compose -f compose.demo.yaml up --build --detach --wait
alias fault='docker compose -f compose.demo.yaml exec fault-injector fault'
fault status
fault start kp-q1
```

Before reading [scenarios/](../../scenarios/README.md), try to diagnose it yourself. Use Prometheus at <http://localhost:9090> and these queries:

| Question | Prometheus query |
|---|---|
| How long is the queue? | `notification_queue_depth` |
| Is each service up? | `up` |
| How fast do bookings arrive? | `sum(rate(parcels_booked_total[30s]))` |
| How fast are emails sent? | `sum(rate(notifications_sent_total[30s]))` |

For the worker's logs in Loki:

```bash
curl -sG localhost:3100/loki/api/v1/query_range --data-urlencode 'query={service="notifier-worker"}' --data-urlencode limit=20
```

Then run `fault reset` and try `kp-q2` and `kp-q3`. You are doing the job the AI will do in Phase 3.

## Read the code in this order

| File | What to look for |
|---|---|
| `demo/src/kookaburra/notifier.py` | `step`: the message moves to an "in-flight" list, is sent, then is removed |
| `demo/src/kookaburra/faults.py` | How small each fault is, and what `_reset` undoes |
| `scenarios/kp-q2.toml` | A fault described as queries that anyone can check |
| `compose.demo.yaml` | Which service is on which network, and the two Redis users |
| `demo/tests/live/test_live.py` | How each claim about the faults is tested |

## Five ideas worth understanding

**1. One symptom, three causes.** In every fault the customer sees late emails and the queue grows. Only the evidence differs:

| | Worker up? | Emails sent? | Bookings | Logs |
|---|---|---|---|---|
| Paused | Yes | None | Normal | One line saying it paused |
| Malformed message | Mostly down | None | Normal | The same message fails again and again |
| Traffic surge | Yes | Full speed | About 10 times normal | Nothing unusual |

If each symptom had one cause, a lookup table would beat the AI.

**2. At-least-once delivery.** If the worker removed a message and then crashed, that email would be lost. So it keeps the message in a second list until the email is sent, and puts it back after a crash. The cost is that some emails may be sent twice, and that one bad message can crash the worker forever. That is the `kp-q2` fault, often called a poison message.

**3. Counters, gauges and rates.** A counter only goes up, such as emails sent. A gauge goes up and down, such as queue length. A raw counter says little, so we ask for its `rate`. Rates also cope with a counter returning to zero when the worker restarts.

**4. Measure from the outside.** The queue length is reported by the API and not by the worker. If the worker reported it, the number would vanish at the moment it mattered most.

**5. Isolation has to be tested.** The first design put the fault injector on a separate network and published its port to this computer only. A test from the investigator's network still reached it, through Docker Desktop's `host.docker.internal`. It now publishes no port at all, and a live test checks that route.

## How it can fail

| Situation | What happens |
|---|---|
| You forget to reset a fault | It ends by itself after 30 minutes |
| The fault injector restarts | It resets everything, because it only remembers the active fault in memory |
| `kp-q2` runs for several minutes | Docker waits up to a minute between restarts, so recovery after a reset can take that long |
| Redis is down | The queue length is reported as unknown (`NaN`) and not as zero. New bookings are saved but return an error. |
| The API crashes between saving a booking and queueing its message | That email is never sent. This is a known gap in the demo company. |

## Interview questions

Try each one aloud before opening the answer.

<details><summary>1. How do you know the AI is not just reading the answer?</summary>

The fault injector is not scraped, its logs are not collected, and the investigator's network cannot reach it. Fault IDs are meaningless codes. A live test runs all three faults, then searches every log line and metric for words that would give the simulation away. This does not prove that the evidence is as hard to interpret as in a real company, and the results have to say so.
</details>

<details><summary>2. Why not collect logs through the Docker socket, as most guides do?</summary>

Anything that can use the Docker socket can start a privileged container and take over the host. Here the services write to a shared volume that the collector can only read. The cost is that every service has to be set up to write a file, and that we lose the logs of containers we did not write, such as PostgreSQL.
</details>

<details><summary>3. The queue is growing. Why is an alert on queue length alone a poor one?</summary>

A thousand messages is nothing to a worker that sends a thousand a second, and a disaster for one that sends two. The age of the oldest message says how long customers are waiting, whatever the traffic. The exercise below adds it.
</details>

## Your exercise

Add a gauge called `notification_oldest_age_seconds` to the bookings API: how long the oldest waiting message has been in the queue.

1. Write the test first in `demo/tests/unit/test_parcels_api.py`. Cover an empty queue as well.
2. Decide what an empty queue should report, and be ready to defend it.
3. The API's Redis user is not allowed to run the command you will need. Find the refusal, then allow that one command and no more.
4. Run `kp-q1`, then `kp-q3`, and compare the new metric with the queue length. Which one would you put on an alert?

Hint: messages are pushed onto the left of the list and taken from the right, and each one contains `queued_at`.
