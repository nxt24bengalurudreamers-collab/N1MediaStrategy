import { useState } from 'react';
import { api, saveBlob } from '../api/client.js';
import { isTerminal } from '../state/useRunState.js';
import { ErrorAlert } from './Alert.jsx';
import ApproveModal from './ApproveModal.jsx';
import ChatThread from './ChatThread.jsx';
import FeedbackBar from './FeedbackBar.jsx';

function chatBlockedReason(run, approved) {
  if (!run) return 'Start a run to use the chat.';
  if (!isTerminal(run.status)) return 'The run is still active. The chat opens when it finishes.';
  if (run.status === 'failed') return 'The run failed, so there is no plan to discuss.';
  if (approved) return 'This plan is approved. The chat is closed for this run.';
  return null;
}

// Right column (opens from the bottom-right button). Keyed by run id in the parent, so local state resets for each run.
export default function HitlPanel({ service, state, onClose }) {
  const { runId, run, approved, canApprove } = state;
  const [modalOpen, setModalOpen] = useState(false);
  const [approvedVersion, setApprovedVersion] = useState(null);
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState(null);

  const historyReady = Boolean(run) && isTerminal(run.status) && run.status !== 'failed';
  const approveLabel = service === 'strategy' ? 'Approve strategy' : 'Approve optimization';
  const shownVersion = approvedVersion ?? run?.current_version ?? null;

  function handleApproved(result) {
    setModalOpen(false);
    setApprovedVersion(result?.plan_version ?? null);
    state.markApproved();
  }

  async function handleDownload() {
    setExporting(true);
    setExportError(null);
    try {
      const { blob, fileName } = await api.downloadExport(service, runId);
      saveBlob(blob, fileName);
    } catch (err) {
      setExportError(err);
    } finally {
      setExporting(false);
    }
  }

  return (
    <section className="panel hitl" aria-labelledby="hitl-title">
      <div className="section-head">
        <h2 id="hitl-title">Review and approval</h2>
        <span className="head-actions">
          {run?.status !== 'needs_review' && (
            <button
              type="button"
              className="btn"
              disabled={approved || !canApprove}
              onClick={() => setModalOpen(true)}
            >
              {approved ? 'Approved' : approveLabel}
            </button>
          )}
          {onClose && (
            <button type="button" className="icon-btn" onClick={onClose} title="Minimize" aria-label="Minimize review and approval">
              ✕
            </button>
          )}
        </span>
      </div>
      {approved && (
        <div className="approved-bar" role="status">
          <span>{shownVersion != null ? `Plan v${shownVersion} approved.` : 'Plan approved.'}</span>
          <button type="button" className="btn btn-secondary" onClick={handleDownload} disabled={exporting}>
            {exporting ? 'Preparing file...' : 'Download Excel'}
          </button>
        </div>
      )}
      <ErrorAlert error={exportError} title="Download failed" />
      <ChatThread
        service={service}
        runId={runId}
        historyReady={historyReady}
        enabled={historyReady && !approved}
        blockedReason={chatBlockedReason(run, approved)}
        onPlanChanged={state.onPlanChanged}
      />
      {approved && <FeedbackBar runId={runId} />}
      {modalOpen && (
        <ApproveModal
          service={service}
          runId={runId}
          onClose={() => setModalOpen(false)}
          onApproved={handleApproved}
          onStale={state.refreshRun}
        />
      )}
    </section>
  );
}
