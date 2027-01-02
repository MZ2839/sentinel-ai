# Comparing ways to search the runbooks

Three ways to find the runbook that somebody needs, on the same questions:

| Method | How it works |
|---|---|
| `keyword` | PostgreSQL's full-text search, as Sentinel works today |
| `vector` | The `embeddinggemma` model turns each text into numbers, and the closest sections win |
| `hybrid` | Reciprocal Rank Fusion of the two lists |

## Questions

42 in total. 28 are in `questions.toml`, half in the runbook's own words and half in other words. The other 14 are the development cases that have a fault, searched with the words that Sentinel really uses: the report and whatever is unusual in the metrics and logs. The held-out cases are not touched.

## What is measured

- **In the first three**: how often the needed runbook is one of the first three.
- **Returned**: how often it is returned at all. Sentinel returns six runbooks.
- **Section**: how often the part that answers the question is returned. Sentinel returns two parts of each runbook.
- **MRR**: the average of 1 divided by the place of the needed runbook, and 0 if it was not returned.

## The decision, written before any result

Keyword search is already built, needs no model and gives the same answer each time. Something else replaces it only if both of these are true:

1. It has the needed runbook in the first three for **at least six more** of the 42 questions.
2. It returns the needed runbook for **every** development case for which keyword search does.

**Prediction:** keyword search has 30 of 42 in the first three, vector search 36 and hybrid 36. The gain is expected in the questions with other words, and not in the incidents, because their search words include log lines that match the runbooks exactly.

**Changed twice before any result:** the first version of this page had 29 questions and asked for four more. Three useful runbooks were then added for new faults, with two questions each, which made 35 questions and five more. The new faults also brought seven more development cases. They are included because the search has to work for them too, which made 42 and six more. The limit stayed at about one question in seven each time, and the prediction grew by the number of added incidents.

## Limits

- One author wrote the runbooks, the questions and the answers. "Other words" are only as different as that author made them.
- 16 runbooks can be searched. With hundreds, all three methods would find it harder, and not equally so.
- Half of the questions are in other words by design. The share in real life is not known, so the totals depend on that choice. Read the two halves separately.
