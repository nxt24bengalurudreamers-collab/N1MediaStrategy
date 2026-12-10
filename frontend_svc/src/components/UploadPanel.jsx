import { useId, useState } from 'react';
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

// Strategy: choose a use case, upload a brief file, run.
// Optimization (folderMode): choose a campaign, select its folder on the server, run. No file is uploaded.
export default function UploadPanel({ useCases, loadError, starting, disabled, error, onRun, folderMode = false }) {
  const ids = { useCase: useId(), file: useId() };
  const [useCaseId, setUseCaseId] = useState('');
  const [file, setFile] = useState(null);
  const [localError, setLocalError] = useState(null);

  const selected = useCases?.find((u) => u.use_case_id === useCaseId) ?? null;
  const accepts = normalizeAccepts(selected?.accepts);
  const options = useCases ?? [];

  async function handleSubmit(event) {
    event.preventDefault();
    setLocalError(null);
    if (!selected) return;
    if (folderMode) {
      await onRun(selected, null);
      return;
    }
    if (!file) return;
    if (!isAccepted(file.name, accepts)) {
      setLocalError(new ApiError('FILE_TYPE_NOT_ALLOWED', `This use case accepts ${accepts.join(', ')} files.`));
      return;
    }
    await onRun(selected, file);
  }

  let useCasePlaceholder = 'Loading use cases...';
  if (useCases) {
    useCasePlaceholder = options.length > 0 ? 'Choose a use case' : 'No use cases for this environment';
  }

  return (
    <section className="panel upload-box" aria-labelledby="upload-title">
      <h2 id="upload-title">{folderMode ? 'Campaign folder' : 'Upload'}</h2>
      {loadError && <ErrorAlert error={loadError} title="Could not load use cases" />}
      <form className="upload-form" onSubmit={handleSubmit}>
        <div className="field">
          <label htmlFor={ids.useCase}>{folderMode ? 'Campaign' : 'Use case'}</label>
          <select
            id={ids.useCase}
            value={useCaseId}
            disabled={disabled || !useCases}
            onChange={(e) => setUseCaseId(e.target.value)}
          >
            <option value="">{useCasePlaceholder}</option>
            {options.map((u) => (
              <option key={u.use_case_id} value={u.use_case_id}>
                {u.label}
              </option>
            ))}
          </select>
        </div>
        {folderMode ? (
          <p className="hint">
            The campaign folder holds the media brief and every CSV file. The server reads them; nothing is uploaded.
            Files with personal data are left out and listed in the run.
          </p>
        ) : (
          <div className="field">
            <label htmlFor={ids.file}>File</label>
            <input
              id={ids.file}
              type="file"
              accept={accepts.join(',')}
              disabled={disabled || !selected}
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
            <span className="hint">{selected ? `Accepted: ${accepts.join(', ')}` : 'Choose a use case first.'}</span>
          </div>
        )}
        <button
          type="submit"
          className="btn"
          disabled={disabled || !selected || (!folderMode && !file)}
        >
          {folderMode ? 'Select folder and run' : 'Upload and run'}
        </button>
      </form>
      {starting && (
        <p className="status-line" role="status">
          {folderMode ? 'Selecting the campaign folder and starting the run...' : 'Uploading the file and starting the run...'}
        </p>
      )}
      {!starting && disabled && <p className="hint">A run is active. You can start another when it finishes.</p>}
      <ErrorAlert error={localError || error} />
    </section>
  );
}