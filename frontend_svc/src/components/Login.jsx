import { useId, useState } from 'react';
import { api } from '../api/client.js';
import { ErrorAlert } from './Alert.jsx';

// Fields start empty. No credentials are prefilled or stored by the page.
export default function Login({ onLogin }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const ids = { user: useId(), pass: useId() };

  async function handleSubmit(event) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const data = await api.login(username.trim(), password);
      onLogin(data);
    } catch (err) {
      setError(err);
      setPassword('');
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="login-wrap">
      <form className="panel login-card" onSubmit={handleSubmit} aria-labelledby="login-title">
        <h1 id="login-title">Sign in</h1>
        <p className="muted small">Media Strategy &amp; Optimization Engine</p>
        <div className="field">
          <label htmlFor={ids.user}>Username</label>
          <input
            id={ids.user}
            name="username"
            autoComplete="username"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            disabled={busy}
            required
          />
        </div>
        <div className="field">
          <label htmlFor={ids.pass}>Password</label>
          <input
            id={ids.pass}
            name="password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            disabled={busy}
            required
          />
        </div>
        <ErrorAlert error={error} />
        <button type="submit" className="btn" disabled={busy || !username.trim() || !password}>
          {busy ? 'Signing in...' : 'Sign in'}
        </button>
      </form>
    </main>
  );
}
