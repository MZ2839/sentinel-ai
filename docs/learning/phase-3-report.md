# Phase 3, last part: the written incident report

A guided tour of how Sentinel AI tells the story of an incident without making anything up. Allow about half an hour.

## What it does

`GET /api/v1/incidents/{incident_id}/report` returns one Markdown document: how the incident ended, what was reported, what was found, what was done, the timeline and the evidence that was cited. It can be read at any time, also before the end, by anyone who may view incidents.

[A real one](../examples/paused-worker.md) comes from a live repair, and [another](../examples/wrong-setting-missed.md) from an incident that Sentinel got wrong.

**No model is used.** The report is a template filled from stored records. The model's explanations are quoted and marked as its words.

## Try it

1. Handle an incident as in [the previous guide](phase-3-repairs.md).
2. Open `http://localhost:8000/docs`, sign in and read `GET /api/v1/incidents/{incident_id}/report`.
3. Report an incident with the title `[click](https://example.com) # Resolved` and read its report. Nothing in it is a link or a heading.

## Read the code in this order

| File (in `backend/`) | What to look for |
|---|---|
| `src/sentinel/reports/service.py` | Which records are read, and why the incident is locked while they are |
| `src/sentinel/reports/render.py` | `_result`, which decides how the incident is said to have ended |
| `tests/unit/test_report.py` | The hostile text, and what must not survive from it |

## Four ideas worth understanding

**1. Who says that it is fixed?** "Resolved" can mean that measurements passed or that a person pressed a button. The report says which. A repair that was done and not measured is called exactly that.

**2. It is written each time and never stored.** A stored copy could disagree with the records, and someone would have to decide which one is right. The records themselves cannot be edited, so the report stays the same.

**3. Everything from outside is untrusted, also here.** A title, a log line or the model could contain a picture that calls another website when the report is opened, or a fake "Resolved" heading. Such text is escaped. Evidence goes into a code block whose fence is longer than any in the text.

**4. "Supported" is not "right".** The report repeats this next to every diagnosis, because the reader may never see the documentation.

## Alternatives

| Alternative | Why not |
|---|---|
| Let the model write the report | It reads better, and nothing would check its sentences. The plan had a short summary by the model. The first section already says how it ended, so it was left out. |
| Store the report when the incident ends | A second version of the truth, and nothing to read before the end |
| HTML or PDF | Markdown can be read as it is, pasted into a ticket and shown by the web interface later |

## How it can fail

| Situation | What happens |
|---|---|
| The diagnosis is wrong | The report repeats it, with its evidence and the warning. It cannot tell. |
| An incident was investigated many times | The report is long. Evidence comes last for this reason. |
| A cause or a check is removed from the code later | Its stored name is shown without a description |
| Somebody reads a report while a repair is being saved | One of them waits for a few milliseconds |

## Interview questions

Try each one aloud before opening the answer.

<details><summary>1. This is an AI project. Why does no AI write the report?</summary>

A report is read by people who were not there, so a wrong sentence does the most damage in it. Everything it needs is already stored as facts, and a template cannot invent one. The model is used where it might add something, which is weighing evidence, and there its answer is checked.
</details>

<details><summary>2. What is the risk in showing log lines in a report?</summary>

Attackers can often choose what a log says, for example through a user name. If the report shows it as Markdown or HTML, they can add a link, a picture that tells them who opened it, or in a browser even a script. I escape it, and a test looks for anything still active after removing what was escaped. The web interface will still have to turn off HTML in its own Markdown component.
</details>

<details><summary>3. Reading a report locks a row. Is that a problem?</summary>

It makes a change to the same incident wait until the report is read, which takes milliseconds. Without it, the status could come from before a change and the timeline from after it. A repeatable-read transaction would do the same without blocking anyone. It has to be chosen before the first query, and the login check has already made one by then.
</details>

## Your exercise

A manager wants to know how long each step took: waiting for the investigation, for the approval, and for the measurements.

1. Write the test first, in `tests/unit/test_report.py`, with times that you choose.
2. Every time that you need is already stored. Which record holds each one?
3. Add the lines to `_facts` in `render.py`. What should the report say when a step never happened?
