import { formatCell } from '../format.js';
import { isTerminal } from '../state/useRunState.js';
import { ErrorAlert } from './Alert.jsx';
import FourLayers from './FourLayers.jsx';
import StrategyPlan from './StrategyPlan.jsx';
import OptimizationOutput from './OptimizationOutput.jsx';
import { BudgetSection, GuardrailsSection, ProjectionsBox } from './PlanSections.jsx';

function ValidationWarnings({ run, plan }) {
  const warnings = plan?.warnings ?? run.warnings ?? [];
  const rawRef = plan?.raw_llm_ref ?? run.raw_llm_ref;
  return (
    <section className="alert alert-warn" aria-labelledby="review-title">
      <h3 id="review-title">This plan needs review</h3>
      {warnings.length > 0 ? (
        <ul className="plain-list">
          {warnings.map((w, index) => (
            <li key={index}>{typeof w === 'string' ? w : formatCell(w?.message ?? w)}</li>
          ))}
        </ul>
      ) : (
        <p>No warning text was returned.</p>
      )}
      {rawRef && (
        <p className="small">
          Raw LLM output reference: <code className="code">{String(rawRef)}</code>
        </p>
      )}
      <p className="small">Approval is not available for this run.</p>
    </section>
  );
}

function PlanBody({ service, plan }) {
  return (
    <div className="plan-body">
      <BudgetSection budget={plan.budget} />
      {service === 'strategy' ? <StrategyPlan plan={plan} /> : <OptimizationOutput plan={plan} />}
      {service !== 'strategy' && <GuardrailsSection guardrails={plan.guardrails} />}
      <ProjectionsBox projections={plan.projections} />
      <section className="plan-section">
        <h3>Four layers</h3>
        <FourLayers layers={plan.layers} />
      </section>
    </div>
  );
}

// Latest (or selected) plan version for the run.
export default function PlanOutput({ service, run, plan, versions, selectedVersion, onSelectVersion, error }) {
  const latest = run?.current_version ?? null;
  const shown = selectedVersion ?? latest;

  function renderBody() {
    if (!run) return <p className="muted">Upload a file and start a run. The AI output appears here.</p>;
    if (!isTerminal(run.status)) return <p className="muted">The output appears when the run finishes.</p>;
    if (run.status === 'failed') {
      return <p className="muted">The run failed, so no plan was produced. See the failed stage above.</p>;
    }
    return (
      <>
        {run.status === 'needs_review' && <ValidationWarnings run={run} plan={plan} />}
        {plan ? <PlanBody service={service} plan={plan} /> : <p className="muted">Loading the plan...</p>}
      </>
    );
  }

  return (
    <section className="panel output-pane" aria-labelledby="output-title">
      <div className="section-head">
        <h2 id="output-title">AI output</h2>
        {versions.length > 0 && (
          <label className="version-field">
            <span>Version</span>
            <select
              value={shown ?? ''}
              onChange={(e) => {
                const v = Number(e.target.value);
                onSelectVersion(v === latest ? null : v);
              }}
            >
              {versions.map((v) => (
                <option key={v.version} value={v.version}>
                  {`v${v.version}`}
                  {v.valid === false ? ' (invalid)' : ''}
                  {v.change_request ? ' (changed)' : ''}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
      <ErrorAlert error={error} title="Could not load the plan" />
      {renderBody()}
    </section>
  );
}
