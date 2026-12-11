import { Component } from 'react';
import { formatCell } from '../format.js';
import { isTerminal } from '../state/useRunState.js';
import { ErrorAlert } from './Alert.jsx';
import FourLayers from './FourLayers.jsx';
import StrategyPlan from './StrategyPlan.jsx';
import OptimizationOutput from './OptimizationOutput.jsx';
import { GuardrailsSection, ProjectionsBox } from './PlanSections.jsx';

// V1: output that failed validation (for example, shares that do not sum to 100) is shown as returned,
// with the warnings listed above it. A second checking agent comes later.
function ValidationWarnings({ run, plan }) {
  const warnings = plan?.warnings ?? run.warnings ?? [];
  return (
    <section className="alert alert-warn" aria-labelledby="review-title">
      <h3 id="review-title">This output did not pass the checks. It is shown as returned.</h3>
      {warnings.length > 0 && (
        <ul className="plain-list">
          {warnings.map((w, index) => (
            <li key={index}>{typeof w === 'string' ? w : formatCell(w?.message ?? w)}</li>
          ))}
        </ul>
      )}
    </section>
  );
}

// If the returned plan cannot be drawn (missing or malformed fields), show it as raw JSON instead.
class RawFallback extends Component {
  constructor(props) {
    super(props);
    this.state = { failed: false };
  }

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <section className="plan-section">
        <p className="muted small">The output could not be laid out, so it is shown as returned.</p>
        <pre className="code raw-output">{JSON.stringify(this.props.plan, null, 2)}</pre>
      </section>
    );
  }
}

function PlanBody({ service, plan }) {
  return (
    <div className="plan-body">
      {service === 'strategy' ? <StrategyPlan plan={plan} /> : <OptimizationOutput plan={plan} />}
      {service !== 'strategy' && <GuardrailsSection guardrails={plan.guardrails} />}
      <ProjectionsBox projections={plan.projections} />
      <section className="plan-section layers-section" aria-labelledby="layers-title">
        <h3 id="layers-title">Four layers</h3>
        <FourLayers layers={plan.layers} />
      </section>
    </div>
  );
}

// Shows the latest plan version only (no version picker in V1).
export default function PlanOutput({ service, run, plan, error }) {
  const heading = service === 'optimization' ? 'Proposed optimization' : 'Proposed strategy';

  function renderBody() {
    if (!run) return <p className="muted">Start a run. The {heading.toLowerCase()} appears here.</p>;
    if (!isTerminal(run.status)) return <p className="muted">The output appears when the run finishes.</p>;
    if (run.status === 'failed') {
      return <p className="muted">The run failed, so no plan was produced. See the failed stage above.</p>;
    }
    return (
      <>
        {run.status === 'needs_review' && <ValidationWarnings run={run} plan={plan} />}
        {plan ? (
          <RawFallback key={plan.version ?? 'plan'} plan={plan}>
            <PlanBody service={service} plan={plan} />
          </RawFallback>
        ) : <p className="muted">Loading the plan...</p>}
      </>
    );
  }

  return (
    <section className="panel output-pane" aria-labelledby="output-title">
      <div className="section-head">
        <h2 id="output-title">{heading}</h2>
      </div>
      <ErrorAlert error={error} title="Could not load the plan" />
      {renderBody()}
    </section>
  );
}
