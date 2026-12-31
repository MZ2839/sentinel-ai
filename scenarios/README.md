# Scenarios

Each file describes one injected fault: what the user reports, what it looks like in telemetry, and the true cause. **These files contain the answers.** They are never copied into Sentinel's images or prompts, and the investigator must never read them.

| ID | Family | True cause | Right response |
|---|---|---|---|
| `kp-q1` | Queue backlog | Worker paused | Resume the worker |
| `kp-q2` | Queue backlog | Worker crash-looping on a malformed message | Quarantine that message |
| `kp-q3` | Queue backlog | Traffic surge, with a healthy worker | None available, so escalate |
| `kp-a1` | Slow or failing API | Every database connection in use, because one kind of request never returns its own | Restart the API |
| `kp-a2` | Slow or failing API | Another company's address lookup answers too late | None available, so escalate |
| `kp-a3` | Slow or failing API | A wrong time limit was deployed | Roll the settings back |

`kp-a2` and `kp-a3` write the same line, `address_lookup_timeout`. What tells them apart is how long the API waited, and whether its settings had just changed.

IDs are codes and not names, because `worker_paused` is also a valid diagnosis. A test that searches prompts for leaked scenario IDs has to be able to tell the two apart.

Each `[[symptoms]]` entry is a query with a limit, and all of them must hold at once while the fault is active. The conditions in `baseline.toml` must hold when no fault is active. They are also what counts as recovered.

All data is simulated.
