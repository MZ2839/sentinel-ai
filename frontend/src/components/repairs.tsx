/** Suggested repairs: what exactly would happen, who decided, and what was measured afterwards. */

import { useState } from "react";
import { useDecide } from "../api/queries";
import type { ExecutionOut, RemediationOut, UserOut } from "../api/schema";
import { canApprove, time } from "../lib/words";
import { Button, Card, INPUT, Problem } from "./ui";

export function Repairs({
  incidentId,
  repairs,
  user,
}: {
  incidentId: string;
  repairs: RemediationOut[];
  user: UserOut;
}) {
  return repairs.map((repair) => (
    <Repair key={repair.id} incidentId={incidentId} repair={repair} user={user} />
  ));
}

function Repair({
  incidentId,
  repair,
  user,
}: {
  incidentId: string;
  repair: RemediationOut;
  user: UserOut;
}) {
  const pending = repair.status === "pending";
  return (
    <Card title={pending ? "A repair needs a decision" : "Repair"}>
      <h3 className="font-medium">{repair.title}</h3>
      {repair.effect && <p className="mt-1 max-w-3xl text-sm">{repair.effect}</p>}
      <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
        <Fact name="Action" value={repair.action} />
        <Fact name="Target" value={repair.target} />
        <Fact
          name="Parameters"
          value={Object.keys(repair.parameters).length ? JSON.stringify(repair.parameters) : "None"}
        />
        {pending && <Fact name="Decide before" value={time(repair.expires_at)} />}
      </dl>
      {pending &&
        (canApprove(user) ? (
          <Decide incidentId={incidentId} repair={repair} />
        ) : (
          <p className="mt-3 text-sm text-warn">Waiting for someone with the approver role.</p>
        ))}
      <Decided repair={repair} />
      {repair.execution && <Execution execution={repair.execution} />}
    </Card>
  );
}

function Fact({ name, value }: { name: string; value: string }) {
  return (
    <>
      <dt className="text-soft">{name}</dt>
      <dd className="wrap-anywhere">{value}</dd>
    </>
  );
}

function Decide({ incidentId, repair }: { incidentId: string; repair: RemediationOut }) {
  const decide = useDecide(incidentId);
  const [note, setNote] = useState("");
  const send = (decision: "approved" | "rejected") =>
    decide.mutate({ request: repair, decision, note: note.trim() });
  return (
    <div className="mt-4 space-y-3">
      <label className="block text-sm">
        <span className="mb-1 block font-medium">Note, if you want to leave one</span>
        <input
          className={INPUT}
          value={note}
          maxLength={2_000}
          onChange={(event) => setNote(event.target.value)}
        />
      </label>
      <Problem error={decide.error} />
      <div className="flex flex-wrap gap-2">
        <Button look="main" disabled={decide.isPending} onClick={() => send("approved")}>
          Approve and carry out
        </Button>
        <Button look="danger" disabled={decide.isPending} onClick={() => send("rejected")}>
          Reject
        </Button>
      </div>
    </div>
  );
}

function Decided({ repair }: { repair: RemediationOut }) {
  if (repair.approval) {
    const { decider, decision, decided_at, note } = repair.approval;
    return (
      <p className="mt-3 text-sm wrap-anywhere">
        {decider.name} {decision} it on {time(decided_at)}.{note ? ` “${note}”` : ""}
      </p>
    );
  }
  if (repair.status === "expired")
    return <p className="mt-3 text-sm">Nobody decided in time, so it can no longer be approved.</p>;
  if (repair.status === "withdrawn")
    return <p className="mt-3 text-sm">The incident moved on before anyone decided.</p>;
  return null;
}

const EXECUTIONS: Record<ExecutionOut["status"], string> = {
  queued: "It will be carried out in a moment.",
  started: "It is being carried out.",
  done: "It was carried out.",
  refused: "It was not carried out, because the approval did not hold when it was checked again.",
  failed: "It could not be carried out.",
  unknown: "Nobody can tell whether it was carried out. Check before you try again.",
};

function Execution({ execution }: { execution: ExecutionOut }) {
  const { status, changed, detail, verifications } = execution;
  const passed = verifications.every((each) => each.passed);
  return (
    <div className="mt-3 border-t border-line pt-3 text-sm" aria-live="polite">
      <p>
        {EXECUTIONS[status]}{" "}
        {status === "done" && changed === false ? "Nothing had to change." : ""}
        {detail ? ` ${detail}` : ""}
      </p>
      {status === "done" && changed && verifications.length === 0 && (
        <p className="text-soft">Measuring whether it helped. This takes one to four minutes.</p>
      )}
      {verifications.length > 0 && (
        <>
          <p className={`mt-2 font-medium ${passed ? "text-good" : "text-bad"}`}>
            {passed
              ? "Measurements show that it worked."
              : "Measurements do not show that it worked."}
          </p>
          <ul className="mt-1 space-y-1">
            {verifications.map((each) => (
              <li key={each.check_key}>
                {each.passed ? "✓ Passed" : "✗ Not passed"}: {each.title}{" "}
                <span className="text-soft">
                  (
                  {each.observed.map((value) => Number(value.toPrecision(3))).join(", ") ||
                    "no readings"}
                  )
                </span>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}
