import { formatNumber } from '../format.js';
import { LayerBadge } from './Badge.jsx';

// Admin metric card.
export default function Card({ title, value, layer = 'observed', decimals = 0 }) {
  return (
    <div className="card">
      <div className="card-label">
        {title} <LayerBadge layer={layer} />
      </div>
      <div className="card-value num">{formatNumber(value, decimals)}</div>
    </div>
  );
}
