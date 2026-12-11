import { useEffect, useState } from 'react';
import { api } from '../api/client.js';
import { useRunState } from '../state/useRunState.js';
import UploadPanel from './UploadPanel.jsx';
import StageStrip from './StageStrip.jsx';
import PlanOutput from './PlanOutput.jsx';
import HitlPanel from './HitlPanel.jsx';

// Main area: upload and stages side by side (minimizable), proposed strategy below.
// Review and approval opens as a 30 percent right column from a floating button at the bottom right.
export default function UseCaseWorkspace({ service, envId }) {
  const [useCases, setUseCases] = useState(null);
  const [loadError, setLoadError] = useState(null);
  const [topCollapsed, setTopCollapsed] = useState(false);
  const [reviewOpen, setReviewOpen] = useState(false);
  const state = useRunState({ service, envId });

  useEffect(() => {
    let cancelled = false;
    // Optimization lists only the campaigns whose folder is on the server; if that list fails, all are shown.
    const onServer =
      service === 'optimization'
        ? api.campaignFolders(service).then(
            (data) => new Set((data.items ?? []).map((f) => f.use_case_id)),
            () => null
          )
        : Promise.resolve(null);
    Promise.all([api.useCases(), onServer])
      .then(([data, available]) => {
        if (cancelled) return;
        const cases = (data.items ?? []).filter((u) => u.service === service);
        setUseCases(available ? cases.filter((u) => available.has(u.use_case_id)) : cases);
      })
      .catch((err) => {
        if (!cancelled) setLoadError(err);
      });
    return () => {
      cancelled = true;
    };
  }, [service, envId]);

  const toggleTop = () => setTopCollapsed((c) => !c);

  return (
    <div className={`workspace${reviewOpen ? ' review-open' : ''}`}>
      <div className="col-left">
        <div className={`top-row${topCollapsed ? ' collapsed' : ''}`}>
          <UploadPanel
            folderMode={service === 'optimization'}
            useCases={useCases}
            loadError={loadError}
            starting={state.starting}
            disabled={state.starting || state.active}
            error={state.actionError}
            onRun={state.startRun}
            collapsed={topCollapsed}
            onToggle={toggleTop}
          />
          <StageStrip run={state.run} collapsed={topCollapsed} onToggle={toggleTop} />
        </div>
        <PlanOutput
          service={service}
          run={state.run}
          plan={state.plan}
          error={state.outputError}
        />
      </div>
      {/* Kept mounted while closed so the chat keeps its state. */}
      <div className="col-right" hidden={!reviewOpen}>
        <HitlPanel
          key={state.runId ?? 'no-run'}
          service={service}
          state={state}
          onClose={() => setReviewOpen(false)}
        />
      </div>
      {!reviewOpen && (
        <button
          type="button"
          className="review-fab"
          onClick={() => setReviewOpen(true)}
          aria-haspopup="dialog"
          title="Open review and approval chat"
        >
          <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
            <path
              d="M4 4h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H9l-5 4v-4H4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z"
              fill="currentColor"
            />
            <circle cx="8" cy="11" r="1.3" fill="#2f5597" />
            <circle cx="12" cy="11" r="1.3" fill="#2f5597" />
            <circle cx="16" cy="11" r="1.3" fill="#2f5597" />
          </svg>
          <span className="review-fab-label">Review and approval</span>
        </button>
      )}
    </div>
  );
}
