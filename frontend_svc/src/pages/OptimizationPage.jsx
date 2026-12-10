import UseCaseWorkspace from '../components/UseCaseWorkspace.jsx';

// Optimization tab: upload one DV360 daily line-item file, run the optimization pipeline (pivots, pacing,
// KPI index, quadrants), review the next-window actions, chat, approve, and download the Excel plan.
export default function OptimizationPage({ envId }) {
  return <UseCaseWorkspace service="optimization" envId={envId} />;
}
