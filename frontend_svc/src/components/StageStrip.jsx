import { humanize } from '../format.js';
import { StatusBadge } from './Badge.jsx';

// The error code and message come from the run (or the stage detail) when a stage fails.
function failureText(stage, run) {
  if (run?.error?.code) return `${run.error.code}: ${run.error.message ?? ''}`;
  if (typeof stage.detail === 'string') return stage.detail;
  return 'This stage failed.';
}

export default function StageStrip({ run }) {
  const stages = run?.stages ?? [];
  const stageFailed = stages.some((s) => s.status === 'failed');

  return (
    <section className="panel stage-strip" aria-labelledby="stages-title">
      <div className="section-head">
        <h2 id="stages-title">Stages</h2>
        {run && <StatusBadge status={run.status} />}
      </div>
      {!run && <p className="muted">No run yet.</p>}
      {run && stages.length === 0 && <p className="muted">Waiting for the first stage...</p>}
      {stages.length > 0 && (
        <ol className="stage-list">
          {stages.map((stage, index) => (
            <li key={`${stage.name}-${index}`} className={`stage stage-${stage.status}`}>
              <StatusBadge status={stage.status} />
              <span className="stage-label">{stage.label || humanize(stage.name)}</span>
              {stage.status === 'failed' && <span className="stage-error">{failureText(stage, run)}</span>}
            </li>
          ))}
        </ol>
      )}
      {run?.error && !stageFailed && (
        <p className="alert alert-error small" role="alert">
          {run.error.code}: {run.error.message}
        </p>
      )}
      {run?.provider && (
        <p className="muted small">
          Provider {run.provider.name} / {run.provider.model}
          {run.provider.fallback ? ' (fallback used)' : ''}
        </p>
      )}
      {run?.trace_id && <p className="muted small">Trace {run.trace_id}</p>}
    </section>
  );
}
