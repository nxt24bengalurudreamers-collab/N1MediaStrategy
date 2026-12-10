import UseCaseWorkspace from '../components/UseCaseWorkspace.jsx';

// Strategy tab: upload a client media brief (Excel), run the strategy pipeline, review the plan,
// chat with the model, approve, and download the Excel plan.
export default function StrategyPage({ envId }) {
  return <UseCaseWorkspace service="strategy" envId={envId} />;
}
