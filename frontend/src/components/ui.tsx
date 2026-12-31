/** Small parts that every page uses. */

import type { ButtonHTMLAttributes, ReactNode } from "react";
import type { IncidentStatus, Severity } from "../api/schema";
import { SEVERITIES, words } from "../lib/words";

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & { look?: "plain" | "main" | "danger" };

const LOOKS = {
  plain: "border-line bg-card hover:border-soft",
  main: "border-brand bg-brand text-brand-ink hover:opacity-90",
  danger: "border-bad text-bad hover:bg-bad/10",
};

export function Button({ look = "plain", className = "", ...rest }: ButtonProps) {
  return (
    <button
      type="button"
      className={`cursor-pointer rounded-md border px-3 py-1.5 text-sm font-medium disabled:cursor-not-allowed disabled:opacity-50 ${LOOKS[look]} ${className}`}
      {...rest}
    />
  );
}

export function Card({ title, children }: { title?: string; children: ReactNode }) {
  return (
    <section className="rounded-lg border border-line bg-card p-4">
      {title && <h2 className="mb-3 font-semibold">{title}</h2>}
      {children}
    </section>
  );
}

export function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    // biome-ignore lint/a11y/noLabelWithoutControl: the control is always inside, as a child
    <label className="block text-sm">
      <span className="mb-1 block font-medium">{label}</span>
      {children}
    </label>
  );
}

export const INPUT = "w-full rounded-md border border-line bg-page px-3 py-2 text-sm text-ink";

/** Announced to screen readers when it appears. */
export function Problem({ error }: { error: Error | null }) {
  if (!error) return null;
  return (
    <p role="alert" className="rounded-md border border-bad px-3 py-2 text-sm text-bad">
      {error.message}
    </p>
  );
}

const TONES: Record<IncidentStatus, string> = {
  open: "border-soft text-soft",
  investigating: "border-brand text-brand",
  awaiting_approval: "border-warn text-warn",
  remediating: "border-brand text-brand",
  verifying: "border-brand text-brand",
  resolved: "border-good text-good",
  escalated: "border-bad text-bad",
  closed: "border-soft text-soft",
};

/** The colour repeats what the word says, so nobody has to see it. */
export function StatusBadge({ status }: { status: IncidentStatus }) {
  return (
    <span
      className={`inline-block rounded-full border px-2 py-0.5 text-xs font-medium whitespace-nowrap ${TONES[status]}`}
    >
      {words(status)}
    </span>
  );
}

export function SeverityLabel({ severity }: { severity: Severity }) {
  return (
    <span className="whitespace-nowrap">
      {severity.toUpperCase()} <span className="text-soft">{SEVERITIES[severity]}</span>
    </span>
  );
}
