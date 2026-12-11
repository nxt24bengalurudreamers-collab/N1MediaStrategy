import { formatCell, humanize } from '../format.js';
import { LayerBadge } from './Badge.jsx';

const LAYERS = [
  { id: 'observed', hint: 'What the data shows' },
  { id: 'analysed', hint: 'What was calculated' },
  { id: 'proposed', hint: 'What to change' },
  { id: 'justified', hint: 'Why, with risks' },
];

const isEmpty = (v) =>
  v === null || v === undefined || v === '' || (Array.isArray(v) && v.length === 0) ||
  (typeof v === 'object' && !Array.isArray(v) && Object.keys(v).length === 0);

// True when no layer carries anything (for example a chat reply to a greeting).
export function layersEmpty(layers) {
  return !layers || LAYERS.every(({ id }) => isEmpty(layers[id]));
}

// Renders any JSON value as readable text: lists, label/value rows or plain values.
export function LayerValue({ value }) {
  if (isEmpty(value)) return <p className="muted small">Nothing recorded.</p>;
  if (Array.isArray(value)) {
    const plain = value.every((item) => item === null || typeof item !== 'object');
    return (
      <ul className={plain ? 'layer-list' : 'layer-list layer-list-rich'}>
        {value.map((item, index) => (
          <li key={index}>
            <LayerValue value={item} />
          </li>
        ))}
      </ul>
    );
  }
  if (typeof value === 'object') {
    return (
      <dl className="kv">
        {Object.entries(value).map(([key, inner]) => (
          <div key={key} className="kv-row">
            <dt>{humanize(key)}</dt>
            <dd>
              <LayerValue value={inner} />
            </dd>
          </div>
        ))}
      </dl>
    );
  }
  return <span>{formatCell(value)}</span>;
}

// Four layers as a grid of cards: observed, analysed, proposed, justified. `compact` stacks them (chat column).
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
