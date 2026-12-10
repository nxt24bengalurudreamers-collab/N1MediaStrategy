import { ApiError } from '../api/client.js';

const CONFLICT_NOTES = {
  STATE_CONFLICT: 'The run is not in a state that allows this action. Wait for the run to finish, then try again.',
  STALE_PLAN_VERSION: 'A newer plan version exists. Review the latest version before approving.',
};

function columnNames(columns) {
  return columns
    .map((c) => (typeof c === 'string' ? c : c?.name ?? JSON.stringify(c)))
    .join(', ');
}

// Shows the error envelope code and message. Raw stack traces are never shown.
export function ErrorAlert({ error, title }) {
  if (!error) return null;
  const err = error instanceof ApiError ? error : new ApiError('UNEXPECTED', 'Unexpected error. Try again.');
  const columns = err.details?.columns;
  const note = CONFLICT_NOTES[err.code];
  return (
    <div className="alert alert-error" role="alert">
      <p>
        {title && <strong>{title}: </strong>}
        {err.message} <code className="code">{err.code}</code>
      </p>
      {Array.isArray(columns) && columns.length > 0 && (
        <p className="small">Columns: {columnNames(columns)}</p>
      )}
      {note && <p className="small">{note}</p>}
    </div>
  );
}
