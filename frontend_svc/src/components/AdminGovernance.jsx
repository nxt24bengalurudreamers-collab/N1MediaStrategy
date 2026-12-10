import { useEffect, useState } from 'react';
import { api } from '../api/client.js';
import { ErrorAlert } from './Alert.jsx';
import DataTable, { autoColumns } from './DataTable.jsx';

function GovernanceTable({ title, rows, note }) {
  return (
    <section className="panel">
      <h3>
        {title} <span className="muted small">({rows.length})</span>
      </h3>
      {note && <p className="muted small">{note}</p>}
      <DataTable columns={autoColumns(rows)} rows={rows} empty="No records." />
    </section>
  );
}

export default function AdminGovernance() {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    let cancelled = false;
    api
      .adminGovernance(200)
      .then((d) => {
        if (!cancelled) setData(d);
      })
      .catch((err) => {
        if (!cancelled) setError(err);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (error) return <ErrorAlert error={error} title="Could not load governance records" />;
  if (!data) return <p className="muted">Loading governance records...</p>;

  return (
    <div className="admin-stack">
      <GovernanceTable title="Audit events" rows={data.audit_events ?? []} note="Latest 200 events." />
      <GovernanceTable title="Uploads and PII scan" rows={data.uploads ?? []} />
      <GovernanceTable title="Approvals" rows={data.approvals ?? []} />
    </div>
  );
}
