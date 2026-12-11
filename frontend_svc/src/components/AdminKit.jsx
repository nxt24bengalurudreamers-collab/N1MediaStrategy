import { formatNumber, humanize } from '../format.js';
import { LayerBadge } from './Badge.jsx';

// Shared building blocks for the Admin sub-tabs (Analytics, AI Ops, Governance). Display only.

export function KpiTile({ label, value, sub, tone = 'default', layer = 'observed', icon }) {
  return (
    <div className={`adm-kpi adm-kpi-${tone}`}>
      <div className="adm-kpi-top">
        {icon && <span className="adm-kpi-icon" aria-hidden="true">{icon}</span>}
        <span className="adm-kpi-label">{label}</span>
        {layer && <LayerBadge layer={layer} />}
      </div>
      <div className="adm-kpi-value num">{value}</div>
      {sub && <div className="adm-kpi-sub">{sub}</div>}
    </div>
  );
}

export function AdminSection({ title, hint, right, children, className = '' }) {
  return (
    <section className={`adm-panel ${className}`}>
      <header className="adm-panel-head">
        <div>
          <h3>{title}</h3>
          {hint && <p className="adm-hint">{hint}</p>}
        </div>
        {right && <div className="adm-panel-right">{right}</div>}
      </header>
      {children}
    </section>
  );
}

// Horizontal bar list: [{ label, value, note, tone }]. Bars share one scale.
export function BarList({ items, format = (v) => formatNumber(v), empty = 'Nothing to show yet.' }) {
  const rows = (items ?? []).filter((d) => Number(d.value) > 0);
  if (!rows.length) return <p className="adm-empty">{empty}</p>;
  const max = Math.max(...rows.map((d) => Number(d.value)));
  return (
    <ul className="adm-bars">
      {rows.map((d) => (
        <li key={d.label}>
          <span className="adm-bar-label" title={d.label}>
            {d.label}
          </span>
          <span className="adm-bar-track">
            <span className={`adm-bar adm-bar-${d.tone ?? 'brand'}`} style={{ width: `${(Number(d.value) / max) * 100}%` }} />
          </span>
          <span className="adm-bar-value num">
            {format(d.value)}
            {d.note && <span className="adm-bar-note">{d.note}</span>}
          </span>
        </li>
      ))}
    </ul>
  );
}

// Ring meter for a 0..1 ratio.
export function Ring({ ratio, label, tone = 'brand', size = 88 }) {
  const r = 36;
  const c = 2 * Math.PI * r;
  const safe = Number.isFinite(ratio) ? Math.max(0, Math.min(1, ratio)) : 0;
  return (
    <figure className={`adm-ring adm-ring-${tone}`}>
      <svg viewBox="0 0 88 88" width={size} height={size} role="img" aria-label={`${label}: ${formatNumber(safe * 100, 1)}%`}>
        <circle cx="44" cy="44" r={r} className="adm-ring-bg" />
        <circle cx="44" cy="44" r={r} className="adm-ring-fg" strokeDasharray={`${c * safe} ${c}`} />
        <text x="44" y="49" textAnchor="middle">
          {Number.isFinite(ratio) ? `${formatNumber(safe * 100, 0)}%` : '—'}
        </text>
      </svg>
      <figcaption>{label}</figcaption>
    </figure>
  );
}

export function Pill({ tone = 'neutral', children, title }) {
  return (
    <span className={`adm-pill adm-pill-${tone}`} title={title}>
      {children}
    </span>
  );
}

export function EmptyState({ tone = 'ok', title, children }) {
  return (
    <div className={`adm-emptystate adm-emptystate-${tone}`}>
      <span className="adm-emptystate-icon" aria-hidden="true">
        {tone === 'ok' ? '✓' : 'i'}
      </span>
      <div>
        <strong>{title}</strong>
        {children && <p>{children}</p>}
      </div>
    </div>
  );
}

export function ShortId({ value, size = 10 }) {
  if (!value) return <span className="muted">—</span>;
  const text = String(value);
  return (
    <code className="adm-id" title={text}>
      {text.length > size + 2 ? `${text.slice(0, size)}…` : text}
    </code>
  );
}

export function relativeTime(iso) {
  if (!iso) return '—';
  const t = new Date(iso).getTime();
  if (!Number.isFinite(t)) return String(iso);
  const s = Math.round((Date.now() - t) / 1000);
  if (s < 60) return 'just now';
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  return `${Math.floor(s / 86400)} d ago`;
}

export function shortTime(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? String(iso)
    : d.toLocaleString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
}

export function countBy(rows, key) {
  const out = {};
  (rows ?? []).forEach((r) => {
    const k = r?.[key] ?? 'unknown';
    out[k] = (out[k] ?? 0) + 1;
  });
  return out;
}

export function toItems(map, { tone } = {}) {
  return Object.entries(map ?? {})
    .map(([k, v]) => ({ label: humanize(k), value: Number(v) || 0, tone }))
    .sort((a, b) => b.value - a.value);
}

export function percentile(values, p) {
  const v = (values ?? []).filter((x) => Number.isFinite(x)).sort((a, b) => a - b);
  if (!v.length) return null;
  return v[Math.min(v.length - 1, Math.floor((p / 100) * v.length))];
}
