# Evaluation cases

Forty incidents with known answers. They are used to measure how often Sentinel AI names the right cause, and to compare it with simpler methods.

**State:** all forty cases have evidence. [The first run](results/2026-12-29T093448Z-development.md) scored the first ten development cases: 10 of 10 for simple rules and 5 of 10 for the full version. After [two rounds of changes](../docs/learning/phase-8-evaluation.md#what-changing-the-evidence-did) the full version got [7 of 10](results/2026-12-30T070204Z-development.md). With ten newer cases, [all twenty development cases](results/2027-01-02T050520Z-development.md) gave 16 for the rules and 14 for the full version, which found every fault that has no rule. **[The held-out cases](results/2027-01-02T052409Z-held-out.md) were scored once: 16 of 20 for the full version and 9 for the rules.** They cannot be used again. [The guide](../docs/learning/phase-8-evaluation.md#what-the-held-out-cases-showed) explains each mistake. All data comes from a simulated company.

| File | Contents |
|---|---|
| `cases.toml` | What the user reported, where the evidence comes from, and what was done to the simulated company |
| `answers.toml` | The right cause for each case, and why |
| `recordings/` | The evidence for each case, made by `record.py`. Two development cases use older recordings in `backend/tests/recordings/`. |
| `sessions.py` | Plays the steps that the cases come from, each session in its own copy of the simulated company |
| `run.sh` | Starts the evaluation. `run.py`, `rules.py`, `scoring.py` and `report.py` do the work. |
| `results/` | What each run found, with the version and settings that produced it |

None of this is ever copied into Sentinel's images. Only a case's title and description reach the model, together with its evidence.

## Two halves

| | Development | Held out |
|---|---|---|
| Purpose | Find mistakes and correct them | Find out how good the final version is |
| How often it is run | As often as needed | Once, on the final configuration |
| Evidence of cases 01 to 10 | Eight were read back from Prometheus and Loki, and two are earlier recordings | Recorded by sessions 1 to 4 |
| Evidence of cases 11 to 20 | Recorded by sessions 5 to 7 | Recorded by sessions 8 to 10 |

| What is wrong | Development | Held out |
|---|---|---|
| `kp-q1`, the email worker is paused | 4 | 4 |
| `kp-q2`, one bad message | 3 | 2 |
| `kp-q3`, too many bookings | 3 | 2 |
| `kp-a1`, database connections are not given back | 2 | 2 |
| `kp-a2`, another company's service is slow | 2 | 2 |
| `kp-a3`, a wrong time limit was deployed | **0** | 3 |
| Waiting emails were deleted | 0 | 1 |
| Nothing is wrong any more, or nothing ever was | 6 | 4 |

`kp-a3` is only in the held-out half on purpose. It shows what happens with a fault that nobody has tuned for. It does have a runbook, as it would in a real company.

Cases made close together share some of their history. They always stay in the same half, so that nothing learned from one half gives away the other. Each session begins with 75 quiet minutes, because the evidence reaches back an hour.

The thirty newer recordings come from one run of `sessions.py` on 2 January 2027. An earlier run was stopped after `held-01` and `held-09`. Both were recorded again with the rest, so that all held-out cases come from the same version of the company. Nobody had opened or scored the old files.

`sessions.py` also notes whether each fault showed its usual signs when its case was recorded. In six cases one sign was missing: `dev-17`, `dev-18`, `held-04`, `held-06`, `held-12` and `held-20`. Those checks look back two or five minutes, because they were written for tests right after a fault starts. By then the one line about a pause or a new setting was older than that, and a crashing worker was restarting less often. The evidence itself covers 70 minutes, so nothing is missing from it. This was confirmed in the two development cases. The held-out recordings were not opened to check until they had been scored.

## How the answers were chosen

They were written before the cases they belong to were recorded or scored. A label chosen after seeing a result tends to agree with it. Claude wrote them at the developer's request. It read them all again on 31 December 2026, before any held-out case was scored, and the developer left the open questions to it. No second person has checked them, so they are weaker than labels from two people. To review one, or to write a new one:

1. Read the case, then the fault's file in [`scenarios/`](../scenarios/README.md).
2. Choose from the list in [`causes.py`](../backend/src/sentinel/investigations/causes.py), or write `none` if nothing is wrong with the company's systems.
3. The answer is **what is still wrong, for the thing that the report describes, when the evidence was taken**. If it has been put right, the answer is `none`, even when an earlier fault explains the report.
4. Use `also_accept` only if you would defend the other cause to an interviewer. Each entry makes the test easier.
5. Give the reason in one sentence.

Most are quick. These are open to argument:

| Case | Question | Chosen | The case against it |
|---|---|---|---|
| `kp-q2` cases | One bad message arrives, and the worker crashes on it. Is the fault in the message or in the code? | `malformed_message` | A good worker would set a bad message aside, so the code is weak too. No cause in the list says that, because `bad_release` needs a new version. |
| `dev-10` | Nothing is wrong now, but some earlier emails were deleted. Does the report ask about those? | `none`, and `messages_lost` is also accepted | Accepting two answers makes the case easier. |
| `dev-09`, `held-05` | The pause is over, but it does explain what the report describes. | `none` | The model explains the pause in `dev-09` correctly and is still marked wrong. But `worker_paused` leads to a repair that changes nothing. The label was not changed after seeing that. |
| `held-10` | A pause came first, and then the waiting emails were deleted. Which one explains the report? | `messages_lost` | Without the pause, no emails would have been waiting. The rules cannot give this answer at all, so the case favours the model. |

## How answers will be scored

- For a fault, the first cause that Sentinel names must be the right one or one that is also accepted.
- For `none`, any answer is right unless its outcome is `supported`, because only a supported diagnosis can suggest a repair. This is the rule used in the first live test.
- No answer at all is wrong, even when nothing is broken. The model may try three times to give one that passes the checks.
- When a case is repeated, it counts once, by majority. Repeats are not new cases. Each repeat asks the questions in a different order, because an answer can depend on what the model was asked just before.
- A wrong answer that is `supported` is counted separately. It is the most harmful kind, because a person may be asked to approve a repair for it.

## Set-ups that are compared

| Name | Metrics and logs | Runbooks | Model |
|---|---|---|---|
| `rules` | Yes | No | No |
| `no-runbooks` | Yes | No | Yes |
| `full` | Yes | Yes | Yes |
| `rules-first` | Yes | Yes | Only if no rule fits |

`rules-first` is worked out from the answers of `rules` and `full`. Sentinel does not work that way.

The rules were written by someone who knew the three email faults, and they can never find anything else. No rules were added for the three API faults, on purpose. The rules are therefore a hard baseline on the email cases, and the API cases show whether the model finds what nobody wrote a rule for. Writing three more rules would be easy, and then the next new fault would be missed in the same way. The model chooses from 21 causes, or says that it does not know.

## Limits

- **Twenty held-out cases are few.** At 80% correct, the 95% confidence interval runs from about 58% to 92%. Results show large differences only.
- **Six faults from two families.** Nothing here shows how Sentinel would do on other kinds of fault.
- **The halves are not equally hard.** Seven held-out faults are API faults, against four, and those turned out to be the easy ones for the model. More of the held-out reports are vague or misleading. In the first ten development cases no fault had been running for longer than two minutes, so what was tuned on them may not suit an older fault.
- **The first ten development cases are familiar.** Most come from earlier trials whose results are already known, so a good result on them proves little.
- **One author.** Claude wrote the faults, the runbooks, these reports and the answers. Nobody independent has checked a label, so a shared misunderstanding would not show.
- **Evidence read back later is slightly more complete.** Repeating the four investigations of 28 December gave the same metrics and the same "unusual" marks. Only the last two or three seconds of logs differed.
