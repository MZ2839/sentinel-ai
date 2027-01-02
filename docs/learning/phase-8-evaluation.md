# Phase 8: measuring the diagnosis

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

**4. Repeats are not new cases, and they need a new order.** An answer can depend on what the model was asked just before. The first version of the runner kept one order, so its three repeats were copies of each other and looked perfectly consistent. Then one case was refused three times in a scored run, and was answered correctly when it was asked alone. Now each repeat is shuffled, in a way that is the same in every evaluation.

Even shuffled, asking about the same incident three times gives three nearly identical answers. Counting them as 30 cases and not 10 would make the results look far more certain than they are. A case counts once, by majority.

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

**Repeats were less useful than expected.** The full version gave exactly the same text all three times. Without runbooks, the first answer differed in wording from the second and third in every case, and those two always matched. In `dev-06` that changed the cause. The repeats were also misleading, as the next day showed: every repeat asked the questions in the same order.

## What changing the evidence did

The first run suggested a cause for some mistakes: the evidence marked an hour-old crash as unusual and a new pause as not. Two changes followed, and the prompt stayed the same. Each version was scored on 30 December 2026 with three repeats in a shuffled order. The predictions, written first, were 5, 6, and 6 or 7.

| Evidence | Right | Single answers right | Wrong but `supported` | No answer | Answers refused by the checks |
|---|---|---|---|---|---|
| [As before](../../evals/results/2026-12-30T061509Z-development.md) | 5 of 10 | 15 of 30 | 5 | 0 | 2 |
| [A: marks only what may be happening now](../../evals/results/2026-12-30T061938Z-development.md) | 5 of 10 | 17 of 30 | 4 | 1 | 15 |
| [A and B: also says how long ago](../../evals/results/2026-12-30T062442Z-development.md) | 5 of 10 | 15 of 30 | 4 | 1 | 12 |

**The score did not improve, and the predictions were wrong.** The mistakes did change, which is why it pays to look past the total:

- **The old crash is no longer blamed.** `dev-04` went from wrong every time to right every time with change A.
- **With change B, `dev-04` got no answer at all.** Its answers were refused three times in each repeat. When it was asked once more to see why, all three refused answers named the right cause first. Two were refused for naming it more than once, and one because the third suggestion had no evidence.
- **So one of our own rules now hides right answers.** Nothing was refused for inventing evidence in any of the three runs. A weak extra suggestion should not sink a good first one. That rule is the next thing to change.
- **Bad messages are still missed.** `dev-05` was never right and `dev-06` once in nine. Better marks could not help, because nothing old was in the way.

Both changes were kept for one more round. Change A corrects something that was false. Change B had shown no benefit, and would go if it still showed none once the rule was fixed.

## What changing the check did

A second or third suggestion that repeats a cause, or has no evidence, is now dropped, and the rest of the answer is kept. The first cause must still pass every check, and invented evidence anywhere still refuses the whole answer. The prediction, written first, was 6 of 10 for both kinds of evidence.

| Evidence, with the new check | Right | 95% interval | Single answers right | Wrong but `supported` | Refused |
|---|---|---|---|---|---|
| [A and B](../../evals/results/2026-12-30T065815Z-development.md) | 6 of 10 | 31% to 83% | 18 of 30 | 4 | 0 |
| [A only, as Sentinel works today](../../evals/results/2026-12-30T070204Z-development.md) | **7 of 10** | 40% to 89% | 22 of 30 | 3 | 0 |

- **All three paused workers are now right every time.** `dev-04` was wrong before any of this work.
- **Change B showed no benefit, so it was removed.** It may even have done harm. Over both rounds, the two bad-message cases were right in 5 of 12 answers with A alone and in none of 12 with A and B. The repeats are not independent, so this is a hint and not a proof. More text for the model is not free, and it has to earn its place.
- **Three cases are still wrong today.** One of the two bad messages (`dev-05`, right once in three tries), the surge that follows other faults (`dev-08`) and the pause that is over (`dev-09`). In every answer about a fault, the right cause was somewhere in the list.
- **The rules still win**, 10 to 7. The model has not been right on any case that the rules got wrong.

**Do not read too much into 7 against 6.** The two versions differ on one case. Five versions have now been compared on the same ten cases, and the more often that is done, the more likely it is that one of them wins by luck. This is what the held-out half is for.

## All twenty development cases

**The prediction, written before the run:** 16 of 20 for the rules, because nobody wrote a rule for the four cases with an API fault. 12 of 20 for the model, both with and without runbooks: the 7 it already had, and 5 of the new ten.

[The result](../../evals/results/2027-01-02T050520Z-development.md), on 2 January 2027:

| Set-up | Right | 95% interval | Email faults | API faults, which no rule covers | Nothing wrong | Wrong but `supported` |
|---|---|---|---|---|---|---|
| `rules` | 16 of 20 | 58% to 92% | 10 of 10 | **0 of 4** | 6 of 6 | 0 |
| `no-runbooks` | 16 of 20 | 58% to 92% | 7 of 10 | **4 of 4** | 5 of 6 | 4 |
| `full`, as Sentinel works today | 14 of 20 | 48% to 85% | 5 of 10 | **4 of 4** | 5 of 6 | 6 |
| `rules-first`, worked out afterwards | 19 of 20 | 76% to 99% | 10 of 10 | 4 of 4 | 5 of 6 | 1 |

- **For the first time the model is right where the rules are wrong.** It found all four API faults. Nobody wrote a rule for them, and the model had never been tried on them.
- **It still takes a symptom for the cause.** In all three cases with a bad message it explains that the message has no `recipient_email`, and then chooses `worker_stopped` or `bad_release`. The right cause is second each time.
- **It still blames what is over.** In both surges that it missed, a pause had ended earlier.
- **Runbooks have not earned their place.** Without them two more cases are right, with 700 fewer tokens for each question. Two cases prove nothing (p = 0.50), but this is now the second set of cases in which they made no clear difference.

`rules-first` was not run. It uses the rule's answer if a rule fits and the model's answer if none does, and both were already there. It looks very good, and that is a reason for care: the rules were written by someone who knew these email faults.

The instructions were not changed after this. They already ask for "the root cause and not a symptom", and another wording would be chosen because of three cases. **This version is the final one.**

## The held-out cases, before they were scored

Written on 2 January 2027 and committed before the run. Three repeats, all set-ups, once.

| | Predicted right, of 20 |
|---|---|
| `rules` | 11. They should miss the seven API faults, the deleted emails, and `held-04`, where the pause began before the newest ten minutes. |
| `no-runbooks` | 12 |
| `full` | 11 |
| `rules-first` | 16 |

What will follow from the result, decided now:

1. **Rules first** is worth building if it has at least three more right than `full`, and no more answers that are wrong but `supported`.
2. **Runbooks** leave the model's question if `no-runbooks` has at least three more right than `full`. People would still see them.
3. Nothing is changed and scored again on these twenty cases.

Three of twenty is the same share, about one in seven, that was asked of the other ways to search.

## What the held-out cases showed

Scored once, on 2 January 2027. The [full tables](../../evals/results/2027-01-02T052409Z-held-out.md) show every case.

| Set-up | Right | 95% interval | Predicted | Email faults | API faults | Nothing wrong | Wrong but `supported` |
|---|---|---|---|---|---|---|---|
| `rules` | 9 of 20 | 26% to 66% | 11 | 5 of 9 | 0 of 7 | 4 of 4 | 0 |
| `no-runbooks` | 15 of 20 | 53% to 89% | 12 | 6 of 9 | 5 of 7 | 4 of 4 | 4 |
| **`full`, as Sentinel works today** | **16 of 20** | **58% to 92%** | 11 | 5 of 9 | 7 of 7 | 4 of 4 | 3 |
| `rules-first`, worked out afterwards | 19 of 20 | 76% to 99% | 16 | 8 of 9 | 7 of 7 | 4 of 4 | 0 |

`full` was right in ten cases that the rules missed, and the rules in three that it missed (p = 0.09). Twenty cases cannot settle that.

**The model is better than predicted, and partly for an easy reason.** All seven API faults were right. For `kp-a3` one log line nearly states the cause: `address_lookup_timeout_seconds=3.0 -> 0.003`. Finding that line among 16 metrics and logs is useful work, and it is reading more than reasoning. It is not certain either: in two live runs later that day, with the same report, it was right once. The held-out half also has more of these faults than the development half, 7 against 4, so 16 of 20 does not mean that the model got better since 14 of 20.

**The rules were fitted to the cases that their author knew.** They were right on all ten email faults of the development half and on five of nine here. They missed three of the four paused workers. Two had another fault in their recent past, and one pause was not new:

| Case | Why the rules said nothing |
|---|---|
| `held-04` | The pause began 15 minutes earlier. The rules look for its log line in the newest ten. |
| `held-08` | A surge had just filled the queue with 8,000 emails, so 218 waiting looked usual. |
| `held-20` | An earlier fault had stopped the emails too, so no emails looked usual. |

The model read the same numbers and found all three. This is the strongest argument for it, and it would never have shown on the development half.

### The four that Sentinel got wrong

| Case | Right answer | Sentinel's first answer | What went wrong |
|---|---|---|---|
| `held-01`, `held-06` | `malformed_message` | `bad_release`, supported | It writes that `recipient_email` is missing from the message, and then blames the code. The right cause is second. This version missed this fault in all five cases of both halves. |
| `held-02` | `traffic_surge` | `malformed_message`, supported | The crashes had ended 16 minutes earlier. It noticed the surge, called it second, and said that the worker was catching up. |
| `held-10` | `messages_lost` | `worker_paused`, unsupported | It explains the three missing emails by the pause, and does not see that the queue was emptied without sending them. No repair was suggested, so a person would have taken over. |

The first three are the harmful kind: a person could have been shown a wrong cause that looked well supported. None of them leads to a repair, because `bad_release` and `malformed_message` have none today.

### Right, but not for a good reason

- **It never says "unknown".** In all four cases with nothing wrong it still named a cause. They count as right because our own check found too little support. The credit belongs to that check.
- **In `held-18` the explanation is better than the answer.** It says that an old tablet is the problem, which is right, and chooses `bad_release` because no cause in the list means "not our systems".

### What follows, by the rules written before

1. **Rules first is worth building.** It has three more right than `full`, which is exactly what was asked, and no wrong answer that is supported. It is not built. It would change what the project is, because a paused worker would then be found without any AI, so the developer decides.
2. **Runbooks stay.** Without them one case fewer is right. They turned two API faults into right answers and one bad message into a wrong one.
3. Nothing was changed afterwards, and these cases cannot be used again. A new version needs new cases.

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

<details><summary>1. Your rules went from 16 of 20 to 9 of 20. What happened?</summary>

Two things. The held-out half has more faults that no rule covers. And the rules were written by someone who had seen the development cases, so they only worked on incidents like those. They missed three of four paused workers: two came after another fault, and one pause was older than the ten minutes that the rules look at. That is overfitting without any machine learning. Only cases that were kept aside could show it.
</details>

<details><summary>2. How do you know that your AI is any good?</summary>

I compare it with something simpler on the same evidence, with answers written before the scores. I report the interval and not only the percentage, and half of the cases are kept aside and used once. The held-out result is 16 of 20, with an interval from 58% to 92%, against 9 of 20 for simple rules. Twenty cases can show a large difference and nothing finer, and all of them come from a simulation. I say that whenever I quote a number.
</details>

<details><summary>3. Who labelled the data?</summary>

An AI assistant drafted the cases and the labels, and the repository says so. The labels were written before anything was scored, each with a reason, and the arguable ones are listed with the argument against them. That is weaker than labels from two independent people, because one misunderstanding would affect the faults, the runbooks and the labels alike.

Say what you did after reviewing them yourself. Do not claim a review that you have not done.
</details>

<details><summary>4. Your model runs at temperature 0. Why repeat a case?</summary>

Temperature 0 picks the most likely word each time, but the same question can still get a different answer, depending on what was asked before it. I saw that happen. Small differences in the sums on the graphics card, together with what Ollama keeps between questions, are the likely reason, but I did not prove it. Repeats in a shuffled order measure how much it matters. They do not measure how the model would do on other incidents. Only more cases can.
</details>

## Your exercise

The table says how often the first cause was right. It does not say how often the right cause was somewhere in the list, which would show whether the model had the idea and ranked it badly.

1. Write the test first, in `backend/tests/unit/test_evaluation.py`. A run whose second cause is right should count, and one that never names it should not.
2. Add the property to `Run` in `evals/scoring.py`. `answer.causes` holds the whole list. What should it be for the rules, which give one cause?
3. Add a column in `evals/report.py`.
4. Which of the two numbers would you put in a CV, and why? Write two sentences.
