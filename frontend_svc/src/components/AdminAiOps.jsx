import { useEffect, useMemo, useState } from 'react';
import { api } from '../api/client.js';
import { formatNumber, humanize } from '../format.js';
import { AdminSection, BarList, EmptyState, KpiTile, Pill, ShortId, percentile, shortTime } from './AdminKit.jsx';
import { ErrorAlert } from './Alert.jsx';
import { Donut } from './Charts.jsx';

const STATUS_TONE = { ok: 'ok', fallback: 'warn', error: 'bad' };

// Latency of the latest calls, oldest on the left. Bars over the p95 line are slow calls.
function LatencyStrip({ items, p95 }) {
  const calls = [...items].reverse().slice(-80);
  if (!calls.length) return null;
  const max = Math.max(...calls.map((c) => c.latency_ms || 0), 1);
  const w = 100 / calls.length;
  return (
    <div className="adm-latency">
      <svg viewBox="0 0 100 40" preserveAspectRatio="none" role="img" aria-label="Latency of recent LLM calls">
        {calls.map((c, i) => {
          const h = ((c.latency_ms || 0) / max) * 38;
          const tone = c.status === 'error' ? 'bad' : c.fallback || c.status === 'fallback' ? 'warn' : (c.latency_ms ?? 0) > p95 ? 'slow' : 'ok';
          return (
            <rect key={c.llm_call_id ?? i} x={i * w + w * 0.15} y={40 - h} width={w * 0.7} height={h} className={`lat-${tone}`}>
              <title>{`${humanize(c.purpose ?? '')}: ${formatNumber(c.latency_ms)} ms · ${shortTime(c.created_at)}`}</title>
            </rect>
          );
        })}
        {p95 != null && <line x1="0" x2="100" y1={40 - (p95 / max) * 38} y2={40 - (p95 / max) * 38} className="lat-p95" />}
      </svg>
      <div className="adm-latency-legend">
        <span><i className="lat-ok" />normal</span>
        <span><i className="lat-slow" />above p95</span>
        <span><i className="lat-warn" />fallback</span>
        <span><i className="lat-bad" />error</span>
        <span className="muted">Oldest → newest · dashed line = p95</span>
      </div>
    </div>
  );
}

export default function AdminAiOps() {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [filter, setFilter] = useState('all');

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

  const stats = useMemo(() => {
    const items = data?.items ?? [];
    const lat = items.map((i) => i.latency_ms).filter((v) => Number.isFinite(v));
    const byPurpose = {};
    const byProvider = {};
    items.forEach((i) => {
      const p = i.purpose ?? 'unknown';
      byPurpose[p] = byPurpose[p] ?? { n: 0, lat: 0 };
      byPurpose[p].n += 1;
      byPurpose[p].lat += i.latency_ms || 0;
      const prov = i.provider_name ?? i.provider ?? 'unknown';
      byProvider[prov] = (byProvider[prov] ?? 0) + 1;
    });
    return {
      items,
      fallbacks: items.filter((i) => i.fallback === true).length,
      errors: items.filter((i) => i.status === 'error').length,
      avg: lat.length ? lat.reduce((s, v) => s + v, 0) / lat.length : null,
      p95: percentile(lat, 95),
      inChars: items.reduce((s, i) => s + (i.input_chars || 0), 0),
      outChars: items.reduce((s, i) => s + (i.output_chars || 0), 0),
      purposeItems: Object.entries(byPurpose)
        .map(([k, v]) => ({ label: humanize(k), value: v.n, note: `avg ${formatNumber(v.lat / v.n / 1000, 1)} s` }))
        .sort((a, b) => b.value - a.value),
      providerItems: Object.entries(byProvider).map(([k, v]) => ({ label: k, value: v })),
    };
  }, [data]);

  if (error) return <ErrorAlert error={error} title="Could not load AI ops" />;
  if (!data) return <p className="adm-loading">Loading AI ops…</p>;

  const { items } = stats;
  const errorItems = Object.entries(data.error_codes ?? {}).map(([code, count]) => ({ label: code, value: count, tone: 'bad' }));
  const shown = items.filter((i) => filter === 'all' || (filter === 'issues' ? i.status !== 'ok' || i.fallback : i.purpose === filter));
  const purposes = [...new Set(items.map((i) => i.purpose).filter(Boolean))];
  const maxLat = Math.max(...items.map((i) => i.latency_ms || 0), 1);
  const successRate = items.length ? ((items.length - stats.errors) / items.length) * 100 : null;

  return (
    <div className="adm-stack">
      <div className="adm-hero">
        <div>
          <h2>AI operations</h2>
          <p>Every model call is logged with provider, model, prompt version, latency and outcome. Prompt text is never shown here.</p>
        </div>
      </div>

      <div className="adm-kpis">
        <KpiTile icon="✦" label="Calls listed" value={formatNumber(items.length)} sub="latest 200" />
        <KpiTile icon="✔" label="Success rate" value={successRate != null ? `${formatNumber(successRate, 1)}%` : '—'} sub={`${formatNumber(stats.errors)} errors`} tone={stats.errors ? 'bad' : 'ok'} layer="analysed" />
        <KpiTile icon="⇄" label="Fallbacks" value={formatNumber(stats.fallbacks)} sub="backup adapter used" tone={stats.fallbacks ? 'warn' : 'default'} />
        <KpiTile icon="⏱" label="Avg latency" value={stats.avg != null ? `${formatNumber(stats.avg / 1000, 1)} s` : '—'} sub={`p95 ${formatNumber((stats.p95 ?? 0) / 1000, 1)} s`} layer="analysed" />
        <KpiTile icon="⇣" label="Input volume" value={`${formatNumber(stats.inChars / 1000, 0)}k`} sub={`chars · ≈ ${formatNumber(stats.inChars / 4000, 0)}k tokens`} layer="analysed" />
        <KpiTile icon="⇡" label="Output volume" value={`${formatNumber(stats.outChars / 1000, 0)}k`} sub={`chars · ≈ ${formatNumber(stats.outChars / 4000, 0)}k tokens`} layer="analysed" />
      </div>

      <div className="adm-grid-3">
        <AdminSection title="Calls by purpose" hint="Count and average latency per pipeline step.">
          <BarList items={stats.purposeItems} />
        </AdminSection>
        <AdminSection title="Provider mix">
          <Donut title="" items={stats.providerItems} format={(v) => formatNumber(v)} centerLabel={formatNumber(items.length)} />
        </AdminSection>
        <AdminSection title="Errors by code">
          {errorItems.length ? (
            <BarList items={errorItems} />
          ) : (
            <EmptyState title="No errors recorded">Every listed call returned a usable answer.</EmptyState>
          )}
        </AdminSection>
      </div>

      <AdminSection title="Latency timeline" hint="One bar per call.">
        <LatencyStrip items={items} p95={stats.p95} />
      </AdminSection>

      <AdminSection
        title="LLM call log"
        hint={`${formatNumber(shown.length)} of ${formatNumber(items.length)} calls`}
        right={
          <div className="adm-filters" role="group" aria-label="Filter calls">
            {['all', 'issues', ...purposes].map((f) => (
              <button key={f} type="button" className={`adm-chip${filter === f ? ' on' : ''}`} onClick={() => setFilter(f)}>
                {f === 'all' ? 'All' : f === 'issues' ? 'Issues only' : humanize(f)}
              </button>
            ))}
          </div>
        }
      >
        {shown.length ? (
          <div className="table-wrap adm-table-wrap">
            <table className="data-table adm-table">
              <thead>
                <tr>
                  <th scope="col">Time</th>
                  <th scope="col">Purpose</th>
                  <th scope="col">Provider · model</th>
                  <th scope="col">Prompt</th>
                  <th scope="col">Status</th>
                  <th scope="col" className="num">Latency</th>
                  <th scope="col">Run</th>
                </tr>
              </thead>
              <tbody>
                {shown.map((c) => (
                  <tr key={c.llm_call_id}>
                    <td className="nowrap">{shortTime(c.created_at)}</td>
                    <td>{humanize(c.purpose ?? '—')}</td>
                    <td>
                      <Pill tone={(c.provider_name ?? c.provider) === 'mock' ? 'neutral' : 'brand'}>{c.provider_name ?? c.provider ?? '—'}</Pill>{' '}
                      <span className="muted small">{c.model ?? ''}</span>
                    </td>
                    <td className="muted small">{c.prompt_version ?? '—'}</td>
                    <td>
                      <Pill tone={STATUS_TONE[c.status] ?? 'neutral'}>{humanize(c.status ?? 'unknown')}</Pill>
                      {c.fallback && <Pill tone="warn">fallback</Pill>}
                      {c.error_code && <span className="adm-err">{c.error_code}</span>}
                    </td>
                    <td className="num">
                      <span className="adm-inline-bar">
                        <span style={{ width: `${((c.latency_ms || 0) / maxLat) * 100}%` }} />
                      </span>
                      {formatNumber((c.latency_ms || 0) / 1000, 1)} s
                    </td>
                    <td>
                      <ShortId value={c.run_id} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState tone="info" title="No calls match this filter" />
        )}
      </AdminSection>
    </div>
  );
}
