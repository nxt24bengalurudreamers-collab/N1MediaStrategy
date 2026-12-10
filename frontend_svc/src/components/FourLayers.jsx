import { formatCell, humanize } from '../format.js';
import { LayerBadge } from './Badge.jsx';

const LAYERS = ['observed', 'analysed', 'proposed', 'justified'];

// Renders any JSON value as readable text: lists, key/value pairs or plain values.
export function LayerValue({ value }) {
  if (value === null || value === undefined || value === '') {
    return <p className="muted">Nothing recorded.</p>;
  }
  if (Array.isArray(value)) {
    if (value.length === 0) return <p className="muted">Nothing recorded.</p>;
    return (
      <ul className="plain-list">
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

// Four-layer accordion: observed, analysed, proposed, justified.
export default function FourLayers({ layers }) {
  return (
    <div className="four-layers">
      {LAYERS.map((layer) => (
        <details key={layer} className="layer">
          <summary>
            <LayerBadge layer={layer} />
          </summary>
          <div className="layer-body">
            <LayerValue value={layers?.[layer]} />
          </div>
        </details>
      ))}
    </div>
  );
}
