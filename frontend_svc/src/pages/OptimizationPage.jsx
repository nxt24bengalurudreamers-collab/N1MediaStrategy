import UseCaseWorkspace from '../components/UseCaseWorkspace.jsx';

// Optimization tab: choose a campaign folder (media brief and CSV files), run the optimization pipeline (pivots, pacing,
// KPI index, quadrants), review the next-window actions, chat, approve, and download the Excel plan.
export default function OptimizationPage({ envId }) {
  return <UseCaseWorkspace service="optimization" envId={envId} />;
}
