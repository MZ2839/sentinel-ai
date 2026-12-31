/** What an investigation found, and the evidence for it. Everything here is shown as plain text. */

import { useState } from "react";
import type { EvidenceOut, HypothesisOut, InvestigationDetail } from "../api/schema";
import { duration, words } from "../lib/words";
import { Button, Card } from "./ui";

const OUTCOMES = {
  supported: {
    title: "The evidence supports this cause",
    text: "An unusual measurement and a log line back it. This does not mean that it is right.",
  },
  unsupported: {
    title: "Not enough evidence",
    text: "The model named a cause without an unusual measurement and a log line for it, so a person takes over.",
  },
  unknown: {
    title: "No cause found",
    text: "The model did not see a cause in this evidence, so a person takes over.",
  },
} as const;

const place = (label: string) => `evidence-${label}`;

export function Diagnosis({ found }: { found: InvestigationDetail }) {
  if (found.status === "queued" || found.status === "running") {
    return (
      <Card title="Investigation">
        <p role="status" className="text-sm">
          {found.status === "queued"
            ? "Waiting for the worker to begin."
            : "Reading metrics, logs and runbooks, then asking the model. This takes up to three minutes."}
        </p>
      </Card>
    );
  }
  const outcome = found.outcome ? OUTCOMES[found.outcome] : null;
  return (
    <>
      <Card title={outcome?.title ?? "The investigation failed"}>
        <p className="text-sm text-soft">{outcome?.text ?? found.detail}</p>
        <div className="mt-4 space-y-4">
          {found.hypotheses.map((hypothesis, index) => (
            <Hypothesis key={hypothesis.cause} hypothesis={hypothesis} first={index === 0} />
          ))}
        </div>
        <Effort found={found} />
      </Card>
      {found.evidence.length > 0 && <Evidence found={found} />}
    </>
  );
}

function Hypothesis({ hypothesis, first }: { hypothesis: HypothesisOut; first: boolean }) {
  return (
    <article className={first ? "" : "border-t border-line pt-4"}>
      <p className="text-xs text-soft">{first ? "Most likely" : "Also possible"}</p>
      <h3 className={first ? "text-lg font-semibold" : "font-medium"}>{words(hypothesis.cause)}</h3>
      <p className="text-sm">{hypothesis.meaning}</p>
      <figure className="mt-2 border-l-2 border-line pl-3 text-sm">
        <blockquote className="whitespace-pre-wrap wrap-anywhere">
          <WithCitations text={hypothesis.explanation} />
        </blockquote>
        <figcaption className="mt-1 text-xs text-soft">Written by the AI model</figcaption>
      </figure>
      <dl className="mt-2 space-y-1 text-sm">
        <Citations name="Supported by" labels={hypothesis.supports} />
        <Citations name="Contradicted by" labels={hypothesis.contradicts} />
      </dl>
    </article>
  );
}

function Citations({ name, labels }: { name: string; labels: string[] }) {
  if (labels.length === 0) return null;
  return (
    <div className="flex flex-wrap gap-x-2">
      <dt className="text-soft">{name}</dt>
      <dd className="flex flex-wrap gap-x-2">
        {labels.map((label) => (
          <Citation key={label} label={label} />
        ))}
      </dd>
    </div>
  );
}

function Citation({ label }: { label: string }) {
  function open() {
    const target = document.getElementById(place(label));
    if (target instanceof HTMLDetailsElement) target.open = true;
    target?.scrollIntoView({ block: "center" });
    target?.querySelector("summary")?.focus();
  }
  return (
    <button
      type="button"
      onClick={open}
      aria-label={`Show evidence ${label}`}
      className="cursor-pointer font-medium text-brand underline underline-offset-2"
    >
      {label}
    </button>
  );
}

/** Makes "E12" in the model's text lead to that evidence. The rest stays text. */
function WithCitations({ text }: { text: string }) {
  return text.split(/\b(E\d+)\b/).map((part, index) => {
    const key = `${index}-${part}`;
    return index % 2 ? <Citation key={key} label={part} /> : <span key={key}>{part}</span>;
  });
}

function Effort({ found }: { found: InvestigationDetail }) {
  const calls = found.model_calls;
  if (calls.length === 0) return null;
  const sum = (pick: (call: (typeof calls)[number]) => number) =>
    calls.reduce((total, call) => total + pick(call), 0);
  const refused = calls.filter((call) => call.refused);
  const cost = sum((call) => call.cost_usd);
  return (
    <details className="mt-4 text-xs text-soft">
      <summary className="cursor-pointer">
        {calls[0]?.model}, {calls.length} {calls.length === 1 ? "question" : "questions"}
        {found.started_at && found.finished_at
          ? `, ${duration(found.started_at, found.finished_at)}`
          : ""}
      </summary>
      <p className="mt-1">
        It read {sum((call) => call.input_tokens).toLocaleString("en-AU")} tokens and wrote{" "}
        {sum((call) => call.output_tokens).toLocaleString("en-AU")}.
        {cost > 0 ? ` Estimated cost: US$${cost.toFixed(4)}.` : ""}
      </p>
      {refused.map((call, index) => (
        // biome-ignore lint/suspicious/noArrayIndexKey: these never change or move
        <p key={index}>An answer was refused by the checks: {call.refused}</p>
      ))}
    </details>
  );
}

const FILTERS = { cited: "Cited", unusual: "Unusual", all: "All" } as const;

function Evidence({ found }: { found: InvestigationDetail }) {
  const cited = new Set(
    found.hypotheses.flatMap((each) => [...each.supports, ...each.contradicts]),
  );
  const [filter, setFilter] = useState<keyof typeof FILTERS>(cited.size ? "cited" : "unusual");
  const shown = (item: EvidenceOut) =>
    filter === "all" || (filter === "cited" ? cited.has(item.label) : item.unusual);
  return (
    <Card title="Evidence">
      <fieldset className="mb-3 flex flex-wrap gap-2">
        <legend className="sr-only">Which evidence to show</legend>
        {(Object.keys(FILTERS) as (keyof typeof FILTERS)[]).map((key) => (
          <Button key={key} aria-pressed={filter === key} onClick={() => setFilter(key)}>
            <span className={filter === key ? "underline underline-offset-4" : ""}>
              {FILTERS[key]}
            </span>
          </Button>
        ))}
      </fieldset>
      <div className="space-y-2">
        {found.evidence.map((item) => (
          // Hidden and not removed, so that a citation can still open it.
          <Item key={item.label} item={item} open={cited.has(item.label)} hidden={!shown(item)} />
        ))}
      </div>
    </Card>
  );
}

function Item({ item, open, hidden }: { item: EvidenceOut; open: boolean; hidden: boolean }) {
  const [headline, ...rest] = item.content.split("\n");
  return (
    <details
      id={place(item.label)}
      open={open}
      className={`rounded-md border border-line px-3 py-2 text-sm ${hidden ? "not-open:hidden" : ""}`}
    >
      <summary className="cursor-pointer">
        <strong className="font-semibold">{item.label}</strong> {headline}{" "}
        {item.unusual && <span className="font-medium text-warn">unusual</span>}
      </summary>
      <pre className="mt-2 text-xs whitespace-pre-wrap wrap-anywhere">{rest.join("\n")}</pre>
      <p className="mt-2 text-xs wrap-anywhere text-soft">
        {words(item.kind)}. {item.source_ref}
      </p>
    </details>
  );
}
