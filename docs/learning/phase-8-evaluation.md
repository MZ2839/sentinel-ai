# Phase 8a: measuring the diagnosis

A guided tour of how Sentinel AI finds out whether its AI is any good, and whether it is needed at all. Allow about an hour and a half.

## What it does

One command replays recorded incidents through the real investigation code, compares each answer with the known one, and writes the results with everything needed to repeat them. The same evidence goes to three set-ups:

| Name | What it is | What it tells you |
|---|---|---|
| `rules` | About 30 lines of ordinary code, and no model | Whether AI is needed for these cases |
| `no-runbooks` | The model with metrics and logs only | Whether searching the runbooks helps |
| `full` | What Sentinel really does | How good the product is |

## Try it

You need Docker, and Ollama with the model. The simulated company does not have to be running, because the evidence is recorded. From the project folder:

```bash
evals/run.sh --only rules    # seconds, and no model
evals/run.sh                 # every development case once, a few minutes
evals/run.sh --repeats 3     # three times each, to see how much the answers vary
```

The tables are printed and saved in `evals/results/`. The JSON file beside them holds every answer in the model's own words. Never use `--split held-out` to try something out. It works once.

## Read the code in this order

| File (in `evals/`) | What to look for |
|---|---|
| `cases.toml`, `answers.toml` | Cases and answers in separate files, so that reading one does not show the other |
| `cases.py` | `report` is the only text about a case that a model may see |
| `rules.py` | The whole baseline, and the note about why the comparison is not quite fair |
| `run.py` | `temporary_runbooks`, `answer_case` and `refuse_to_start` |
| `scoring.py` | `is_right`, `right_cases` and the two pieces of statistics |
| `backend/tests/unit/test_evaluation.py` | Tests of the measuring tool itself. A wrong ruler is worse than none. |

## Six ideas worth understanding

**1. Start with the simplest thing that could work.** Without the `rules` row, a good score for the model would look like a success. With it, you can see whether the model earned it.

**2. Recorded evidence makes a fair race.** Live faults never happen the same way twice. A recording gives every set-up exactly the same evidence, so a difference in the results comes from the set-up.

**3. Keep half aside.** Each time you change something because of a case, that case stops being a fair test. The held-out cases answer the only question that matters: does it work on incidents that nobody tuned it for? The runner refuses to use them twice.

**4. Repeats are not new cases.** Asking about the same incident three times gives three nearly identical answers. Counting them as 30 cases and not 10 would make the results look far more certain than they are. A case counts once, by majority.

**5. A small sample needs an interval.** 10 of 10 sounds perfect. The 95% interval still begins at 72%, so a method that fails one time in four could easily have done it.

**6. Compare case by case.** Two set-ups that see the same cases should be compared on the cases where they differ. That is McNemar's test. If one wins on two cases and loses on none, p is 0.5, which is no evidence of anything.

## What the first run showed

Ten development cases, three times each, on 29 December 2026. The [full tables](../../evals/results/2026-12-29T093448Z-development.md) are in the repository. The prediction, written first, was 9 or 10 for the rules and about 5 for the full version.

| Set-up | Right | 95% interval | Faults named | Nothing wrong | Wrong but `supported` |
|---|---|---|---|---|---|
| `rules` | **10 of 10** | 72% to 100% | 7 of 7 | 3 of 3 | 0 |
| `no-runbooks` | 4 of 10 | 17% to 69% | 2 of 7 | 2 of 3 | 6 |
| `full` | **5 of 10** | 24% to 76% | 3 of 7 | 2 of 3 | 5 |

**On these cases, 30 lines of rules beat the model.** The full version was never right where the rules were wrong, and the rules were right five times where it was wrong (p = 0.06). The rules had a real advantage, because their author knew the three faults. Even so, nothing here shows that the model is worth having yet.

- **It had the right idea and ranked it badly.** In all four faults that the full version got wrong, the right cause was second.
- **It blames what is over.** In `dev-04` it chose crashes from an hour earlier while the worker was paused. In `dev-08` it chose a pause that had ended.
- **It takes a symptom for the cause.** Neither case with a bad message was right, with or without runbooks.
- **It never says "unknown".** In 60 answers it did not do so once. The two healthy cases counted as right only because the rule in `judge` found too little support.
- **Runbooks made no clear difference.** They turned one wrong case out of ten into a right one.

**One mark is arguable.** In `dev-09` the model said that the worker had been paused and gave the right times. The label is `none`, because the pause was over and a repair would do nothing. Sentinel has no way to say "it was this, and it has ended", so part of that mistake belongs to the design. The label was not changed, because changing labels after seeing the scores is how people fool themselves.

**Repeats were less useful than expected.** The full version gave exactly the same text all three times. Without runbooks, the first answer differed in wording from the second and third in every case, and those two always matched. In `dev-06` that changed the cause. Something that Ollama keeps between questions may be the reason, but this was not tested.

## How it can fail

| Situation | What happens |
|---|---|
| Ollama is away, or stops partway | The run stops and saves nothing. A broken connection must not count as a wrong answer. |
| The code asks for evidence that was not recorded | It gets "no data", and the results say how often in bold |
| A runbook was changed without raising its version | The run stops, as loading it into the platform would |
| Something is not committed | Development results are marked `-dirty`. Held-out cases are refused. |
| A label is wrong | Nothing notices. The score is then wrong too, so labels need a second reader. |
| Someone deletes the held-out results and runs them again | The runner cannot stop that. Git history shows it. |

## Interview questions

Try each one aloud before opening the answer.

<details><summary>1. How do you know that your AI is any good?</summary>

I compare it with something simpler on the same evidence, with answers written before the scores. I report the interval and not only the percentage, and half of the cases are kept aside and used once. Ten cases can show a large difference and nothing finer, and all of them come from a simulation. I say that whenever I quote a number.
</details>

<details><summary>2. Who labelled the data?</summary>

An AI assistant drafted the cases and the labels, and the repository says so. The labels were written before anything was scored, each with a reason, and the arguable ones are listed with the argument against them. That is weaker than labels from two independent people, because one misunderstanding would affect the faults, the runbooks and the labels alike.

Say what you did after reviewing them yourself. Do not claim a review that you have not done.
</details>

<details><summary>3. Your model runs at temperature 0. Why repeat a case?</summary>

Temperature 0 picks the most likely word each time, but the sums on a graphics card can differ slightly between runs, and a near tie can then go the other way. Repeats measure that. They do not measure how the model would do on other incidents. Only more cases can.
</details>

## Your exercise

The table says how often the first cause was right. It does not say how often the right cause was somewhere in the list, which would show whether the model had the idea and ranked it badly.

1. Write the test first, in `backend/tests/unit/test_evaluation.py`. A run whose second cause is right should count, and one that never names it should not.
2. Add the property to `Run` in `evals/scoring.py`. `answer.causes` holds the whole list. What should it be for the rules, which give one cause?
3. Add a column in `evals/report.py`.
4. Which of the two numbers would you put in a CV, and why? Write two sentences.
