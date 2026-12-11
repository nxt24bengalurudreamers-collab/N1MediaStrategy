import { useId, useRef, useState } from 'react';
import { ApiError } from '../api/client.js';
import { ErrorAlert } from './Alert.jsx';

function normalizeAccepts(accepts) {
  return (accepts ?? []).map((a) => {
    const ext = String(a).trim().toLowerCase();
    return ext.startsWith('.') ? ext : `.${ext}`;
  });
}

function isAccepted(fileName, accepts) {
  if (accepts.length === 0) return true;
  const lower = fileName.toLowerCase();
  return accepts.some((ext) => lower.endsWith(ext));
}

// The use case is chosen from the file: the first use case whose accepted types match the file name.
function useCaseForFile(file, useCases) {
  if (!file) return null;
  return (useCases ?? []).find((u) => isAccepted(file.name, normalizeAccepts(u.accepts))) ?? null;
}

function formatSize(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function CollapseButton({ collapsed, onToggle }) {
  return (
    <button
      type="button"
      className="icon-btn"
      onClick={onToggle}
      aria-expanded={!collapsed}
      title={collapsed ? 'Expand' : 'Minimize'}
    >
      {collapsed ? '▸' : '▾'}
    </button>
  );
}

// Strategy: drop or choose a brief file; the use case follows from the file type; run.
// Optimization (folderMode): choose a campaign, select its folder on the server, run. No file is uploaded.
export default function UploadPanel({
  useCases,
  loadError,
  starting,
  disabled,
  error,
  onRun,
  folderMode = false,
  collapsed = false,
  onToggle,
}) {
  const ids = { campaign: useId(), file: useId() };
  const inputRef = useRef(null);
  const [campaignId, setCampaignId] = useState('');
  const [file, setFile] = useState(null);
  const [dragOver, setDragOver] = useState(false);
  const [localError, setLocalError] = useState(null);

  const options = useCases ?? [];
  const allAccepts = [...new Set(options.flatMap((u) => normalizeAccepts(u.accepts)))];
  const selected = folderMode
    ? options.find((u) => u.use_case_id === campaignId) ?? null
    : useCaseForFile(file, options);

  function pickFile(next) {
    setLocalError(null);
    if (!next) return;
    if (!useCaseForFile(next, options)) {
      setFile(null);
      setLocalError(
        new ApiError(
          'FILE_TYPE_NOT_ALLOWED',
          allAccepts.length ? `Accepted file types: ${allAccepts.join(', ')}.` : 'No use case accepts this file.'
        )
      );
      return;
    }
    setFile(next);
  }

  function handleDrop(event) {
    event.preventDefault();
    setDragOver(false);
    if (disabled || !useCases) return;
    pickFile(event.dataTransfer.files?.[0] ?? null);
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setLocalError(null);
    if (!selected) return;
    await onRun(selected, folderMode ? null : file);
  }

  const dropDisabled = disabled || !useCases;

  return (
    <section className={`panel upload-box${collapsed ? ' collapsed' : ''}`} aria-labelledby="upload-title">
      <div className="section-head">
        <h2 id="upload-title">{folderMode ? 'Campaign folder' : 'Upload'}</h2>
        <CollapseButton collapsed={collapsed} onToggle={onToggle} />
      </div>
      {!collapsed && (
        <>
          {loadError && <ErrorAlert error={loadError} title="Could not load the upload options" />}
          <form className="upload-form upload-form-inline" onSubmit={handleSubmit}>
            {folderMode ? (
              <>
                <div className="field field-grow">
                  <label htmlFor={ids.campaign} className="sr-only">
                    Campaign
                  </label>
                  <select
                    id={ids.campaign}
                    value={campaignId}
                    disabled={disabled || !useCases}
                    onChange={(e) => setCampaignId(e.target.value)}
                  >
                    <option value="">{useCases ? 'Choose a campaign' : 'Loading...'}</option>
                    {options.map((u) => (
                      <option key={u.use_case_id} value={u.use_case_id}>
                        {u.label}
                      </option>
                    ))}
                  </select>
                </div>
              </>
            ) : (
              <div
                className={`dropzone${dragOver ? ' drag-over' : ''}${dropDisabled ? ' disabled' : ''}`}
                role="button"
                tabIndex={dropDisabled ? -1 : 0}
                aria-labelledby={ids.file}
                onClick={() => !dropDisabled && inputRef.current?.click()}
                onKeyDown={(e) => {
                  if (!dropDisabled && (e.key === 'Enter' || e.key === ' ')) {
                    e.preventDefault();
                    inputRef.current?.click();
                  }
                }}
                onDragOver={(e) => {
                  e.preventDefault();
                  if (!dropDisabled) setDragOver(true);
                }}
                onDragLeave={() => setDragOver(false)}
                onDrop={handleDrop}
              >
                <input
                  ref={inputRef}
                  type="file"
                  hidden
                  accept={allAccepts.join(',')}
                  disabled={dropDisabled}
                  onChange={(e) => {
                    pickFile(e.target.files?.[0] ?? null);
                    e.target.value = '';
                  }}
                />
                {file ? (
                  <span id={ids.file} className="dropzone-file">
                    <strong>{file.name}</strong>
                    <span className="muted small">{formatSize(file.size)} · click to change</span>
                  </span>
                ) : (
                  <span id={ids.file} className="dropzone-empty">
                    <strong>Drop a file here</strong> or click to browse
                    {allAccepts.length > 0 && <span className="muted small">{allAccepts.join(', ')}</span>}
                  </span>
                )}
              </div>
            )}
            <button type="submit" className="btn btn-primary" disabled={disabled || !selected}>
              {folderMode ? 'Select folder and run' : 'Upload and run'}
            </button>
          </form>
          {folderMode && (
            <p className="hint">
              The server reads the brief and CSV files of the campaign folder; nothing is uploaded. Files with personal
              data are left out and listed in the run.
            </p>
          )}
          {starting && (
            <p className="status-line" role="status">
              {folderMode ? 'Selecting the campaign folder and starting the run...' : 'Uploading the file and starting the run...'}
            </p>
          )}
          {!starting && disabled && <p className="hint">A run is active. You can start another when it finishes.</p>}
          <ErrorAlert error={localError || error} />
        </>
      )}
    </section>
  );
}
