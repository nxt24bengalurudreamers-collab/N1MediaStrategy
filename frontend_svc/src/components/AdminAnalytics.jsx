import { useEffect, useState } from 'react';
import { api } from '../api/client.js';
import { formatNumber } from '../format.js';
import { AdminSection, BarList, KpiTile, Ring, toItems } from './AdminKit.jsx';
import { ErrorAlert } from './Alert.jsx';
import { Donut } from './Charts.jsx';

const STATUS_TONE = { succeeded: 'ok', approved: 'ok', needs_review: 'warn', failed: 'bad', running: 'brand', queued: 'brand' };

function Stars({ value }) {
  if (value == null) return <span className="muted">no ratings yet</span>;
  const full = Math.round(Number(value));
  return (
    <span className="adm-stars" aria-label={`${value} of 5`}>
      {[1, 2, 3, 4, 5].map((i) => (
        <span key={i} className={i <= full ? 'on' : ''}>
          ★
        </span>
      ))}
    </span>
  );
}

// Admin analytics: usage, approvals, model health and feedback for the active environment. Display only.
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
  if (!data) return <p className="adm-loading">Loading analytics…</p>;

  const runs = data.runs ?? {};
  const llm = data.llm ?? {};
  const feedback = data.feedback ?? {};
  const approvals = data.approvals?.total ?? 0;
  const calls = llm.calls ?? 0;
  const approvalRate = runs.total ? approvals / runs.total : NaN;
  const successRate = calls ? 1 - (llm.errors ?? 0) / calls : NaN;
  const fallbackRate = calls ? (llm.fallbacks ?? 0) / calls : NaN;
  const statusItems = Object.entries(runs.by_status ?? {})
    .map(([k, v]) => ({ label: k.replace(/_/g, ' '), value: Number(v) || 0, tone: STATUS_TONE[k] ?? 'brand' }))
    .sort((a, b) => b.value - a.value);

  return (
    <div className="adm-stack">
      <div className="adm-hero">
        <div>
          <h2>Platform analytics</h2>
          <p>
            Usage, approvals, model health and planner feedback for environment <strong>{data.environment_id ?? '—'}</strong>.
          </p>
        </div>
      </div>

      <div className="adm-kpis">
        <KpiTile icon="▶" label="Runs" value={formatNumber(runs.total)} sub={`${formatNumber(Object.keys(runs.by_use_case ?? {}).length)} use cases`} />
        <KpiTile icon="✔" label="Approvals" value={formatNumber(approvals)} sub="plans approved by a person" tone="ok" />
        <KpiTile icon="✦" label="LLM calls" value={formatNumber(calls)} sub={`${formatNumber(llm.errors)} errors`} />
        <KpiTile icon="⇄" label="Fallbacks" value={formatNumber(llm.fallbacks)} sub="switched to the backup adapter" tone={llm.fallbacks ? 'warn' : 'default'} />
        <KpiTile
          icon="⏱"
          label="Avg LLM latency"
          value={llm.avg_latency_ms != null ? `${formatNumber(llm.avg_latency_ms / 1000, 1)} s` : '—'}
          sub={`${formatNumber(llm.avg_latency_ms)} ms`}
          layer="analysed"
        />
        <KpiTile
          icon="☺"
          label="Feedback"
          value={feedback.avg_rating != null ? `${formatNumber(feedback.avg_rating, 2)} / 5` : '—'}
          sub={
            <>
              <Stars value={feedback.avg_rating} /> · {formatNumber(feedback.count)} rating{feedback.count === 1 ? '' : 's'}
            </>
          }
          layer="analysed"
        />
      </div>

      <div className="adm-grid-3">
        <AdminSection title="Health at a glance" hint="Ratios computed from the counts above.">
          <div className="adm-rings">
            <Ring ratio={approvalRate} label="Runs approved" tone="ok" />
            <Ring ratio={successRate} label="LLM success" tone="brand" />
            <Ring ratio={fallbackRate} label="Fallback share" tone="warn" />
          </div>
        </AdminSection>
        <AdminSection title="Runs by use case">
          <Donut title="" items={toItems(runs.by_use_case)} format={(v) => formatNumber(v)} centerLabel={formatNumber(runs.total)} />
        </AdminSection>
        <AdminSection title="Runs by status">
          <BarList items={statusItems} empty="No runs yet." />
        </AdminSection>
      </div>
    </div>
  );
}
