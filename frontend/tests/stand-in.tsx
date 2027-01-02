/** Answers in place of the API, and shows a page as a signed-in person would see it. */

import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { vi } from "vitest";
import type {
  IncidentEventOut,
  IncidentOut,
  InvestigationDetail,
  RemediationOut,
  UserOut,
} from "../src/api/schema";
import { App } from "../src/app";

export const user = (role: UserOut["role"]): UserOut => ({
  id: "u1",
  email: "sam@example.com",
  name: "Sam",
  role,
});

export const incident: IncidentOut = {
  id: "i1",
  reference: "INC-00001",
  title: "No emails",
  description: "Nothing arrives.",
  severity: "p2",
  status: "awaiting_approval",
  category: null,
  service: null,
  reporter: { id: "u1", name: "Sam" },
  version: 3,
  opened_at: "2026-12-31T00:00:00Z",
  updated_at: "2026-12-31T00:01:00Z",
  resolved_at: null,
  closed_at: null,
  allowed_transitions: ["escalated"],
};

export const investigation: InvestigationDetail = {
  id: "v1",
  incident_id: "i1",
  status: "completed",
  end_reason: null,
  detail: null,
  outcome: "supported",
  requester: null,
  created_at: "2026-12-31T00:00:10Z",
  started_at: "2026-12-31T00:00:12Z",
  finished_at: "2026-12-31T00:00:42Z",
  hypotheses: [
    {
      cause: "worker_paused",
      meaning: "The notification worker was told to leave the queue alone.",
      explanation: "The queue grows (E1), and E3 shows what is usual.",
      supports: ["E1", "E2"],
      contradicts: [],
    },
  ],
  model_calls: [
    {
      model: "a-model",
      prompt_version: 2,
      input_tokens: 4000,
      output_tokens: 500,
      milliseconds: 9000,
      cost_usd: 0,
      refused: null,
    },
  ],
  evidence: [
    { label: "E1", kind: "metric", source_ref: "q", content: "Queue\n70, 183", unusual: true },
    { label: "E2", kind: "log", source_ref: "q", content: "paused\nonce", unusual: true },
    { label: "E3", kind: "metric", source_ref: "q", content: "API is up\n1, 1", unusual: false },
  ],
};

export const repair: RemediationOut = {
  id: "r1",
  incident_id: "i1",
  investigation_id: "v1",
  action: "resume_worker",
  title: "Resume the notification worker",
  effect: "Removes the pause.",
  target: "notifier-worker",
  parameters: {},
  request_hash: "the-hash-that-was-shown",
  status: "pending",
  created_at: "2026-12-31T00:00:42Z",
  expires_at: "2026-12-31T00:15:42Z",
  approval: null,
  execution: null,
};

export type Answers = Record<string, unknown>;

/** What was sent, in order. A status other than 200 is given as a Response. */
export function answer(answers: Answers): { method: string; path: string; body: unknown }[] {
  const sent: { method: string; path: string; body: unknown }[] = [];
  vi.stubGlobal("fetch", async (url: string, options: RequestInit = {}) => {
    const path = url.replace("/api/v1", "").replace(/\?.*/, "");
    const method = options.method ?? "GET";
    sent.push({ method, path, body: options.body ? JSON.parse(String(options.body)) : undefined });
    const found = await answers[`${method} ${path}`];
    if (found instanceof Response) return found.clone();
    if (found === undefined)
      return Response.json({ error: { message: "Not found" } }, { status: 404 });
    return typeof found === "string" ? new Response(found) : Response.json(found);
  });
  return sent;
}

export const forIncident = (role: UserOut["role"], changes: Answers = {}): Answers => ({
  "GET /auth/me": user(role),
  "GET /incidents/i1": incident,
  "GET /incidents/i1/events": [] satisfies IncidentEventOut[],
  "GET /incidents/i1/investigations": [investigation],
  "GET /investigations/v1": investigation,
  "GET /incidents/i1/remediations": [repair],
  ...changes,
});

export const show = (path: string) =>
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
