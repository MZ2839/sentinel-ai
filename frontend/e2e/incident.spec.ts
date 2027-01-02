import { type Browser, expect, type Page, test } from "@playwright/test";

const PASSWORD = "only for browser tests"; // the accounts are made by backend/tests/browser/server.py

/** What went wrong in any browser, such as something that the page's security rules refused. */
const problems: string[] = [];
test.afterEach(() => expect(problems.splice(0)).toEqual([]));

/** A person with a browser of their own. */
async function person(browser: Browser, role: "viewer" | "operator" | "approver"): Promise<Page> {
  const page = await (await browser.newContext()).newPage();
  page.on("pageerror", (error) => problems.push(error.message));
  page.on("console", (message) => {
    // The browser also notes every 401, which is how the page learns that nobody is signed in.
    if (message.type() === "error" && !message.text().includes("401"))
      problems.push(message.text());
  });
  await page.goto("/");
  await page.getByLabel("Email").fill(`${role}@example.com`);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Incidents" })).toBeVisible();
  return page;
}

async function report(
  page: Page,
  title: string,
  description = "Bookings work, but no email arrives.",
): Promise<void> {
  await page.getByRole("button", { name: "Report an incident" }).click();
  await page.getByLabel("Title").fill(title);
  await page.getByLabel(/What happened/).fill(description);
  await page.getByLabel("Severity").selectOption("p2");
  await page.getByRole("button", { name: "Report", exact: true }).click();
  await expect(page.getByRole("heading", { name: title })).toBeVisible();
  await expect(page.getByText(description)).toBeVisible();
}

async function investigate(page: Page): Promise<void> {
  await page.getByRole("button", { name: "Investigate" }).click();
  await expect(
    page.getByRole("heading", { name: "The evidence supports this cause" }),
  ).toBeVisible();
  await expect(page.getByRole("heading", { name: "Worker paused" })).toBeVisible();
  // It starts and ends on the same clock, so it takes seconds and not days.
  await expect(page.getByText(/^prepared answer, 1 question, \d+ s$/)).toBeVisible();
}

test("from a report to a repair that measurements confirm", async ({ browser }) => {
  const title = "Booking emails are not arriving";
  const operator = await person(browser, "operator");
  // What people write is shown as they wrote it, and never as HTML.
  await report(operator, title, "Bookings work, but <b>no</b> email arrives.");
  await investigate(operator);

  // A citation leads to the evidence.
  await operator
    .getByRole("button", { name: /^Show evidence E/ })
    .first()
    .click();
  await expect(operator.locator("summary:focus")).toContainText(/^E\d+/);

  // An operator sees exactly what would happen, and cannot decide it.
  await expect(operator.getByText("resume_worker", { exact: true })).toBeVisible();
  await expect(operator.getByText("Waiting for someone with the approver role.")).toBeVisible();
  await expect(operator.getByRole("button", { name: /Approve/ })).toHaveCount(0);

  const approver = await person(browser, "approver");
  await approver.getByRole("link", { name: title }).click();
  await approver.getByLabel(/^Note/).fill("The pause was not planned.");
  await approver.getByRole("button", { name: "Approve and carry out" }).click();
  await expect(approver.getByText("Measurements show that it worked.")).toBeVisible();

  // The operator's page finds out by itself.
  await expect(operator.getByText("Measurements show that it worked.")).toBeVisible();
  await expect(operator.getByText(/Approver approved it on .*“The pause was not/)).toBeVisible();
  await expect(operator.getByRole("button", { name: "Close" })).toBeVisible();

  await operator.getByRole("button", { name: "Read the report" }).click();
  await expect(operator.locator(".report").getByRole("heading").first()).toBeVisible();
  const download = operator.waitForEvent("download");
  await operator.getByRole("button", { name: "Save as Markdown" }).click();
  expect((await download).suggestedFilename()).toMatch(/^INC-\d+\.md$/);
  await operator.screenshot({ path: "test-results/resolved.png", fullPage: true });
});

test("a rejected repair is never carried out", async ({ browser }) => {
  const title = "No emails since this morning";
  const operator = await person(browser, "operator");
  await report(operator, title);
  await investigate(operator);

  const approver = await person(browser, "approver");
  await approver.getByRole("link", { name: title }).click();
  await expect(approver.getByRole("button", { name: "Reject" })).toBeVisible();
  await approver.screenshot({ path: "test-results/decision.png", fullPage: true });
  await approver.getByRole("button", { name: "Reject" }).click();
  await expect(approver.getByText(/Approver rejected it on/)).toBeVisible();
  await approver.waitForTimeout(2_000); // the stand-in worker looks for work twice a second
  await approver.reload();
  await expect(approver.getByText(/Approver rejected it on/)).toBeVisible();
  await expect(approver.getByText("It was carried out.")).toHaveCount(0);
});

test("a viewer can look and change nothing", async ({ browser }) => {
  const operator = await person(browser, "operator");
  await report(operator, "Tracking is slow");
  const viewer = await person(browser, "viewer");
  await expect(viewer.getByRole("button", { name: "Report an incident" })).toHaveCount(0);
  await viewer.getByRole("link", { name: "Tracking is slow" }).click();
  await expect(viewer.getByRole("heading", { name: "Timeline" })).toBeVisible();
  await expect(viewer.getByRole("button", { name: "Investigate" })).toHaveCount(0);
});

test("signing out ends the session", async ({ browser }) => {
  const page = await person(browser, "viewer");
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
  await page.goto("/");
  await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
  await page.screenshot({ path: "test-results/sign-in.png" });
});

test("when a login ends by itself, the form comes back", async ({ browser }) => {
  const operator = await person(browser, "operator");
  await report(operator, "Labels do not print");
  await operator.context().clearCookies();
  await expect(operator.getByRole("button", { name: "Sign in" })).toBeVisible({ timeout: 20_000 });
});

test("a wrong password is refused without saying what was wrong", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Email").fill("nobody@example.com");
  await page.getByLabel("Password").fill("not the password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert")).toBeVisible();
});

// Keep this one last, because it uses up the sign-ins that are allowed for the next two seconds.
test("a flood of sign-ins is stopped before it reaches the API", async ({ request }) => {
  const answers = await Promise.all(
    Array.from({ length: 40 }, (_, n) =>
      request.post("/api/v1/auth/login", {
        data: { email: `guess-${n}@example.com`, password: "wrong" },
      }),
    ),
  );
  const count = (status: number) => answers.filter((each) => each.status() === status).length;
  expect(count(401)).toBeGreaterThanOrEqual(10);
  expect(count(429)).toBeGreaterThanOrEqual(15);
  expect(count(401) + count(429)).toBe(40);
  // Only signing in is limited.
  const others = await Promise.all(
    Array.from({ length: 40 }, () => request.get("/api/v1/incidents")),
  );
  expect(new Set(others.map((each) => each.status()))).toEqual(new Set([401]));
});
