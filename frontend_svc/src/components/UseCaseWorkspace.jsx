import { useEffect, useState } from 'react';
import { api } from '../api/client.js';
import { useRunState } from '../state/useRunState.js';
import UploadPanel from './UploadPanel.jsx';
import StageStrip from './StageStrip.jsx';
import PlanOutput from './PlanOutput.jsx';
import HitlPanel from './HitlPanel.jsx';

// Two columns. Left: upload, stages, AI output. Right: review and approval.
export default function UseCaseWorkspace({ service, envId }) {
  const [useCases, setUseCases] = useState(null);
  const [loadError, setLoadError] = useState(null);
  const state = useRunState({ service, envId });

  useEffect(() => {
    let cancelled = false;
    api
      .useCases()
      .then((data) => {
        if (!cancelled) setUseCases((data.items ?? []).filter((u) => u.service === service));
      })
      .catch((err) => {
        if (!cancelled) setLoadError(err);
      });
    return () => {
      cancelled = true;
    };
  }, [service, envId]);

  return (
    <div className="workspace">
      <div className="col-left">
        <UploadPanel
          folderMode={service === 'optimization'}
          useCases={useCases}
          loadError={loadError}
          starting={state.starting}
          disabled={state.starting || state.active}
          error={state.actionError}
          onRun={state.startRun}
        />
        <StageStrip run={state.run} />
        <PlanOutput
          service={service}
          run={state.run}
          plan={state.plan}
          versions={state.versions}
          selectedVersion={state.selectedVersion}
          onSelectVersion={state.setSelectedVersion}
          error={state.outputError}
        />
      </div>
      <div className="col-right">
        <HitlPanel key={state.runId ?? 'no-run'} service={service} state={state} />
      </div>
    </div>
  );
}
