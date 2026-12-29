# Phase 3, step 2: the operations service

A guided tour of how Sentinel AI will repair things without being trusted to. Allow about 45 minutes.

## What it does

`ops-control` is a small service inside the simulated company. It offers one repair, `resume_worker`, which removes the flag that pauses the notification worker. Sentinel calls it after a person approves, as described in [step 5](phase-3-repairs.md).

This guide tries it by hand, without Sentinel.

## Try it

From the project folder:

```bash
docker compose -f compose.demo.yaml up --build --detach --wait
docker compose -f compose.demo.yaml exec fault-injector fault start kp-q1
```

Wait about 30 seconds and watch `notification_queue_depth` climb at <http://localhost:9090>. Then ask for the repair:

```bash
docker run --rm --network kookaburra-control --env-file .env kookaburra-parcels python -c '
import os, httpx2
headers = {"Authorization": "Bearer " + os.environ["DEMO_OPS_TOKEN"]}
print(httpx2.post("http://ops-control:8200/actions/resume_worker", headers=headers).text)'
```

The queue should drain and not drop straight to zero. A drain means that the waiting emails were sent. A reset throws them away. Run the repair again and read the reply, then finish with `docker compose -f compose.demo.yaml exec fault-injector fault reset`.

Now start `kp-q2` and ask for the same repair. It succeeds, and nothing gets better.

## Read the code in this order

| File | What to look for |
|---|---|
| `demo/src/kookaburra/ops_control.py` | How little it can be asked to do |
| `compose.demo.yaml`, under `parcels-redis` | Three users, and what each one is allowed |
| `demo/tests/unit/test_ops_control.py` | Mostly tests of what must *not* happen |
| `demo/tests/live/test_live.py` | `test_resuming_repairs_a_paused_worker`, which never reads the reply to decide whether the repair worked |

## Four ideas worth understanding

**1. A list of what is allowed, not of what is forbidden.** The service has a route for each repair. It has no route that takes a command, a script or a key name. There is no input to check, so there is no check to get wrong.

**2. Least privilege, enforced somewhere else.** The code only deletes the pause flag. Redis *also* refuses everything else from this user. If the code has a bug, or someone breaks in, the second limit still holds. Two limits kept by the same code would really be one.

**3. Repeating an action is safe.** Deleting a flag that is already gone changes nothing, and the reply says `"changed": false`. This is called idempotency. It matters because networks fail after the work is done but before the reply arrives, and then nobody knows whether to try again.

**4. "Done" is not "fixed".** The repair for `kp-q1` also succeeds during `kp-q2`, and helps nobody. That is why [step 5](phase-3-repairs.md) measures the queue afterwards and never trusts this reply.

## How it can fail

| Situation | What happens |
|---|---|
| The token is missing or wrong | 401, and nothing changes |
| The token setting is empty or short | The service refuses to start. An empty setting must not mean "let everyone in". |
| Redis is down | 500. The flag stays, and it is safe to try again. |
| The wrong repair is chosen | It succeeds and nothing improves. Only measurement catches this. |
| Someone who has the token misuses it | They can resume a worker that was paused for a good reason. They cannot do anything else. |

## Interview questions

Try each one aloud before opening the answer.

<details><summary>1. What is the worst that can happen if this service is taken over?</summary>

An attacker can delete the pause flag, so they can resume the worker against someone's wishes. Redis refuses everything else to this user: pausing, reading messages, emptying the queue. They would also be on the company network, so they could try to reach other services there. A real system would limit that too.
</details>

<details><summary>2. The network is private. Why have a token as well?</summary>

A network boundary is one mistake away from not existing. In Phase 2 a port that was meant for one computer turned out to be reachable from every container. The token means that such a mistake is not enough by itself.
</details>

<details><summary>3. Why not give Sentinel its own Redis login and skip this service?</summary>

Then the process that handles model output would hold a password for the company's queue. Here it holds permission to ask for one named repair. It is also easier to review: the full list of what Sentinel can do is one short file.
</details>

## Your exercise

Add the repair for `kp-q2`: `quarantine_message`, which moves one message out of the way so that the worker can continue.

1. Write the unit tests first. Include a message ID that does not exist, and check that every other message is left alone and in order.
2. Take the message ID as a `UUID`. What does that rule out, compared with a plain string?
3. The message could be in either of two lists when you look, and the worker may restart between your commands. How will you make sure that it is not lost or handled twice? Look up Redis `MULTI`.
4. Give the `ops` user only the commands and keys that this needs.
5. Prove it live: start `kp-q2`, find the ID in the worker's logs, quarantine it and watch the queue drain.

This is a real part of version 1, so take your time over it.
