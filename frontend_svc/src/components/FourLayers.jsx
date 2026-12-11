import { formatCell, formatNumber, humanize } from '../format.js';
import { LayerBadge } from './Badge.jsx';

const LAYERS = [
  { id: 'observed', hint: 'What the data shows' },
  { id: 'analysed', hint: 'What was calculated' },
  { id: 'proposed', hint: 'What to change' },
  { id: 'justified', hint: 'Why, with risks' },
];

const MAX_TABLE_COLUMNS = 8;

const isEmpty = (v) =>
  v === null || v === undefined || v === '' || (Array.isArray(v) && v.length === 0) ||
  (typeof v === 'object' && !Array.isArray(v) && Object.keys(v).length === 0);
const isPlain = (v) => v === null || typeof v !== 'object';
const isRecord = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);

// True when no layer carries anything (for example a chat reply to a greeting).
export function layersEmpty(layers) {
  return !layers || LAYERS.every(({ id }) => isEmpty(layers[id]));
}

// A short, readable cell: numbers with separators, short lists joined, larger objects summarised.
function cellText(value) {
  if (isEmpty(value)) return '—';
  if (typeof value === 'number') return formatNumber(value, Math.abs(value) < 10 ? 3 : 2);
  if (Array.isArray(value)) return value.every(isPlain) ? value.map((v) => formatCell(v)).join(', ') : `${value.length} items`;
  if (isRecord(value)) {
    return Object.entries(value)
      .filter(([, v]) => isPlain(v))
      .map(([k, v]) => `${humanize(k)}: ${cellText(v)}`)
      .join(' · ');
  }
  return formatCell(value);
}

// A list of records becomes a compact table (columns: the keys the rows share, plain values first).
function RecordTable({ rows }) {
  const keys = [];
  rows.forEach((row) => Object.keys(row).forEach((k) => !keys.includes(k) && keys.push(k)));
  const ordered = [...keys.filter((k) => rows.some((r) => isPlain(r[k]))), ...keys.filter((k) => !rows.some((r) => isPlain(r[k])))];
  const cols = ordered.slice(0, MAX_TABLE_COLUMNS);
  const numeric = (k) => rows.every((r) => r[k] === null || r[k] === undefined || typeof r[k] === 'number');
  return (
    <div className="table-wrap layer-table">
      <table className="data-table">
        <thead>
          <tr>
            {cols.map((k) => (
              <th key={k} scope="col" className={numeric(k) ? 'num' : undefined}>
                {humanize(k)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>
              {cols.map((k) => (
                <td key={k} className={numeric(k) ? 'num' : undefined}>
                  {cellText(row[k])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// An object of plain values becomes a grid of small fact tiles.
function FactGrid({ record }) {
  return (
    <dl className="fact-grid">
      {Object.entries(record).map(([k, v]) => (
        <div key={k} className="fact">
          <dt>{humanize(k)}</dt>
          <dd>{cellText(v)}</dd>
        </div>
      ))}
    </dl>
  );
}

// Renders any JSON value as readable content: tables for lists of records, tiles for flat objects,
// sub-headings for nested objects, bullet lists for lists of text.
export function LayerValue({ value, depth = 0 }) {
  if (isEmpty(value)) return <p className="muted small">Nothing recorded.</p>;
  if (Array.isArray(value)) {
    if (value.every(isRecord)) return <RecordTable rows={value} />;
    return (
      <ul className="layer-list">
        {value.map((item, index) => (
          <li key={index}>{isPlain(item) ? formatCell(item) : <LayerValue value={item} depth={depth + 1} />}</li>
        ))}
      </ul>
    );
  }
  if (isRecord(value)) {
    const flat = Object.values(value).every((v) => isPlain(v) || (Array.isArray(v) && v.length <= 4 && v.every(isPlain)));
    if (flat && depth > 0) return <FactGrid record={value} />;
    const plain = Object.entries(value).filter(([, v]) => isPlain(v) || (Array.isArray(v) && v.length <= 4 && v.every(isPlain)));
    const nested = Object.entries(value).filter(([k]) => !plain.some(([p]) => p === k));
    return (
      <div className="layer-groups">
        {plain.length > 0 && <FactGrid record={Object.fromEntries(plain)} />}
        {nested.map(([key, inner]) => (
          <section key={key} className={`layer-group layer-group-d${Math.min(depth, 2)}`}>
            <h5 className="layer-group-title">{humanize(key)}</h5>
            <LayerValue value={inner} depth={depth + 1} />
          </section>
        ))}
      </div>
    );
  }
  return <span>{formatCell(value)}</span>;
}

// Four layers, always shown: one full-width card per layer (observed, analysed, proposed, justified).
// `compact` is the chat column version.
export default function FourLayers({ layers, compact = false }) {
  return (
    <div className={compact ? 'four-layers four-layers-compact' : 'four-layers'}>
      {LAYERS.map(({ id, hint }) => (
        <article key={id} className={`layer-card layer-card-${id}`}>
          <header className="layer-card-head">
            <LayerBadge layer={id} />
            <span className="layer-hint">{hint}</span>
          </header>
          <div className="layer-body">
            <LayerValue value={layers?.[id]} />
          </div>
        </article>
      ))}
    </div>
  );
}
