/** Turns stored codes and times into something that people read. */

import type { IncidentEventOut, IncidentStatus, UserOut } from "../api/schema";

export const words = (code: string): string => {
  const text = code.replaceAll("_", " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
};

export const SEVERITIES = { p1: "Critical", p2: "High", p3: "Medium", p4: "Low" } as const;

const clock = new Intl.DateTimeFormat("en-AU", { dateStyle: "medium", timeStyle: "medium" });
export const time = (iso: string): string => clock.format(new Date(iso));

export function duration(from: string, to: string): string {
  const seconds = Math.max(0, Math.round((Date.parse(to) - Date.parse(from)) / 1000));
  if (seconds < 60) return `${seconds} s`;
  const minutes = Math.floor(seconds / 60);
  return minutes < 60
    ? `${minutes} min ${seconds % 60} s`
    : `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
}

/** These only decide what is shown. The API checks every request again. */
export const canManage = (user: UserOut): boolean => user.role !== "viewer";
export const canApprove = (user: UserOut): boolean => user.role === "approver";

/** What a person can do next, in their words. */
export const MOVES: Partial<Record<IncidentStatus, string>> = {
  escalated: "Hand it to a person",
  resolved: "Mark as resolved",
  closed: "Close",
};

export const who = (event: IncidentEventOut): string =>
  event.actor === "system" ? "Sentinel AI" : (event.user?.name ?? "A person");

/** A payload depends on the kind of event, and old ones may lack a field. */
export function what(event: IncidentEventOut): string {
  const data = event.payload as Record<string, unknown>;
  const text = (key: string) => String(data[key] ?? "");
  switch (event.event_type) {
    case "created":
      return "Reported the incident";
    case "updated":
      return `Changed ${Object.keys((data.changes as object | undefined) ?? {}).join(", ")}`;
    case "status_changed":
      return `${words(text("from"))} → ${words(text("to"))}${data.note ? `. ${text("note")}` : ""}`;
    case "investigation_started":
      return "Asked for an investigation";
    case "investigation_finished":
      return `Finished the investigation: ${text("status")}${data.outcome ? `, ${text("outcome")}` : ""}`;
    case "repair_suggested":
      return `Suggested a repair: ${words(text("action"))}`;
    case "repair_approved":
      return `Approved the repair: ${words(text("action"))}`;
    case "repair_rejected":
      return `Rejected the repair: ${words(text("action"))}`;
    case "repair_expired":
      return `Nobody decided in time: ${words(text("action"))}`;
    case "repair_finished":
      return `Carried out the repair: ${text("status")}`;
    case "repair_measured":
      return data.worked ? "Measured: it worked" : "Measured: it did not work";
  }
}
