import { humanize } from '../format.js';

// Layer badges: observed, analysed, proposed, justified, projected.
export function LayerBadge({ layer }) {
  return <span className={`badge badge-${layer}`}>{layer}</span>;
}

// Run, stage and guardrail states: for example succeeded, running, pass, not_evaluated.
export function StatusBadge({ status }) {
  const value = status || 'unknown';
  return <span className={`status status-${value}`}>{humanize(value)}</span>;
}
