import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ReportText } from "../src/components/report";
import { answer, forIncident, incident, show, user } from "./stand-in";

const nobody = () => Response.json({ error: { message: "Sign in first." } }, { status: 401 });

test("someone who is not signed in sees only the form", async () => {
  const sent = answer({ "GET /auth/me": nobody(), "POST /auth/login": user("viewer") });
  show("/incidents/i1");
  await userEvent.type(await screen.findByLabelText("Email"), "sam@example.com");
  await userEvent.type(screen.getByLabelText("Password"), "correct horse");
  expect(sent.map(({ path }) => path)).toEqual(["/auth/me"]);
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect(await screen.findByText("(viewer)")).toBeVisible();
  expect(sent[1]?.body).toEqual({ email: "sam@example.com", password: "correct horse" });
});

test("a wrong password is explained", async () => {
  const wrong = Response.json({ error: { message: "Wrong email or password." } }, { status: 401 });
  answer({ "GET /auth/me": nobody(), "POST /auth/login": wrong });
  show("/");
  await userEvent.type(await screen.findByLabelText("Email"), "sam@example.com");
  await userEvent.type(screen.getByLabelText("Password"), "x");
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Wrong email or password.");
});

const page = (role: "viewer" | "operator") => ({
  ...forIncident(role),
  "GET /incidents": { items: [incident], total: 1, limit: 25, offset: 0 },
  "GET /services": [{ slug: "parcels-api", name: "Parcels API" }],
});

test("reporting an incident opens it", async () => {
  const sent = answer({ ...page("operator"), "POST /incidents": incident });
  show("/");
  await userEvent.click(await screen.findByRole("button", { name: "Report an incident" }));
  await userEvent.type(screen.getByLabelText("Title"), "No emails");
  await userEvent.type(screen.getByLabelText(/What happened/), "Nothing arrives.");
  await userEvent.click(screen.getByRole("button", { name: "Report" }));
  expect(await screen.findByRole("heading", { level: 1, name: "No emails" })).toBeVisible();
  expect(sent.find(({ method }) => method === "POST")?.body).toEqual({
    title: "No emails",
    description: "Nothing arrives.",
    severity: "p3",
    service: null,
  });
});

test("a viewer can read the list and not report", async () => {
  answer(page("viewer"));
  show("/");
  expect(await screen.findByRole("link", { name: "No emails" })).toBeVisible();
  expect(screen.queryByRole("button", { name: "Report an incident" })).toBeNull();
});

test("a filter is kept in the address and sent to the API", async () => {
  answer(page("viewer"));
  const fetching = vi.fn(globalThis.fetch);
  vi.stubGlobal("fetch", fetching);
  show("/?status=escalated");
  await screen.findByRole("link", { name: "No emails" });
  await waitFor(() =>
    expect(fetching.mock.calls.some(([url]) => String(url).includes("status=escalated"))).toBe(
      true,
    ),
  );
  expect(screen.getByLabelText("Status")).toHaveValue("escalated");
});

test("when the login ends, the form comes back", async () => {
  const answers = forIncident("viewer");
  answer(answers);
  show("/incidents/i1");
  expect(await screen.findByRole("heading", { name: "No emails" })).toBeVisible();
  for (const path of Object.keys(answers)) {
    answers[path] = Response.json(
      { error: { message: "You are not signed in." } },
      { status: 401 },
    );
  }
  expect(await screen.findByLabelText("Password", {}, { timeout: 4_000 })).toBeVisible();

  // Somebody else signs in, and sees nothing of what was open before.
  Object.assign(answers, {
    "POST /auth/login": user("operator"),
    "GET /auth/me": user("operator"),
    "GET /incidents/i1": new Promise(() => {}), // still loading
  });
  await userEvent.type(screen.getByLabelText("Email"), "other@example.com");
  await userEvent.type(screen.getByLabelText("Password"), "a long password");
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect(await screen.findByRole("button", { name: "Sign out" })).toBeVisible();
  expect(screen.queryByRole("heading", { name: "No emails" })).toBeNull();
});

test("a wrong password does not clear the form", async () => {
  const sent = answer({ "GET /auth/me": nobody(), "POST /auth/login": nobody() });
  show("/");
  await userEvent.type(await screen.findByLabelText("Email"), "sam@example.com");
  await userEvent.type(screen.getByLabelText("Password"), "wrong");
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect(await screen.findByRole("alert")).toBeVisible();
  expect(screen.getByLabelText("Email")).toHaveValue("sam@example.com");
  expect(sent.filter(({ path }) => path === "/auth/me")).toHaveLength(1);
});

test("without a connection it says so", async () => {
  vi.stubGlobal("fetch", () => Promise.reject(new TypeError("offline")));
  show("/");
  expect(await screen.findByRole("alert", {}, { timeout: 5_000 })).toHaveTextContent(
    "Sentinel cannot be reached",
  );
});

test("a report shows tables and quotations, and never a link, a picture or HTML", () => {
  const { container } = render(
    <ReportText
      text={
        '# INC-1\n\n| Time | What |\n|---|---|\n| 10:00 | Reported |\n\n> words\n\n<b onclick="x()">bold</b>' +
        "\n\n[click](https://example.com) ![picture](https://example.com/a.png) https://example.com"
      }
    />,
  );
  expect(screen.getByRole("cell", { name: "Reported" })).toBeInTheDocument();
  expect(container.querySelector("blockquote")).toHaveTextContent("words");
  expect(container.querySelector("a, img, b, [onclick]")).toBeNull();
});
