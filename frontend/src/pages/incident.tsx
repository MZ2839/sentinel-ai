import { useState } from "react";
import { Link, useParams } from "react-router";
import {
  howOften,
  useEvents,
  useFreshParts,
  useIncident,
  useInvestigate,
  useInvestigation,
  useInvestigations,
  useMove,
  useRepairs,
} from "../api/queries";
import type { IncidentOut, IncidentStatus, InvestigationOut, UserOut } from "../api/schema";
import { Diagnosis } from "../components/diagnosis";
import { Repairs } from "../components/repairs";
import { Report } from "../components/report";
import { Button, Card, INPUT, Problem, SeverityLabel, StatusBadge } from "../components/ui";
import { canManage, duration, MOVES, time, what, who } from "../lib/words";

export function IncidentPage({ user }: { user: UserOut }) {
  const { id = "" } = useParams();
  const incident = useIncident(id);
  useFreshParts(id, incident.data?.updated_at);
  const every = howOften(incident.data?.status);
  const investigations = useInvestigations(id, every);
  const repairs = useRepairs(id, every);
  const events = useEvents(id, every);
  const [chosen, setChosen] = useState<string>();
  const newest = investigations.data?.[0]?.id;
  const investigation = useInvestigation(id, chosen ?? newest, every);

  if (!incident.data) return <Problem error={incident.error} />;
  const { data } = incident;
  return (
    <div className="space-y-4">
      <Link to="/" className="text-sm text-brand hover:underline">
        ← All incidents
      </Link>
      <header className="space-y-2">
        <h1 className="text-xl font-semibold wrap-anywhere">{data.title}</h1>
        <p className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
          <span className="text-soft">{data.reference}</span>
          {/* Read aloud when it changes, because it changes while nobody touches anything. */}
          <span aria-live="polite">
            <StatusBadge status={data.status} />
          </span>
          <SeverityLabel severity={data.severity} />
          <span className="text-soft">
            {data.service?.name ?? "No service given"}, reported by{" "}
            {data.reporter?.name ?? "somebody"} on {time(data.opened_at)}
          </span>
        </p>
        <p className="max-w-3xl text-sm whitespace-pre-wrap wrap-anywhere">{data.description}</p>
      </header>
      {incident.error && <Problem error={incident.error} />}

      {canManage(user) && <Actions incident={data} investigations={investigations.data ?? []} />}
      <Repairs incidentId={id} repairs={repairs.data ?? []} user={user} />
      {(investigations.data?.length ?? 0) > 1 && (
        <label className="flex items-center gap-2 text-sm">
          Investigation
          <select
            className={`${INPUT} max-w-xs`}
            value={chosen ?? newest}
            onChange={(event) => setChosen(event.target.value)}
          >
            {investigations.data?.map((each, index, all) => (
              <option key={each.id} value={each.id}>
                {all.length - index}, {time(each.created_at)}
              </option>
            ))}
          </select>
        </label>
      )}
      {investigation.data ? (
        <Diagnosis key={investigation.data.id} found={investigation.data} />
      ) : (
        <Problem error={investigation.error} />
      )}

      <Card title="Timeline">
        <Problem error={events.error} />
        <ol className="space-y-2 text-sm">
          {events.data?.map((event) => (
            <li key={event.id} className="grid gap-x-4 sm:grid-cols-[12rem_9rem_1fr]">
              <span className="text-soft">{time(event.created_at)}</span>
              <span className="font-medium wrap-anywhere">{who(event)}</span>
              <span className="wrap-anywhere">{what(event)}</span>
            </li>
          ))}
        </ol>
        {data.resolved_at && (
          <p className="mt-3 text-sm text-soft">
            Resolved after {duration(data.opened_at, data.resolved_at)}.
          </p>
        )}
      </Card>
      <Report incidentId={id} reference={data.reference} />
    </div>
  );
}

function Actions({
  incident,
  investigations,
}: {
  incident: IncidentOut;
  investigations: InvestigationOut[];
}) {
  const investigate = useInvestigate(incident.id);
  const move = useMove(incident.id);
  const [target, setTarget] = useState<IncidentStatus>();
  const [note, setNote] = useState("");

  const busy = investigations.some(({ status }) => status === "queued" || status === "running");
  // Asking for an investigation makes this move by itself, so it gets no button of its own.
  const canAsk =
    !busy &&
    (incident.status === "investigating" || incident.allowed_transitions.includes("investigating"));
  const moves = incident.allowed_transitions.filter((status) => status !== "investigating");
  if (!canAsk && moves.length === 0 && !investigate.error && !move.error) return null;

  function finish() {
    if (!target) return;
    const text = note.trim();
    move.mutate(
      { status: target, version: incident.version, ...(text ? { note: text } : {}) },
      { onSuccess: () => setTarget(undefined) },
    );
  }

  return (
    <Card>
      <div className="flex flex-wrap items-center gap-2">
        {canAsk && (
          <Button look="main" disabled={investigate.isPending} onClick={() => investigate.mutate()}>
            {investigations.length ? "Investigate again" : "Investigate"}
          </Button>
        )}
        {moves.map((status) => (
          <Button key={status} aria-pressed={target === status} onClick={() => setTarget(status)}>
            {MOVES[status]}
          </Button>
        ))}
      </div>
      {target && (
        <div className="mt-3 space-y-2">
          <label className="block text-sm">
            <span className="mb-1 block font-medium">Why? This is kept in the timeline.</span>
            <input
              className={INPUT}
              value={note}
              maxLength={2_000}
              onChange={(event) => setNote(event.target.value)}
            />
          </label>
          <div className="flex gap-2">
            <Button look="main" disabled={move.isPending} onClick={finish}>
              {MOVES[target]}
            </Button>
            <Button onClick={() => setTarget(undefined)}>Cancel</Button>
          </div>
        </div>
      )}
      <div className="mt-2 empty:hidden">
        <Problem error={investigate.error ?? move.error} />
      </div>
    </Card>
  );
}
