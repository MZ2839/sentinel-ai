# INC-00002: Every booking is refused

Sentinel AI wrote this from its stored records at 2027-01-02 06:39:20 UTC. Only the explanations marked as such come from an AI model. **The company and its faults are simulated.**

|  |  |
| --- | --- |
| Status | Escalated |
| Severity | P2 |
| Service | Not given |
| Reported by | Operator |
| Reported at | 2027-01-02 06:39:10 UTC |

## Result

**Not resolved.** It was handed to a person. There is no permitted repair for this cause.

## What was reported

> Since a few minutes every booking is refused at once. Looking up older parcels works.

## What was found

### Investigation 1, 2027-01-02 06:39:11 UTC

The cited evidence passed the checks. **This does not mean that the diagnosis is right.**

**Most likely cause: `dependency_timeout`.** Another company's service that the API calls is too slow.

The AI model explained:

> The sudden drop in bookings and notifications (E3, E4) combined with a 100% server error rate (E7) and the appearance of \`address\_lookup\_timeout\` errors (E11) strongly suggests that the API is timing out while waiting for the address lookup service. The configuration change (E12) reduced the \`address\_lookup\_timeout\_seconds\` from 3.0 to 0.003, which is unrealistically low and would cause the API to abandon waiting almost immediately, leading to timeouts and failed bookings. The logs (E13) show 503 errors (service unavailable) for POST requests to \`/parcels\`, consistent with a dependency failure.

Supported by E3, E4, E7, E11, E12, E13. Contradicted by E1, E2, E5, E9, E10.

**Also possible: `bad_configuration`.** A wrong setting was deployed.

The AI model explained:

> The configuration change (E12) at 06:37:12 UTC, which altered the \`address\_lookup\_timeout\_seconds\` setting, could indicate a misconfiguration or a bug in the deployment process. This aligns with the sudden onset of failures and the \`configuration\_changed\` log entry. While the root cause is likely the dependency timeout, the misconfiguration is the immediate trigger that caused the system to fail.

Supported by E7, E11, E12, E13. Contradicted by E1, E2, E5, E9.

Evidence collected: 30 pieces. Cited above: 11. Those are quoted at the end.

Questions to the model `ministral-3:14b`: 1. Without an answer that passed the checks: 0. It read 3,993 tokens and wrote 555, in 8.3 seconds.

## What was done

No repair was suggested.

## Timeline

| Time (UTC) | Who | What |
| --- | --- | --- |
| 2027-01-02 06:39:10 | Operator | Reported the incident |
| 2027-01-02 06:39:10 | Operator | Moved it from Open to Investigating |
| 2027-01-02 06:39:10 | Operator | Asked for an investigation |
| 2027-01-02 06:39:19 | Sentinel AI | Finished the investigation: completed, supported |
| 2027-01-02 06:39:19 | Sentinel AI | Moved it from Investigating to Escalated. There is no permitted repair for this cause. |

## Evidence

### Cited by investigation 1

**E1** (metric)

```text
Bookings API reachable (1 is yes, 0 is no).
Average over the last minute: 1.
Usual: 1, typically 1 to 1 (05:29:11 to 06:29:11).
Compared with usual: usual.
One reading a minute: 1, 1, 1, 1, 1, 1, 1, 1, 1, 1.
```

**E2** (metric)

```text
Notification worker reachable (1 is yes, 0 is no).
Average over the last minute: 1.
Usual: 1, typically 1 to 1 (05:29:11 to 06:29:11).
Compared with usual: usual.
One reading a minute: 1, 1, 1, 1, 1, 1, 1, 1, 1, 1.
```

**E3** (metric, unusual)

```text
Parcels booked per second.
Average over the last minute: 0.
Usual: 1.96, typically 1.76 to 2.12 (05:29:11 to 06:29:11).
Compared with usual: lower than usual.
Unusual since: 06:37:41 UTC.
One reading a minute: 2.04, 2.04, 2.08, 1.76, 2.24, 1.72, 1.88, 2.24, 0, 0.
```

**E4** (metric, unusual)

```text
Notification emails sent per second.
Average over the last minute: 0.
Usual: 1.96, typically 1.76 to 2.12 (05:29:11 to 06:29:11).
Compared with usual: lower than usual.
Unusual since: 06:37:26 UTC.
One reading a minute: 2.04, 2, 2.08, 1.76, 2.16, 1.76, 1.92, 2.32, 0, 0.
```

**E5** (metric)

```text
Notifications waiting in the queue.
Average over the last minute: 0.
Usual: 0, typically 0 to 0 (05:29:11 to 06:29:11).
Compared with usual: usual.
One reading a minute: 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.
```

**E7** (metric, unusual)

```text
Share of API requests that failed with a server error (0 to 1).
Average over the last minute: 1.
Usual: 0, typically 0 to 0 (05:29:11 to 06:29:11).
Compared with usual: higher than usual.
Unusual since: 06:37:26 UTC.
One reading a minute: 0, 0, 0, 0, 0, 0, 0, 0, 1, 1.
```

**E9** (metric)

```text
Share of the API's database connections that are in use (0 to 1).
Average over the last minute: 0.
Usual: 0, typically 0 to 0 (05:29:11 to 06:29:11).
Compared with usual: usual.
One reading a minute: 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.
```

**E10** (metric)

```text
Seconds that the API waited for the address service, for the slowest 5% of lookups.
Average over the last minute: 0.00478.
Usual: 0.0232, typically 0.023 to 0.0233 (05:29:11 to 06:29:11).
Compared with usual: usual.
One reading a minute: 0.0233, 0.023, 0.023, 0.0228, 0.0229, 0.0232, 0.0232, 0.0228, 0.0049, 0.00479.
```

**E11** (log, unusual)

```text
parcels-api log, error: "address_lookup_timeout"
237 in 10 minutes. Before that: 0 in 60 minutes.
This kind of line is new.
The same in the newest 20: waited_seconds=0.003.
06:39:08 UTC
06:39:09 UTC
```

**E12** (log, unusual)

```text
parcels-api log, info: "configuration_changed"
1 in 10 minutes. Before that: 0 in 60 minutes.
This kind of line is new.
First at 06:37:12 UTC.
06:37:12 UTC version=7 -> 8, address_lookup_timeout_seconds=3.0 -> 0.003
```

**E13** (log)

```text
parcels-api log, info: "request_finished"
1,479 in 10 minutes. Before that: 9,152 in 60 minutes.
These lines also appeared earlier.
The same in the newest 20: method=POST, route=/parcels, status=503.
06:39:08 UTC duration_ms=4.9
06:39:09 UTC duration_ms=5.3
```
