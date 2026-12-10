import { useEffect, useState } from 'react';
import { api } from '../api/client.js';
import { ErrorAlert } from './Alert.jsx';
import Card from './Card.jsx';
import DataTable, { numCol, textCol } from './DataTable.jsx';

const COUNT_COLUMNS = [textCol('key', 'Name', ['key']), numCol('value', 'Count', ['value'])];

function toRows(map) {
  return Object.entries(map ?? {}).map(([key, value]) => ({ key, value }));
}

export default function AdminAnalytics() {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    let cancelled = false;
    api
      .adminAnalytics()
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

  if (error) return <ErrorAlert error={error} title="Could not load analytics" />;
  if (!data) return <p className="muted">Loading analytics...</p>;

  const runs = data.runs ?? {};
  const llm = data.llm ?? {};
  const feedback = data.feedback ?? {};

  return (
    <div className="admin-stack">
      <div className="card-grid">
        <Card title="Runs" value={runs.total} />
        <Card title="Approvals" value={data.approvals?.total} />
        <Card title="LLM calls" value={llm.calls} />
        <Card title="LLM errors" value={llm.errors} />
        <Card title="Fallbacks" value={llm.fallbacks} />
        <Card title="Average latency (ms)" value={llm.avg_latency_ms} layer="analysed" />
        <Card title="Feedback count" value={feedback.count} />
        <Card title="Feedback average (1 to 5)" value={feedback.avg_rating} decimals={2} layer="analysed" />
      </div>
      <div className="two-up">
        <section className="panel">
          <h3>Runs by status</h3>
          <DataTable columns={COUNT_COLUMNS} rows={toRows(runs.by_status)} empty="No runs yet." />
        </section>
        <section className="panel">
          <h3>Runs by use case</h3>
          <DataTable columns={COUNT_COLUMNS} rows={toRows(runs.by_use_case)} empty="No runs yet." />
        </section>
      </div>
      <p className="muted small">Environment: {data.environment_id ?? '—'}</p>
    </div>
  );
}
