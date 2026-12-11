import UseCaseWorkspace from '../components/UseCaseWorkspace.jsx';

// Optimization tab (v1): choose a campaign folder (media brief, SDF, creative, device and geography files), run the
// pipeline (pivots per dimension, analysis to date, playbook and memory, LLM verdict, reasoning and new allocation),
// chat, approve (adds a memory row), and download the optimized strategy file.
export default function OptimizationPage({ envId }) {
  return <UseCaseWorkspace service="optimization" envId={envId} />;
}
