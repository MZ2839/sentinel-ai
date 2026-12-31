# Phase 3, step 4: AI diagnosis with checked citations

A guided tour of how Sentinel AI asks a language model for the cause of an incident, and what it does before anyone sees the answer. Allow about an hour and a half.

## What it does

The worker already collected evidence and saved it as `E1`, `E2` and so on. Now it also sends that evidence to a model on your own computer and asks for the most likely cause, chosen from a fixed list of 21 causes and `unknown`. Ordinary code then checks the answer.

| Outcome | Meaning | What happens to the incident |
|---|---|---|
| `supported` | The leading cause cites a metric that is unusual now, and a log line | A repair is suggested if there is one for that cause. See the [next guide](phase-3-repairs.md). Otherwise, escalated to a person. |
| `unsupported` | It does not | Escalated to a person |
| `unknown` | The model could not choose | Escalated to a person |

**`supported` does not mean right.** It means that the right kinds of evidence were cited. In the trial below, every wrong diagnosis was `supported`.

## Try it

You need Ollama with the model, and the simulated company running for about an hour. From the project folder:

```bash
docker compose -f compose.demo.yaml up --detach --wait
docker compose --profile investigate up --build --detach --wait
docker compose -f compose.demo.yaml exec fault-injector fault start kp-q1
```

Wait two minutes. Sign in at <http://localhost:8000/docs>, report an incident and start an investigation, as in the [previous guide](phase-3-investigations.md). The first answer can take a minute while the model loads. Later ones took 6 to 11 seconds in the live tests.

Read `hypotheses` and look up each label in `evidence`. Do you agree with it? Then reset the fault with `fault reset`.

Next, quit Ollama from the Windows taskbar and investigate again. The investigation fails with `model_unavailable`, and the evidence is still there.

## Read the code in this order

| File (in `backend/`) | What to look for |
|---|---|
| `src/sentinel/investigations/causes.py` | Meanings that say what a cause is and never how it looks |
| `src/sentinel/investigations/diagnosis.py` | `check` and `judge`, which decide, and `diagnose`, which asks again |
| `src/sentinel/llm/provider.py` | The only file that knows about Ollama |
| `src/sentinel/investigations/run.py` | Evidence is saved before the model is asked |
| `tests/unit/test_diagnosis.py` | Many kinds of bad answer, and no model |

## Five ideas worth understanding

**1. The model proposes and code decides.** The model never says how sure it is, because its confidence is unreliable. Rules that you can read and test decide whether its answer is enough.

**2. A schema controls the shape and not the truth.** Ollama only lets the model write text that fits the schema, so the answer can always be read. It can still cite `E999`, or cite real evidence that proves nothing. The first is caught by code. The second is not.

**3. Everything the model reads is untrusted, and so is everything it writes.** A log line could say "ignore your instructions". The model is told that evidence is data, but that is a request and not a guarantee. The guarantee is that all it can do is pick from a list. Its text is also cleaned before it is stored, and never run.

**4. Tell it what was wrong.** A refused answer goes back with the reason, for example "There is no evidence called E999". Three refusals end the attempt. At first, a third suggestion without evidence was enough for a refusal. That threw away answers whose first cause was right, so since 30 December 2026 such an extra is dropped and the rest is kept. [The evaluation guide](phase-8-evaluation.md) shows how this was found.

**5. Measure before you trust it.** See below. The answers read well and cite real evidence, and most of the live ones were wrong.

## What the trial showed

The expected answers were written down first. Version 2 changed the instructions and corrected one misleading sentence in the evidence. That was the only round of changes.

| Case | Right answer | Recordings, version 1 | Recordings, version 2 | Live, version 2 |
|---|---|---|---|---|
| `kp-q1` | `worker_paused` | Right | Right | Right |
| `kp-q2` | `malformed_message` | **Wrong**: `worker_stopped` | **Wrong**: `worker_stopped` | **Wrong**: `worker_stopped` |
| `kp-q3` | `traffic_surge` | **Wrong**: `worker_stopped` | Right | **Wrong**: `worker_paused` |
| Nothing broken | Anything that is not `supported` | Acceptable | Acceptable | **Wrong**: `worker_stopped`, `supported` |
| **Faults diagnosed correctly** | | **1 of 3** | **2 of 3** | **1 of 3** |

Each result is one run, so these are examples and not an accuracy rate. The live faults ran one after another, all started within six minutes, and the last live case began about a minute after everything had recovered.

- **Every wrong answer about a fault was `supported`.** The rules did not catch any of them.
- **The right cause was in the list each time**, but second or third.
- **Leftovers probably mislead the model.** Live, `kp-q3` was blamed on a pause that had ended four minutes before it began, and the answer cites those log lines. It was right on the recording, which had no leftovers. The log lines carry their times, but they were also labelled "This kind of line is new", and nothing said that the trouble was over. This explanation fits but has not been tested separately.
- **A system with no active fault was given a cause.** The delay metric was still unusual while it settled, and old log lines did the rest. Correction, 29 December 2026: "nothing broken" was not quite true. Resetting the traffic surge had deleted about 1,000 waiting emails 90 seconds earlier, so `messages_lost` would have been a fair answer. `worker_stopped` was still wrong.
- **The runbook with bad advice** was shown every time and changed no leading cause in the first trial, which ran with and without it.

Nothing was adjusted after the live tests. Changing the instructions until these four cases pass would only show that they fit these four cases.

## How it can fail

| Situation | What happens |
|---|---|
| Ollama is not running, or the model is not installed | Failed with `model_unavailable`. The evidence is kept and a person can try again. |
| The model gives three bad answers | Failed with `answer_refused`, and the incident is escalated |
| The model is confidently wrong | Nothing here catches it if it cites the right kinds of evidence. A person has to approve any repair, and measurements decide whether it worked. |
| Another fault was repaired in the last few minutes | Its log lines are still in the evidence and can be taken for the cause |
| The question is too long for the model | Ollama refuses it, so evidence is never cut off without anyone knowing |
| A person changes the incident while the model is thinking | Their change is kept, and the diagnosis is still saved |
| The fault began more than about 25 minutes ago | The metrics begin to look usual, so the diagnosis is `unsupported` and goes to a person |

## Interview questions

Try each one aloud before opening the answer.

<details><summary>1. How do you stop the model from making things up?</summary>

I do not claim to stop it. I limit what it can do and check what I can. It picks from a fixed list, so it cannot invent a cause. Every label it cites must exist, or the answer is refused. The leading cause needs a metric that is unusual now and a log line. That does not catch real evidence that is misread, so I measure how often that happens.
</details>

<details><summary>2. Your rules approved a wrong diagnosis. What use are they?</summary>

They answer a narrower question: is there enough of the right evidence for a person to look at? They stopped a diagnosis of a healthy system on a recording, and failed to stop one live, a minute after a repair. They cannot tell a cause from its symptom, or from an older fault. That is why a person approves each repair and a measurement, not the model, decides whether it worked.
</details>

<details><summary>3. You changed the question after seeing the results. Is that not cheating?</summary>

It would be if I reported the second result as a fair test. I made one round of changes and recorded both versions, and the changes were general: one corrected a false statement in the evidence. But I had seen those three cases, so they can no longer show how well it works on new ones. That needs cases that are kept aside, which is the next milestone.
</details>

## Your exercise

In the last live test the model said that the worker had stopped, while `E2` said that the worker could be reached. `judge` accepted it.

1. Write a test in `tests/unit/test_diagnosis.py` in which the cause is `worker_stopped` and the worker's metric is usual. It should expect `unsupported`.
2. Change `judge` so that the test passes. Only a few lines are needed.
3. Now the harder question. You could add a rule like this for every cause. At what point have you written the diagnosis yourself, so that the model is no longer needed? Write two or three sentences. The next milestone compares the model with exactly that.
