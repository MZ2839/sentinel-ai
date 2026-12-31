/** The written report. The API makes it from stored records and has already escaped what others wrote. */

import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { useReport } from "../api/queries";
import { Button, Card, Problem } from "./ui";

export function Report({
  incidentId,
  reference,
  updatedAt,
}: {
  incidentId: string;
  reference: string;
  updatedAt: string;
}) {
  const [open, setOpen] = useState(false);
  const report = useReport(incidentId, open);
  const client = useQueryClient();

  // biome-ignore lint/correctness/useExhaustiveDependencies: a change to the incident is the reason
  useEffect(() => {
    client.invalidateQueries({ queryKey: ["incident", incidentId, "report"] });
  }, [client, incidentId, updatedAt]);

  function save() {
    const address = URL.createObjectURL(new Blob([report.data ?? ""], { type: "text/markdown" }));
    const link = document.createElement("a");
    link.href = address;
    link.download = `${reference}.md`;
    link.click();
    URL.revokeObjectURL(address);
  }

  return (
    <Card title="Written report">
      <div className="flex flex-wrap gap-2">
        <Button aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? "Hide the report" : "Read the report"}
        </Button>
        {open && report.data && <Button onClick={save}>Save as Markdown</Button>}
      </div>
      {open && (
        <div className="mt-4">
          <Problem error={report.error} />
          {report.data && <ReportText text={report.data} />}
        </div>
      )}
    </Card>
  );
}

/** HTML in the text is never used. Links and pictures are left out, in case one gets through. */
export function ReportText({ text }: { text: string }) {
  return (
    <div className="report">
      <Markdown
        remarkPlugins={[remarkGfm]}
        disallowedElements={["a", "img"]}
        unwrapDisallowed
        skipHtml
      >
        {text}
      </Markdown>
    </div>
  );
}
