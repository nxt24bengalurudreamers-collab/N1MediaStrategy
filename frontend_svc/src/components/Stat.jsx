import { LayerBadge } from './Badge.jsx';

// One labelled number inside a <dl>, as a small tile: label and layer badge on top, the value below.
export default function Stat({ label, value, layer, hint }) {
  return (
    <div className="stat">
      <dt>
        <span className="stat-label">{label}</span>
        {layer && <LayerBadge layer={layer} />}
      </dt>
      <dd>{value}</dd>
      {hint && <p className="stat-hint">{hint}</p>}
    </div>
  );
}
