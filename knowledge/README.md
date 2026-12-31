# Runbooks

What the staff of the fictional Kookaburra Parcels know about running their systems. Sentinel searches these files and can quote them as evidence. The company, its staff and its procedures are made up.

Each file starts with these details:

| Detail | Meaning |
|---|---|
| `title` | Shown with every section |
| `service` | The service it is about. Leave it out if there is none. |
| `version` | Raise it by one whenever the text changes. Loading refuses changed text under an old number, because evidence may already quote it. |
| `status` | `current` (the default) or `retired`. Retired runbooks are kept but never searched. |

## Rules for writing one

The same person wrote the faults, these runbooks and the search. If a runbook listed what each symptom means, a diagnosis would only be a lookup. So:

- Explain how something works, how to check it and how to repair it safely.
- Never write "if you see this, the cause is that".
- Never mention a fault's ID or cause code, or that the company is simulated. A test checks this.

Some runbooks are here because they do not help: several are about something else, one is out of date, and two are current but give advice that often does not work.
