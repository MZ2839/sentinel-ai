import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { howOften } from "../src/api/queries";
import type { ExecutionOut } from "../src/api/schema";
import { answer, forIncident, incident, investigation, repair, show } from "./stand-in";

const PAGE = "/incidents/i1";

test("an approver sends back exactly the request that was shown", async () => {
  const sent = answer(
    forIncident("approver", {
      "POST /remediations/r1/decision": { ...repair, status: "approved" },
    }),
  );
  show(PAGE);
  expect(await screen.findByText("Removes the pause.")).toBeVisible();
  expect(screen.getByText("notifier-worker")).toBeVisible();
  await userEvent.type(screen.getByLabelText(/Note/), "Maintenance is over");
  await userEvent.click(screen.getByRole("button", { name: "Approve and carry out" }));
  await waitFor(() =>
    expect(sent.find(({ method }) => method === "POST")).toEqual({
      method: "POST",
      path: "/remediations/r1/decision",
      body: {
        decision: "approved",
        request_hash: "the-hash-that-was-shown",
        note: "Maintenance is over",
      },
    }),
  );
});

test.each(["viewer", "operator"] as const)(
  "a %s is told to wait and has no button",
  async (role) => {
    answer(forIncident(role));
    show(PAGE);
    expect(await screen.findByText(/Waiting for someone with the approver role/)).toBeVisible();
    expect(screen.queryByRole("button", { name: /Approve/ })).toBeNull();
    expect(screen.queryByRole("button", { name: "Reject" })).toBeNull();
  },
);

test("a viewer cannot change anything", async () => {
  answer(forIncident("viewer", { "GET /incidents/i1/remediations": [] }));
  show(PAGE);
  await screen.findByText("Worker paused");
  expect(screen.queryByRole("button", { name: /Investigate/ })).toBeNull();
  expect(screen.queryByRole("button", { name: "Hand it to a person" })).toBeNull();
});

test("a refused approval says why, and what happened is read again", async () => {
  const message = "This request expired.";
  const sent = answer(
    forIncident("approver", {
      "POST /remediations/r1/decision": Response.json({ error: { message } }, { status: 409 }),
    }),
  );
  show(PAGE);
  await userEvent.click(await screen.findByRole("button", { name: "Approve and carry out" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(message);
  const after = sent.slice(sent.findIndex(({ method }) => method === "POST") + 1);
  await waitFor(() => expect(after.length + sent.length).toBeGreaterThan(sent.length));
});

test("text from outside is never HTML", async () => {
  const hostile = '<img src=x onerror="alert(1)"> [click](https://example.com)';
  const { container } = (() => {
    answer(
      forIncident("viewer", {
        "GET /incidents/i1": { ...incident, title: hostile, description: hostile },
        "GET /investigations/v1": {
          ...investigation,
          hypotheses: [{ ...investigation.hypotheses[0], explanation: hostile }],
          evidence: [{ ...investigation.evidence[0], content: `${hostile}\n${hostile}` }],
        },
      }),
    );
    return show(PAGE);
  })();
  expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent(hostile);
  await screen.findByText("Written by the AI model");
  expect(container.querySelector("main img")).toBeNull();
  expect(container.querySelector('a[href*="example.com"]')).toBeNull();
});

test("a supported diagnosis comes with a warning, and its evidence can be opened", async () => {
  answer(forIncident("viewer"));
  show(PAGE);
  expect(await screen.findByText(/This does not mean that it is right/)).toBeVisible();
  // E3 is mentioned and not cited, so the filter hides it until someone asks for it.
  const hidden = document.getElementById("evidence-E3") as HTMLDetailsElement;
  expect(hidden.open).toBe(false);
  await userEvent.click(screen.getByRole("button", { name: "Show evidence E3" }));
  expect(hidden.open).toBe(true);
  expect(within(hidden).getByText(/1, 1/)).toBeInTheDocument();
});

const done: ExecutionOut = {
  status: "done",
  changed: true,
  detail: null,
  started_at: "2026-12-31T00:01:00Z",
  finished_at: "2026-12-31T00:01:01Z",
  verifications: [],
};
const check = { check_key: "queue_drains", title: "The queue is short", observed: [9, 4] };

test.each([
  ["nothing was measured yet", done, /Measuring whether it helped/],
  [
    "one check did not pass",
    {
      ...done,
      verifications: [
        { ...check, passed: true },
        { ...check, check_key: "emails", passed: false },
      ],
    },
    /do not show that it worked/,
  ],
  ["all passed", { ...done, verifications: [{ ...check, passed: true }] }, /show that it worked/],
  ["nobody knows", { ...done, status: "unknown", changed: null }, /Nobody can tell/],
])("a repair is not called a success when %s", async (_, execution, expected) => {
  answer(
    forIncident("viewer", {
      "GET /incidents/i1/remediations": [{ ...repair, status: "approved", execution }],
    }),
  );
  show(PAGE);
  expect(await screen.findByText(expected)).toBeVisible();
});

test("a person says why when they end an incident", async () => {
  const escalated = {
    ...incident,
    status: "escalated",
    allowed_transitions: ["investigating", "resolved"],
  };
  const sent = answer(
    forIncident("operator", {
      "GET /incidents/i1": escalated,
      "POST /incidents/i1/transitions": { ...escalated, status: "resolved" },
    }),
  );
  show(PAGE);
  expect(await screen.findByRole("button", { name: "Investigate again" })).toBeEnabled();
  await userEvent.click(screen.getByRole("button", { name: "Mark as resolved" }));
  await userEvent.type(screen.getByLabelText(/Why/), "It was a drill");
  const buttons = screen.getAllByRole("button", { name: "Mark as resolved" });
  await userEvent.click(buttons[1] as HTMLElement);
  await waitFor(() =>
    expect(sent.find(({ method }) => method === "POST")?.body).toEqual({
      status: "resolved",
      version: 3, // someone else's change in the meantime is then noticed by the API
      note: "It was a drill",
    }),
  );
});

test("once an incident is resolved, its repair does not stay out of date", async () => {
  const waiting: ExecutionOut = { ...done, status: "queued" };
  const measured: ExecutionOut = { ...done, verifications: [{ ...check, passed: true }] };
  const answers = forIncident("viewer", {
    "GET /incidents/i1": { ...incident, status: "remediating" },
    "GET /incidents/i1/remediations": [{ ...repair, status: "approved", execution: waiting }],
  });
  answer(answers);
  show(PAGE);
  expect(await screen.findByText(/It will be carried out in a moment/)).toBeVisible();

  // From here on the page asks only every fifteen seconds, so this must not wait for the next time.
  Object.assign(answers, {
    "GET /incidents/i1": { ...incident, status: "resolved", updated_at: "2026-12-31T00:09:00Z" },
    "GET /incidents/i1/remediations": [{ ...repair, status: "approved", execution: measured }],
  });
  expect(await screen.findByText("Resolved", {}, { timeout: 4_000 })).toBeVisible();
  expect(await screen.findByText("Measurements show that it worked.")).toBeVisible();
}, 10_000);

test("it asks often only while something is happening", () => {
  expect(howOften("verifying")).toBeLessThan(howOften("resolved"));
  expect(howOften("investigating")).toBeLessThan(howOften(undefined));
});
