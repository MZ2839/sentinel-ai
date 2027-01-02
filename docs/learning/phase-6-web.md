# Phase 6: the web page

A guided tour of the page where people report incidents, read a diagnosis with its evidence, and decide about a repair. Allow about 45 minutes. You need no React to follow it, but it helps to have a browser's developer tools open.

## What it does

Three pages: sign in, the list of incidents, and one incident. The last one is the product. It shows what the model said, a link from each claim to the evidence, exactly what a repair would do, who decided, and what was measured afterwards.

**The page decides nothing.** It hides the "Approve" button from people who may not use it, which is only polite. The API checks every request again.

## Try it

1. Start the platform: `docker compose up --build --detach --wait`, and open <http://localhost:8080>. The [README](../../README.md) explains how to make an account.
2. Run every test in a real browser, with nothing installed but Docker. From `frontend/`:
   `docker compose -f e2e/compose.yaml run --build --rm tests`, and afterwards `docker compose -f e2e/compose.yaml down`
3. With Node installed: `npm ci`, `npm run check`, `npm test`. For development, `npm run dev` passes `/api` on to the API on port 8000.

## Read the code in this order

| File (in `frontend/`) | What to look for |
|---|---|
| `src/api/schema.ts` | Made from the API's own description, and never edited |
| `src/api/queries.ts` | How often things are read again, and `useFreshParts` |
| `src/components/diagnosis.tsx` | The warning beside "supported", and how a citation opens its evidence |
| `src/components/repairs.tsx` | `Decide`: what is sent with an approval |
| `nginx.conf` | One address for page and API, and the security rules |
| `e2e/incident.spec.ts` | An incident from start to end, with two people |

## Four ideas worth understanding

**1. An approval says what was read.** The page sends back the hash of the request that the person saw. If the repair has changed since, the hash is different and the API refuses. Without it, someone could approve one thing and start another.

**2. Text from outside is text.** A customer, a log line and a model can all write `<script>`. React puts text on the page as text. The report is Markdown, so there HTML is skipped, and links and pictures are left out. Behind that, the browser is told to run only scripts that came with the page.

**3. One address keeps the login simple.** The login cookie is never sent to another website and cannot be read by scripts. That only works if the page and the API share one address, so nginx serves the files and passes `/api` on.

**4. Two clocks can disagree.** The page reads news every two seconds while Sentinel works, and every fifteen when it does not. The incident was read first, said "Resolved", and the slower pace began before the repair had been read again. The page then said "Resolved" above a repair that still waited, for up to fifteen seconds. The unit tests had not noticed. The browser test did. Now a change to the incident makes every part be read again.

## Alternatives

| Alternative | Why not |
|---|---|
| Next.js | It adds a server that renders pages. Everything here is behind a login, so nothing gains from it. |
| WebSockets or server-sent events | Faster news, and one more thing that can break. Two seconds is fast enough for work that takes minutes. |
| A component library | Six small components were enough, and each is easy to explain |
| Keeping a token in the browser's storage | Any script on the page could read it |
| The simulation lab that the plan describes | **Cut.** It was the plan's first thing to cut, and without it nothing that people can reach can start a fault. |

## How it can fail

| Situation | What happens |
|---|---|
| The API is restarting | The page says so, keeps what it has, and recovers by itself |
| Two people decide at once | The second one is told that it has been decided, and sees by whom |
| The login ends | The next request shows the sign-in form. Text that was being written is lost. |
| The API changes and the page does not | A backend test fails, and says which two commands to run |
| The page is used from another computer | It is not possible. It listens on this computer only, because it has no HTTPS. |

## Interview questions

Try each one aloud before opening the answer.

<details><summary>1. Why hide a button if the API checks anyway?</summary>

They do different jobs. The check in the API is the security. Hiding the button tells people what they can do, so they do not fill in a form that is then refused. If I had to drop one, I would drop the hiding. I test both: the page shows an operator no button, and the API refuses an operator who sends the request without the page.
</details>

<details><summary>2. How do you test a page whose answers come from an AI?</summary>

I replace the model and keep the rest. In the browser tests the page, the API, the database and the worker's steps are real. The model gives one prepared answer and the evidence is a recording, so a failure means that the software is wrong and not that the model had a bad day. How good the model is gets measured somewhere else, with many cases and a score.
</details>

<details><summary>3. What does a Content Security Policy protect you from?</summary>

From my own mistakes. If text from outside ever became HTML, the browser would still refuse to run a script in it or send data to another address. It does not replace treating text as text. The browser tests fail if the policy blocks anything, because a policy that breaks the page gets switched off.
</details>

## Your exercise

People who wait for an approval have to keep looking at the page. Show the number of repairs that wait in the title of the browser tab, such as `(1) Sentinel AI`.

1. Decide what it should count. The list can be filtered by status already.
2. Write the test first, in `tests/app.test.tsx`.
3. A viewer cannot approve anything. Decide whether they should see the number.
