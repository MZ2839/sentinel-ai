import { type FormEvent, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { PAGE_SIZE, useIncidents, useReportIncident, useServices } from "../api/queries";
import type { IncidentStatus, Severity, UserOut } from "../api/schema";
import { Button, Card, Field, INPUT, Problem, SeverityLabel, StatusBadge } from "../components/ui";
import { canManage, SEVERITIES, time, words } from "../lib/words";

const STATUSES: IncidentStatus[] = [
  "open",
  "investigating",
  "awaiting_approval",
  "remediating",
  "verifying",
  "escalated",
  "resolved",
  "closed",
];

export function IncidentsPage({ user }: { user: UserOut }) {
  // Kept in the address, so that a filtered list can be shared and survives going back.
  const [address, setAddress] = useSearchParams();
  const status = address.get("status") ?? "";
  const search = address.get("search") ?? "";
  const page = Math.max(0, Number(address.get("page")) || 0);
  const incidents = useIncidents(status, search, page);
  const [reporting, setReporting] = useState(false);

  function change(values: Record<string, string>) {
    const next = { status, search, page: "", ...values };
    setAddress(Object.fromEntries(Object.entries(next).filter(([, value]) => value)));
  }

  function find(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    change({ search: String(new FormData(event.currentTarget).get("search")).trim() });
  }

  const total = incidents.data?.total ?? 0;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-xl font-semibold">Incidents</h1>
        {canManage(user) && !reporting && (
          <Button look="main" className="ml-auto" onClick={() => setReporting(true)}>
            Report an incident
          </Button>
        )}
      </div>
      {reporting && <ReportForm onCancel={() => setReporting(false)} />}

      <div className="flex flex-wrap items-end gap-3">
        <Field label="Status">
          <select
            className={INPUT}
            value={status}
            onChange={(event) => change({ status: event.target.value })}
          >
            <option value="">All</option>
            {STATUSES.map((each) => (
              <option key={each} value={each}>
                {words(each)}
              </option>
            ))}
          </select>
        </Field>
        <form onSubmit={find} className="flex items-end gap-2">
          <Field label="Search">
            <input
              name="search"
              type="search"
              key={search}
              defaultValue={search}
              className={INPUT}
            />
          </Field>
          <Button type="submit" className="py-2">
            Search
          </Button>
        </form>
      </div>

      <Problem error={incidents.error} />
      {incidents.data && total === 0 && (
        <p className="py-8 text-center text-soft">
          {status || search ? "No incident matches." : "Nothing has been reported yet."}
        </p>
      )}
      {total > 0 && (
        <div className="overflow-x-auto rounded-lg border border-line bg-card">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-line text-soft">
              <tr>
                {["Reference", "Title", "Severity", "Status", "Reported"].map((name) => (
                  <th key={name} scope="col" className="px-3 py-2 font-medium">
                    {name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {incidents.data?.items.map((incident) => (
                <tr key={incident.id}>
                  <td className="px-3 py-2 whitespace-nowrap text-soft">{incident.reference}</td>
                  <td className="px-3 py-2">
                    <Link
                      to={`/incidents/${incident.id}`}
                      className="font-medium wrap-anywhere text-brand underline-offset-2 hover:underline"
                    >
                      {incident.title}
                    </Link>
                  </td>
                  <td className="px-3 py-2">
                    <SeverityLabel severity={incident.severity} />
                  </td>
                  <td className="px-3 py-2">
                    <StatusBadge status={incident.status} />
                  </td>
                  <td className="px-3 py-2 whitespace-nowrap text-soft">
                    {time(incident.opened_at)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {total > PAGE_SIZE && (
        <nav aria-label="Pages" className="flex items-center gap-3 text-sm">
          <Button disabled={page === 0} onClick={() => change({ page: String(page - 1) })}>
            Newer
          </Button>
          <span>
            {page * PAGE_SIZE + 1} to {Math.min(total, (page + 1) * PAGE_SIZE)} of {total}
          </span>
          <Button
            disabled={(page + 1) * PAGE_SIZE >= total}
            onClick={() => change({ page: String(page + 1) })}
          >
            Older
          </Button>
        </nav>
      )}
    </div>
  );
}

function ReportForm({ onCancel }: { onCancel: () => void }) {
  const services = useServices();
  const report = useReportIncident();
  const navigate = useNavigate();

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    report.mutate(
      {
        title: String(form.get("title")),
        description: String(form.get("description")),
        severity: form.get("severity") as Severity,
        service: String(form.get("service")) || null,
      },
      { onSuccess: (incident) => navigate(`/incidents/${incident.id}`) },
    );
  }

  return (
    <Card title="Report an incident">
      <form onSubmit={submit} className="space-y-4">
        <Field label="Title">
          <input name="title" required minLength={3} maxLength={200} className={INPUT} />
        </Field>
        <Field label="What happened? Say what people notice, and since when.">
          <textarea name="description" required maxLength={10_000} rows={4} className={INPUT} />
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Severity">
            <select name="severity" defaultValue="p3" className={INPUT}>
              {Object.entries(SEVERITIES).map(([code, name]) => (
                <option key={code} value={code}>
                  {code.toUpperCase()} {name}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Service, if you know it">
            <select name="service" className={INPUT}>
              <option value="">I do not know</option>
              {services.data?.map((service) => (
                <option key={service.slug} value={service.slug}>
                  {service.name}
                </option>
              ))}
            </select>
          </Field>
        </div>
        <Problem error={report.error} />
        <div className="flex gap-2">
          <Button type="submit" look="main" disabled={report.isPending}>
            Report
          </Button>
          <Button onClick={onCancel}>Cancel</Button>
        </div>
      </form>
    </Card>
  );
}
