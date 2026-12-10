import { LayerBadge } from './Badge.jsx';

// One labelled number inside a <dl>. Numbers are right-aligned by the .num class.
export default function Stat({ label, value, layer }) {
  return (
    <div className="stat">
      <dt>
        {label}
        {layer && (
          <>
            {' '}
            <LayerBadge layer={layer} />
          </>
        )}
      </dt>
      <dd className="num">{value}</dd>
    </div>
  );
}
