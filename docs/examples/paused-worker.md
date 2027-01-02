# INC-00001: Booking emails are not arriving

Sentinel AI wrote this from its stored records at 2027-01-02 06:26:07 UTC. Only the explanations marked as such come from an AI model. **The company and its faults are simulated.**

|  |  |
| --- | --- |
| Status | Resolved |
| Severity | P2 |
| Service | Not given |
| Reported by | Operator |
| Reported at | 2027-01-02 06:24:35 UTC |
| Resolved at | 2027-01-02 06:26:07 UTC, after 1 minute 32 seconds |

## Result

**Resolved.** A repair was carried out, and measurements showed that it worked.

## What was reported

> Customers started calling a few minutes ago to say they booked a parcel but never got the confirmation email. The website seems fine and new bookings go through.

## What was found

### Investigation 1, 2027-01-02 06:24:36 UTC

The cited evidence passed the checks. **This does not mean that the diagnosis is right.**

**Most likely cause: `worker_paused`.** The notification worker was told to leave the queue alone.

The AI model explained:

> The notification worker was explicitly paused at 06:22:35 UTC (log E12), which caused it to stop consuming messages from the queue. This explains why no notification emails are being sent (metric E4) and why the queue is filling up with waiting notifications (metric E5). The API and worker remain reachable (metrics E1, E2), and no errors or slowdowns are reported in the API (metrics E7, E8, E9, E10), ruling out other causes.

Supported by E4, E5, E12. Contradicted by E1, E2, E3, E7, E8, E9, E10, E11.

**Also possible: `worker_stopped`.** The notification worker is not running, and nothing restarts it.

The AI model explained:

> If the worker were stopped or crashed (worker\_stopped), the queue would still grow, but there would be no explicit log of it being paused (E12). However, the worker's heartbeat log (E14) shows it is still running but not sending emails, which aligns with it being paused rather than stopped. This is less likely than the primary cause but remains possible if the pause was unintentional.

Supported by E4, E5, E14. Contradicted by E1, E2, E12.

**Also possible: `mail_provider_down`.** The mail provider is not working.

The AI model explained:

> If the mail provider were down or refusing logins (mail\_provider\_down or mail\_login\_refused), the worker would likely log repeated failures to send emails. While there are some retry logs (E13), they are not unusual in frequency and occurred before the issue started. The worker's pause log (E12) directly explains the lack of emails, making this a secondary possibility.

Supported by E4, E13. Contradicted by E12, E14.

Evidence collected: 27 pieces. Cited above: 13. Those are quoted at the end.

Questions to the model `ministral-3:14b`: 1. Without an answer that passed the checks: 0. It read 3,771 tokens and wrote 470, in 12.0 seconds.

## What was done

### Repair 1: Resume the notification worker

Suggested for `notifier-worker` at 2027-01-02 06:24:48 UTC.

Approver **approved** it at 2027-01-02 06:24:49 UTC. Agreed after reading the evidence.

It was carried out and changed something.

Measured afterwards, without asking the model:

| Check | Readings | Passed |
| --- | --- | --- |
| Emails are being sent | 9.76, 5.8, 2.4, 2.16 | Yes |
| The queue is short or shrinking | 28, 0, 0, 0 | Yes |

## Timeline

| Time (UTC) | Who | What |
| --- | --- | --- |
| 2027-01-02 06:24:35 | Operator | Reported the incident |
| 2027-01-02 06:24:35 | Operator | Moved it from Open to Investigating |
| 2027-01-02 06:24:35 | Operator | Asked for an investigation |
| 2027-01-02 06:24:48 | Sentinel AI | Finished the investigation: completed, supported |
| 2027-01-02 06:24:48 | Sentinel AI | Suggested the repair `resume_worker` |
| 2027-01-02 06:24:48 | Sentinel AI | Moved it from Investigating to Awaiting approval |
| 2027-01-02 06:24:49 | Approver | Approved the repair `resume_worker` |
| 2027-01-02 06:24:49 | Sentinel AI | Moved it from Awaiting approval to Remediating |
| 2027-01-02 06:24:50 | Sentinel AI | Finished the repair `resume_worker`: done |
| 2027-01-02 06:24:50 | Sentinel AI | Moved it from Remediating to Verifying |
| 2027-01-02 06:26:07 | Sentinel AI | Measured the repair `resume_worker`: it worked |
| 2027-01-02 06:26:07 | Sentinel AI | Moved it from Verifying to Resolved |

## Evidence

### Cited by investigation 1

**E1** (metric)

```text
Bookings API reachable (1 is yes, 0 is no).
Average over the last minute: 1.
Usual: 1, typically 1 to 1 (05:14:36 to 06:14:36).
Compared with usual: usual.
One reading a minute: 1, 1, 1, 1, 1, 1, 1, 1, 1, 1.
```

**E2** (metric)

```text
Notification worker reachable (1 is yes, 0 is no).
Average over the last minute: 1.
Usual: 1, typically 1 to 1 (05:14:36 to 06:14:36).
Compared with usual: usual.
One reading a minute: 1, 1, 1, 1, 1, 1, 1, 1, 1, 1.
```

**E3** (metric)

```text
Parcels booked per second.
Average over the last minute: 1.69.
Usual: 2, typically 1.8 to 2.16 (05:14:36 to 06:14:36).
Compared with usual: usual.
One reading a minute: 1.68, 1.88, 1.44, 2.04, 1.72, 1.76, 1.96, 1.96, 2.04, 1.84.
```

**E4** (metric, unusual)

```text
Notification emails sent per second.
Average over the last minute: 0.
Usual: 2, typically 1.8 to 2.16 (05:14:36 to 06:14:36).
Compared with usual: lower than usual.
Unusual since: 06:22:51 UTC.
One reading a minute: 1.56, 1.96, 1.36, 2, 1.8, 1.84, 2.2, 1.84, 0, 0.
```

**E5** (metric, unusual)

```text
Notifications waiting in the queue.
Average over the last minute: 168.
Usual: 0, typically 0 to 0 (05:14:36 to 06:14:36).
Compared with usual: higher than usual.
Unusual since: 06:22:51 UTC.
One reading a minute: 0, 0, 0, 0, 0, 0, 0, 0, 109, 204.
```

**E7** (metric)

```text
Share of API requests that failed with a server error (0 to 1).
Average over the last minute: 0.
Usual: 0, typically 0 to 0 (05:14:36 to 06:14:36).
Compared with usual: usual.
One reading a minute: 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.
```

**E8** (metric)

```text
API response time in seconds, for the slowest 5% of requests.
Average over the last minute: 0.024.
Usual: 0.0239, typically 0.0238 to 0.0239 (05:14:36 to 06:14:36).
Compared with usual: usual.
One reading a minute: 0.0239, 0.0239, 0.0237, 0.0239, 0.0238, 0.0239, 0.0239, 0.0239, 0.0238, 0.024.
```

**E9** (metric)

```text
Share of the API's database connections that are in use (0 to 1).
Average over the last minute: 0.
Usual: 0, typically 0 to 0 (05:14:36 to 06:14:36).
Compared with usual: usual.
One reading a minute: 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.
```

**E10** (metric)

```text
Seconds that the API waited for the address service, for the slowest 5% of lookups.
Average over the last minute: 0.0232.
Usual: 0.0232, typically 0.023 to 0.0233 (05:14:36 to 06:14:36).
Compared with usual: usual.
One reading a minute: 0.0232, 0.0236, 0.0229, 0.023, 0.0226, 0.0233, 0.023, 0.0232, 0.023, 0.0234.
```

**E11** (log)

```text
parcels-api log, info: "request_finished"
1,388 in 10 minutes. Before that: 9,271 in 60 minutes.
These lines also appeared earlier.
06:24:34 UTC method=POST, route=/parcels, status=201, duration_ms=16.5
06:24:34 UTC method=GET, route=/parcels/{parcel_id}, status=200, duration_ms=1.7
```

**E12** (log, unusual)

```text
notifier-worker log, info: "consumption_paused"
1 in 10 minutes. Before that: 0 in 60 minutes.
This kind of line is new.
First at 06:22:35 UTC.
06:22:35 UTC
```

**E13** (log)

```text
notifier-worker log, warning: "mail_provider_retry"
13 in 10 minutes. Before that: 79 in 60 minutes.
These lines also appeared earlier.
First at 06:14:49 UTC.
The same in the newest 13: attempt=1.
06:22:13 UTC parcel_id=86004834-deab-4996-ad5b-cfca200a26e8, message_id=3bfbe877-4be9-46f7-b6a8-befafd9bbd1e
06:22:19 UTC parcel_id=c08c84e1-c307-4358-b5df-0dd14ef076bc, message_id=d05d7041-0437-484a-aaeb-f7e99176c83d
```

**E14** (log)

```text
notifier-worker log, info: "heartbeat"
40 in 10 minutes. Before that: 234 in 60 minutes.
These lines also appeared earlier.
06:24:15 UTC sent=0
06:24:30 UTC sent=0
```
