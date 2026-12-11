import { useEffect, useId, useState } from 'react';
import { api } from '../api/client.js';
import { ErrorAlert } from './Alert.jsx';
import FourLayers, { layersEmpty } from './FourLayers.jsx';

const SUGGESTIONS = {
  strategy: ['Why this channel split?', 'What does the memory say for this domain?', 'Move 5 points from search to social'],
  optimization: ['Why is this change necessary?', 'Which line items lose budget, and why?', 'Keep prospecting flat and re-run'],
};

export default function ChatThread({ service, runId, historyReady, enabled, blockedReason, onPlanChanged }) {
  const [items, setItems] = useState([]);
  const [draft, setDraft] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState(null);
  const inputId = useId();

  // Load the stored history once the run has finished.
  useEffect(() => {
    if (!historyReady) return undefined;
    let cancelled = false;
    api
      .getChat(service, runId)
      .then((data) => {
        if (!cancelled) setItems(data.items ?? []);
      })
      .catch((err) => {
        if (!cancelled) setError(err);
      });
    return () => {
      cancelled = true;
    };
  }, [service, runId, historyReady]);

  async function send() {
    const message = draft.trim();
    if (!enabled || sending || !message) return;
    const localId = `local-${Date.now()}`;
    setSending(true);
    setError(null);
    setDraft('');
    setItems((prev) => [...prev, { message_id: localId, role: 'user', content: message }]);
    try {
      const res = await api.sendChat(service, runId, message);
      setItems((prev) => [
        ...prev,
        {
          message_id: res.message_id,
          role: 'assistant',
          content: res.reply,
          layers: res.layers,
          plan_version: res.plan_version,
          regenerated: res.regenerated,
          warnings: res.warnings ?? [],
        },
      ]);
      if (res.regenerated) onPlanChanged();
    } catch (err) {
      setItems((prev) => prev.filter((m) => m.message_id !== localId));
      setDraft(message);
      setError(err);
    } finally {
      setSending(false);
    }
  }

  function handleKeyDown(event) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      send();
    }
  }

  return (
    <div className="chat">
      <div className="chat-log-wrap">
        {items.length === 0 && enabled && (
          <div className="chat-empty">
            <p className="chat-empty-title">Ask about the plan or request a change</p>
            <div className="chips">
              {(SUGGESTIONS[service] ?? []).map((s) => (
                <button key={s} type="button" className="chip" onClick={() => setDraft(s)}>
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}
        <ol className="chat-log" aria-live="polite" aria-label="Chat with the assistant">
          {items.map((m, index) => (
            <li key={m.message_id ?? index} className={`msg msg-${m.role}`}>
              <div className="msg-role">
                <span className={`msg-avatar msg-avatar-${m.role}`} aria-hidden="true">
                  {m.role === 'user' ? 'You' : 'AI'}
                </span>
                {m.role === 'user' ? 'You' : 'Assistant'}
              </div>
              <p className="msg-text">{m.content}</p>
              {m.regenerated && <span className="tag">New plan version v{m.plan_version}</span>}
              {m.warnings?.length > 0 && (
                <ul className="plain-list small warn-text">
                  {m.warnings.map((w, i) => (
                    <li key={i}>{typeof w === 'string' ? w : w?.message ?? ''}</li>
                  ))}
                </ul>
              )}
              {m.role === 'assistant' && !layersEmpty(m.layers) && (
                <details className="layer-block">
                  <summary>Four layers</summary>
                  <FourLayers layers={m.layers} compact />
                </details>
              )}
            </li>
          ))}
          {sending && (
            <li className="msg msg-assistant msg-thinking" role="status">
              <div className="msg-role">
                <span className="msg-avatar msg-avatar-assistant" aria-hidden="true">AI</span>
                Assistant
              </div>
              <span className="thinking">
                <span className="spinner" aria-hidden="true" /> Thinking
                <span className="dots" aria-hidden="true">
                  <span>.</span>
                  <span>.</span>
                  <span>.</span>
                </span>
              </span>
            </li>
          )}
        </ol>
      </div>
      {!enabled && blockedReason && <p className="note-box">{blockedReason}</p>}
      <ErrorAlert error={error} />
      <form
        className="composer composer-floating"
        onSubmit={(e) => {
          e.preventDefault();
          send();
        }}
      >
        <label htmlFor={inputId} className="sr-only">
          Message
        </label>
        <textarea
          id={inputId}
          rows={2}
          value={draft}
          disabled={!enabled || sending}
          placeholder={enabled ? 'Ask a question or request a change' : 'Chat is not available'}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={handleKeyDown}
        />
        <button type="submit" className="btn" disabled={!enabled || sending || !draft.trim()}>
          {sending ? <span className="spinner spinner-light" aria-label="Waiting for the reply" /> : 'Send'}
        </button>
      </form>
    </div>
  );
}
