import { useEffect, useRef, useState } from 'react';
import { api } from '../api/client.js';
import { formatCell, formatNumber, formatPercent } from '../format.js';
import { ErrorAlert } from './Alert.jsx';
import DataTable, { numCol, textCol } from './DataTable.jsx';
import Stat from './Stat.jsx';

const CHANNEL_COLUMNS = [
  textCol('channel', 'Channel', ['channel', 'name', 'label']),
  numCol('share', 'Share', ['share_pct'], formatPercent),
  numCol('amount', 'Allocated', ['allocated', 'amount']),
];

function PreviewSummary({ service, preview }) {
  const highlights = (preview.highlights ?? []).slice(0, 5);
  const warningCount = preview.warnings?.length ?? 0;
  return (
    <div className="preview">
      <dl className="summary-grid">
        <Stat label="Plan version" value={preview.plan_version != null ? `v${preview.plan_version}` : '—'} />
        <Stat label="Budget total" layer="observed" value={formatNumber(preview.budget?.total)} />
        <Stat label="Budget allocated" layer="proposed" value={formatNumber(preview.budget?.allocated)} />
        {service === 'optimization' && (
          <Stat label="Actions" layer="proposed" value={formatNumber(preview.actions_count)} />
        )}
        <Stat label="Open warnings" value={formatNumber(warningCount)} />
      </dl>
      {service === 'strategy' && (
        <>
          <h3>Channel split</h3>
          <DataTable columns={CHANNEL_COLUMNS} rows={preview.channel_split ?? []} empty="No channel split." />
        </>
      )}
      {highlights.length > 0 && (
        <>
          <h3>Highlights</h3>
          <ul className="plain-list">
            {highlights.map((h, index) => (
              <li key={index}>{typeof h === 'string' ? h : formatCell(h?.text ?? h?.label ?? h)}</li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}

// Confirms the approval. Nothing is sent to the server until the user clicks Approve.
export default function ApproveModal({ service, runId, onClose, onApproved, onStale }) {
  const [preview, setPreview] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const reviewButton = useRef(null);
  const noun = service === 'strategy' ? 'strategy' : 'optimization';

  useEffect(() => {
    let cancelled = false;
    api
      .previewApproval(service, runId)
      .then((data) => {
        if (!cancelled) setPreview(data);
      })
      .catch((err) => {
        if (!cancelled) setError(err);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [service, runId]);

  // The safer choice has focus when the dialog opens.
  useEffect(() => {
    reviewButton.current?.focus();
  }, []);

  useEffect(() => {
    function onKey(event) {
      if (event.key === 'Escape' && !busy) onClose();
    }
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [busy, onClose]);

  async function approve() {
    if (!preview || busy) return;
    setBusy(true);
    setError(null);
    try {
      const result = await api.approve(service, runId, preview.plan_version);
      onApproved(result);
    } catch (err) {
      setError(err);
      if (err.code === 'STALE_PLAN_VERSION' || err.code === 'STATE_CONFLICT') onStale();
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="modal-backdrop">
      <div className="modal" role="dialog" aria-modal="true" aria-labelledby="approve-title">
        <h2 id="approve-title">Approve this {noun}?</h2>
        {loading && <p className="muted">Loading the summary...</p>}
        {preview && <PreviewSummary service={service} preview={preview} />}
        <ErrorAlert error={error} />
        <div className="modal-actions">
          <button
            type="button"
            className="btn btn-secondary"
            ref={reviewButton}
            onClick={onClose}
            disabled={busy}
          >
            Let me review once again
          </button>
          <button type="button" className="btn" onClick={approve} disabled={!preview || busy}>
            Approve
          </button>
        </div>
      </div>
    </div>
  );
}
