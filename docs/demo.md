# Showing the project in ten minutes

A script for showing Sentinel AI to an interviewer on your own computer. Say it in your own words. Everything that it claims was measured, and the last section lists what not to claim.

## Ninety minutes before

The evidence compares the last ten minutes with the hour before, so the simulated company needs a quiet hour first. Anything that breaks in that hour shows up in the demonstration.

```bash
docker compose -f compose.demo.yaml up --build --detach --wait
docker compose --profile investigate up --build --detach --wait
docker compose -f compose.demo.yaml exec fault-injector fault reset
```

1. Make an operator and an approver, if you have none: `docker compose exec api sentinel-user create --email approver@example.com --name "Alex" --role approver`.
2. Sign in as the operator in one browser, and as the approver in another one or in a private window.
3. Open [the held-out results](../evals/results/2027-01-02T052409Z-held-out.md) in a tab.
4. Wait for at least 75 minutes, and keep the computer awake.

**Three minutes before**, start the fault. Emails need a moment to pile up.

```bash
docker compose -f compose.demo.yaml exec fault-injector fault start kp-q1
```

Ollama forgets the model after five idle minutes, and loading it takes about half a minute. Run `ollama run ministral-3:14b hello` to load it.

## The ten minutes

| Minute | Show | Say |
|---|---|---|
| 0 | The picture in the README | "A company runs software, and something breaks. Sentinel gathers the evidence, says what it thinks is wrong and why, and suggests a repair. A person decides, and then it measures whether the repair worked." |
| 1 | <http://localhost:9090>, graph of `notification_queue_depth` | "This is a fake company that I can break on purpose, so I always know the right answer. Customers can book, and no email goes out." |
| 2 | As the operator: report an incident in a customer's words, then **Investigate** | "The model never sees what I broke. It gets the report, the metrics, the logs and some runbooks." It takes about ten seconds. |
| 3 | The diagnosis. Click one of the evidence numbers. | "Every claim points to something that is stored. Code checks that it exists. The model chooses from a fixed list and cannot run a command." |
| 5 | The waiting repair, as the operator | "I am not allowed to approve this. That is refused by the server and not only hidden on the page." |
| 6 | As the approver: **Approve and carry out** | "An approval covers exactly this repair, on this target. If anything changes, it no longer counts." |
| 7 | The measurements arrive, and the incident resolves itself after about 75 seconds | "No model takes part in this. Four readings in a row have to be healthy. If they are not, it goes back to a person." |
| 8 | **Read the report**, then the held-out results | "16 of 20 on cases that I kept aside and scored once. Simple rules got 9. With twenty cases, the truth is somewhere between 58% and 92%." |
| 9 | The table of mistakes in [the guide](learning/phase-8-evaluation.md#the-four-that-sentinel-got-wrong) | "It never finds a bad message. It explains it correctly and then blames the code." |

## When it does not go as planned

- **The diagnosis is wrong.** Do not run it again until it is right. Show what happens next: a wrong cause leads to no repair or to one that measurements reject, and a person takes over. That is what the design is for.
- **Nothing happens after Investigate.** The worker is not running, or Ollama is closed. `docker compose logs worker` says which. Evidence is still collected without a model.
- **There is no time.** Show [the picture of a waiting repair](images/decision.png), and say that it comes from the browser tests, where a prepared answer takes the place of the AI.

Afterwards, `docker compose -f compose.demo.yaml exec fault-injector fault reset` ends the fault.

## What they may ask

| Question | Read |
|---|---|
| How do you know that it works? Who labelled the cases? | [Measuring the diagnosis](learning/phase-8-evaluation.md#interview-questions) |
| What stops the AI from doing damage? | [Repairs](learning/phase-3-repairs.md#interview-questions) and [security](learning/phase-9-security.md) |
| Why is there no vector database? | [The comparison](../evals/retrieval/README.md) |
| Why no agent framework? | [ARCHITECTURE.md](../ARCHITECTURE.md) |
| What would you do next? | "Let rules handle the faults that we know, and keep the model for the rest. On the held-out cases that would have been right in 19 of 20." |
| How much of this did you write? | Tell the truth. Claude Code wrote most of it, and the commits say so. Be ready to change something small while they watch. |

## What not to claim

- That it works in a real company. It has only seen a simulated one, with six faults.
- "80% accuracy" without the 20 cases and the interval.
- That a person with security experience has reviewed it. Claude did.
- That a cloud model has been tried. It is built, tested with a stand-in and switched off.
- That you reviewed the answers of the cases, unless you have done it by then.
