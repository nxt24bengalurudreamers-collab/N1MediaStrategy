import { useEffect, useState } from 'react';
import { api } from '../api/client.js';
import { ErrorAlert } from './Alert.jsx';
import Card from './Card.jsx';
import DataTable, { numCol, textCol } from './DataTable.jsx';

const CALL_COLUMNS = [
  textCol('created', 'Time', ['created_at']),
  textCol('purpose', 'Purpose', ['purpose']),
  textCol('provider', 'Provider', ['provider']),
  textCol('model', 'Model', ['model']),
  textCol('status', 'Status', ['status']),
  textCol('error', 'Error code', ['error_code']),
  numCol('latency', 'Latency (ms)', ['latency_ms']),
  textCol('fallback', 'Fallback', ['fallback']),
];

const ERROR_COLUMNS = [textCol('code', 'Error code', ['code']), numCol('count', 'Count', ['count'])];

export default function AdminAiOps() {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    let cancelled = false;
    api
      .adminAiOps(200)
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

  if (error) return <ErrorAlert error={error} title="Could not load AI ops" />;
  if (!data) return <p className="muted">Loading AI ops...</p>;

  const items = data.items ?? [];
  const errorRows = Object.entries(data.error_codes ?? {}).map(([code, count]) => ({ code, count }));
  const fallbacks = items.filter((item) => item.fallback === true).length;

  return (
    <div className="admin-stack">
      <div className="card-grid">
        <Card title="LLM calls listed" value={items.length} />
        <Card title="Fallbacks in these calls" value={fallbacks} />
      </div>
      <section className="panel">
        <h3>Error counts by code</h3>
        <DataTable columns={ERROR_COLUMNS} rows={errorRows} empty="No errors recorded." />
      </section>
      <section className="panel">
        <h3>LLM calls</h3>
        <p className="muted small">Prompt text is not shown. Latest 200 calls.</p>
        <DataTable columns={CALL_COLUMNS} rows={items} empty="No LLM calls recorded." />
      </section>
    </div>
  );
}
