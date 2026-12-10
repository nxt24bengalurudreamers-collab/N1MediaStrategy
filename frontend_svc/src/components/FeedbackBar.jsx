import { useId, useState } from 'react';
import { api } from '../api/client.js';
import { ErrorAlert } from './Alert.jsx';

const RATINGS = [1, 2, 3, 4, 5];

// Shown after approval. Rating is required, comment is optional.
export default function FeedbackBar({ runId }) {
  const [rating, setRating] = useState(null);
  const [comment, setComment] = useState('');
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState(null);
  const groupName = `rating-${useId()}`;

  async function handleSubmit(event) {
    event.preventDefault();
    if (!rating || busy) return;
    setBusy(true);
    setError(null);
    try {
      await api.sendFeedback({ run_id: runId, rating, comment: comment.trim() || undefined });
      setDone(true);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  if (done) {
    return (
      <section className="feedback">
        <p className="status-line" role="status">
          Thank you. Your feedback is saved.
        </p>
      </section>
    );
  }

  return (
    <form className="feedback" onSubmit={handleSubmit}>
      <h3>Rate this plan</h3>
      <fieldset className="rating" disabled={busy}>
        <legend>Rating (1 = poor, 5 = excellent)</legend>
        {RATINGS.map((n) => (
          <label key={n} className="rating-option">
            <input
              type="radio"
              name={groupName}
              value={n}
              checked={rating === n}
              onChange={() => setRating(n)}
            />
            <span>{n}</span>
          </label>
        ))}
      </fieldset>
      <div className="field">
        <label htmlFor={`${groupName}-comment`}>Comment (optional)</label>
        <textarea
          id={`${groupName}-comment`}
          rows={2}
          value={comment}
          disabled={busy}
          onChange={(e) => setComment(e.target.value)}
        />
      </div>
      <ErrorAlert error={error} />
      <div>
        <button type="submit" className="btn btn-secondary" disabled={!rating || busy}>
          Send feedback
        </button>
      </div>
    </form>
  );
}
