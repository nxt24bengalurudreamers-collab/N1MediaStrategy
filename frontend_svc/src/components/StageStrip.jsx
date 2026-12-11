import { humanize } from '../format.js';
import { StatusBadge } from './Badge.jsx';

// The error code and message come from the run (or the stage detail) when a stage fails.
function failureText(stage, run) {
  if (run?.error?.code) return `${run.error.code}: ${run.error.message ?? ''}`;
  if (typeof stage.detail === 'string') return stage.detail;
  return 'This stage failed.';
}

// The provider and model name are not shown to the planner.
export default function StageStrip({ run, collapsed = false, onToggle }) {
  const stages = run?.stages ?? [];
  const stageFailed = stages.some((s) => s.status === 'failed');
  // The stage running now (for example "Uploading"), shown beside the heading while the run is active.
  const runningStage = stages.find((s) => s.status === 'running');
  const current = runningStage ? runningStage.label || humanize(runningStage.name) : null;

  return (
    <section className={`panel stage-strip${collapsed ? ' collapsed' : ''}`} aria-labelledby="stages-title">
      <div className="section-head">
        <h2 id="stages-title" className="stages-title">
          Stages
          {current && (
            <span className="stage-current" role="status">
              <span className="stage-current-dot" aria-hidden="true" />
              {current}
            </span>
          )}
        </h2>
        <span className="head-actions">
          {run && !['succeeded', 'needs_review', 'failed'].includes(run.status) && (
            <span className="spinner" aria-label="Run in progress" />
          )}
          {run && <StatusBadge status={run.status} />}
          {onToggle && (
            <button
              type="button"
              className="icon-btn"
              onClick={onToggle}
              aria-expanded={!collapsed}
              title={collapsed ? 'Expand' : 'Minimize'}
            >
              {collapsed ? '▸' : '▾'}
            </button>
          )}
        </span>
      </div>
      {!collapsed && (
        <>
          {!run && <p className="muted">No run yet.</p>}
          {run && stages.length === 0 && <p className="muted">Waiting for the first stage...</p>}
          {stages.length > 0 && (
            <ol className="stage-list">
              {stages.map((stage, index) => (
                <li key={`${stage.name}-${index}`} className={`stage stage-${stage.status}`}>
                  <StatusBadge status={stage.status} />
                  <span className="stage-label">{stage.label || humanize(stage.name)}</span>
                  {stage.status === 'running' && <span className="spinner" aria-label="In progress" />}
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
          {run?.trace_id && <p className="muted small">Trace {run.trace_id}</p>}
        </>
      )}
    </section>
  );
}
