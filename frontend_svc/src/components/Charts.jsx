import { useState } from 'react';
import { formatNumber } from '../format.js';

// Categorical hues in fixed order (validated palette, light mode). Never cycled: past 7 slices fold into "Other".
export const SERIES = ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#008a17', '#6a4ce2'];
const OTHER = '#9aa3af';

function foldSlices(items) {
  const clean = items.filter((d) => Number(d.value) > 0);
  if (clean.length <= SERIES.length) return clean.map((d, i) => ({ ...d, color: SERIES[i] }));
  const head = clean.slice(0, SERIES.length - 1).map((d, i) => ({ ...d, color: SERIES[i] }));
  const rest = clean.slice(SERIES.length - 1).reduce((s, d) => s + Number(d.value), 0);
  return [...head, { label: 'Other', value: rest, color: OTHER }];
}

function arcPath(cx, cy, r, inner, a0, a1) {
  const large = a1 - a0 > Math.PI ? 1 : 0;
  const p = (rad, a) => [cx + rad * Math.sin(a), cy - rad * Math.cos(a)];
  const [x0, y0] = p(r, a0);
  const [x1, y1] = p(r, a1);
  const [x2, y2] = p(inner, a1);
  const [x3, y3] = p(inner, a0);
  return `M${x0},${y0} A${r},${r} 0 ${large} 1 ${x1},${y1} L${x2},${y2} A${inner},${inner} 0 ${large} 0 ${x3},${y3} Z`;
}

// Donut with a legend that carries each slice's name and share, so identity is never color alone.
// items: [{ label, value }] in a stable order (the same entity keeps the same color across donuts).
export function Donut({ title, items, format = (v) => `${formatNumber(v, 1)}%`, centerLabel }) {
  const [hover, setHover] = useState(null);
  const slices = foldSlices(items ?? []);
  const total = slices.reduce((s, d) => s + Number(d.value), 0);
  if (!total) return null;
  const size = 150;
  const c = size / 2;
  const gap = slices.length > 1 ? 0.012 : 0;
  let angle = 0;
  const arcs = slices.map((d) => {
    const sweep = (Number(d.value) / total) * Math.PI * 2;
    const a0 = angle + gap;
    const a1 = Math.max(angle + sweep - gap, a0 + 0.001);
    angle += sweep;
    return { ...d, a0, a1, share: (Number(d.value) / total) * 100 };
  });
  const shown = hover != null ? arcs[hover] : null;
  return (
    <figure className="chart donut-chart">
      <figcaption className="chart-title">{title}</figcaption>
      <div className="donut-body">
        <svg viewBox={`0 0 ${size} ${size}`} width={size} height={size} role="img" aria-label={title}>
          {arcs.map((d, i) => (
            <path
              key={d.label}
              d={arcPath(c, c, hover === i ? 72 : 68, 44, d.a0, Math.min(d.a1, d.a0 + Math.PI * 2 - 0.0001))}
              fill={d.color}
              onMouseEnter={() => setHover(i)}
              onMouseLeave={() => setHover(null)}
            >
              <title>{`${d.label}: ${format(d.value)}`}</title>
            </path>
          ))}
          <text x={c} y={c - 2} textAnchor="middle" className="donut-center-value">
            {shown ? `${formatNumber(shown.share, 1)}%` : centerLabel ?? ''}
          </text>
          <text x={c} y={c + 14} textAnchor="middle" className="donut-center-label">
            {shown ? shown.label : ''}
          </text>
        </svg>
        <ul className="chart-legend">
          {arcs.map((d, i) => (
            <li
              key={d.label}
              className={hover === i ? 'active' : ''}
              onMouseEnter={() => setHover(i)}
              onMouseLeave={() => setHover(null)}
            >
              <span className="swatch" style={{ background: d.color }} />
              <span className="legend-label">{d.label}</span>
              <span className="legend-value num">{format(d.value)}</span>
            </li>
          ))}
        </ul>
      </div>
    </figure>
  );
}

// KPI index per row (100 = on target; direction-adjusted, higher is better). Different KPIs share one axis only as an index.
// rows: [{ label, kpi, target, actual, index, higherIsBetter }]
export function TargetVsActual({ title, rows, formatValue = (v) => formatNumber(v, 4) }) {
  const [hover, setHover] = useState(null);
  const data = (rows ?? []).filter((r) => typeof r.index === 'number');
  if (!data.length) return null;
  const maxPct = Math.max(150, ...data.map((r) => r.index * 100));
  const scale = (v) => (Math.min(v, maxPct) / maxPct) * 100;
  return (
    <figure className="chart tva-chart">
      <figcaption className="chart-title">{title}</figcaption>
      <div className="tva-rows" role="list">
        {data.map((r, i) => {
          const pct = r.index * 100;
          const onTarget = r.status ? r.status === 'good' : pct >= 100;
          return (
            <div
              key={`${r.label}-${i}`}
              role="listitem"
              className={`tva-row${hover === i ? ' active' : ''}`}
              onMouseEnter={() => setHover(i)}
              onMouseLeave={() => setHover(null)}
            >
              <span className="tva-label" title={r.label}>
                {r.label}
                <span className="muted small"> · {r.kpi}</span>
              </span>
              <span className="tva-track">
                <span className="tva-bar" style={{ width: `${scale(pct)}%` }} />
                <span className="tva-target" style={{ left: `${scale(100)}%` }} aria-hidden="true" />
              </span>
              <span className="tva-value num">
                {formatNumber(pct, 0)}%
                <span className={`tva-flag ${onTarget ? 'ok' : 'off'}`}>{onTarget ? '✓ on target' : '✕ off target'}</span>
              </span>
              {hover === i && (
                <span className="chart-tip" role="tooltip">
                  Target {formatValue(r.target)} · Actual {formatValue(r.actual)}
                </span>
              )}
            </div>
          );
        })}
      </div>
      <p className="small muted">Bar: KPI index to date as a percent of target, adjusted so higher is better for every KPI (for cost KPIs such as CPA, lower actual cost reads higher). The line marks 100%.</p>
    </figure>
  );
}
