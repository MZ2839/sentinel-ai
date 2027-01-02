# Phase 5, first part: limits, and a provider that stays off

A guided tour of how Sentinel AI stops itself, and of what has to happen before any evidence may leave this computer. Allow about 45 minutes.

## What it does

**Limits.** One investigation may take 3 minutes, ask 3 questions, use 60,000 tokens and cost US$0.25. Before each question, the most that it could use is added to what has been used. If that goes past a limit, the question is not asked. The investigation ends as `limit_reached`, its evidence is kept and a person takes over.

**A second provider.** Sentinel can ask one of Anthropic's models and not the local one. This is off. It needs a different provider, a second switch, a key and a model whose price is known. If one is missing, the worker does not start. Changing it needs no change to the code.

**Nobody has used it with a real key.** The tests use a stand-in for Anthropic's servers, so how well such a model diagnoses is not known.

## Try it

From `backend/`. Neither command needs a model or a key.

1. `uv run pytest tests/unit/test_limits.py tests/unit/test_claude_provider.py`
2. `SENTINEL_LLM_PROVIDER=anthropic uv run python -c "from sentinel.core.config import ModelSettings; ModelSettings()"`. It is refused, and the error names the switch.

To really use it, set the lines that [.env.example](../../.env.example) explains. **This costs money and sends evidence to Anthropic.** An investigation that needs one answer would cost about US$0.03 to US$0.10 with `claude-opus-5-6`, estimated from the size of the local model's questions. The evaluation asks at least 40 questions when each of the twenty development cases is tried once, and 200 with `--repeats 5`. The limit is for each investigation, not for all of them. Anthropic keeps what is sent to this model for 30 days.

## Read the code in this order

| File (in `backend/`) | What to look for |
|---|---|
| `src/sentinel/investigations/limits.py` | `allow` runs before a question, and `add` after it |
| `src/sentinel/investigations/diagnosis.py` | `diagnose`: a refused answer is counted before the next attempt |
| `src/sentinel/core/config.py` | `external_models_must_be_allowed` |
| `src/sentinel/llm/claude.py` | What is sent, and which answers are thrown away |
| `src/sentinel/llm/redaction.py` | The order of the patterns, and where each may begin |

## Four ideas worth understanding

**1. A limit has to look ahead.** Checking the cost after a question only reports money that is gone. The price of the next answer is unknown, so the longest one allowed is assumed. The size of the question is guessed on the high side: two characters for each token, when about 2.7 were measured with the local model.

**2. One switch is not enough for something that cannot be undone.** Evidence that was sent cannot be called back. Someone who tries a different provider name gets an error that says what would happen, and has to agree to it separately.

**3. Redaction lowers a risk and does not remove it.** It finds things with a shape: `password=`, a key, an email address, a phone number. It cannot find a name, or a password in a sentence. It runs inside the provider, so no caller can forget it.

**4. A pattern can be attacked too.** Other people choose the text that these patterns read. The first version tried again from every letter, so a word twice as long took four times as long: 1.3 seconds for 40,000 letters. Today a report has at most 10,000 characters, which took 0.1 seconds, so this could not have stopped the worker. It would have, if someone had raised that limit. Now each pattern begins only where a word does, and a test gives it a time limit.

## Alternatives

| Alternative | Why not |
|---|---|
| Count tokens with the provider first | Exact, but it sends the evidence before anything is decided |
| Retry automatically when the provider fails | A retry could pass the time limit, and its cost would not be seen. A person can try again. |
| Let another model answer when the first one declines | Anthropic offers this. The evaluation measures one model, and an answer from a different one would make the result unclear. |
| A library for many providers | It hides what is sent and adds a large dependency for two small adapters |
| Refuse to send anything private | Nothing can tell for certain what is private |

## How it can fail

| Situation | What happens |
|---|---|
| The price list changes | The estimated cost is wrong until `PRICES` is changed. The provider's invoice is what counts. |
| A person's name is in a log line | It is sent. Only the switch prevents this. |
| Redaction removes something that mattered | The diagnosis may be worse. It changed nothing in the ten development cases. |
| The model declines to answer | It counts as a refused answer, costs money and is tried again within the limits |
| The provider is away or refuses the key | `model_unavailable`. The evidence is kept and a person can try again. |
| Many investigations are started | Each has its own limit. There is no limit for a day. |

## Interview questions

Try each one aloud before opening the answer.

<details><summary>1. How do you stop an AI feature from costing too much?</summary>

I set a limit for each piece of work on time, questions, tokens and money, and check it before each question with the worst case for that question. Every answer is counted, also one that my checks refuse, because it was paid for. A model without a known price cannot be used. What is still missing is a limit for a whole day, which I would add before more than one team used it.
</details>

<details><summary>2. You remove private data before sending it. Is it then safe to send?</summary>

No. Patterns find keys and email addresses, but not names or anything in ordinary words. So the main protection is that nothing is sent unless someone has turned it on. Redaction is the second layer. For real customer data I would also want a contract about how long it is kept, and less data in the evidence to begin with.
</details>

<details><summary>3. Why can a regular expression be a security problem?</summary>

Some patterns try many ways to match the same text. The time can then grow with the square of the length, or worse, and an attacker who chooses the text can keep a process busy. Mine needed 0.1 seconds for the longest report we accept and 1.3 seconds for four times that. The limit on the length protected us, by luck. I fixed where each pattern may begin and added a test that fails if a long word takes more than a second.
</details>

## Your exercise

There is no limit for a day. Add one: before an investigation asks its first question, refuse if the questions of the last 24 hours have cost more than a new setting allows.

1. Decide where it belongs. `limits.py` knows nothing about the database, and that is on purpose.
2. Write the failing test first: two investigations that were paid for, and a third that must not ask.
3. Two workers could check at the same moment and both go ahead. Decide whether that matters here, and write down why.
