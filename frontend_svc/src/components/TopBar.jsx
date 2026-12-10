const ROLE_LABELS = { admin: 'Admin', end_user: 'End user' };

export default function TopBar({ user, environments, activeEnvId, envBusy, onSwitchEnvironment, onLogout }) {
  const isAdmin = user.role === 'admin';
  const current = environments.find((env) => env.environment_id === activeEnvId);
  const envName = current?.display_name ?? activeEnvId ?? '';

  return (
    <header className="topbar">
      <div className="product">Media Strategy &amp; Optimization Engine</div>
      <div className="topbar-right">
        <div className="env-field">
          <span className="env-label">Environment</span>
          {isAdmin ? (
            <select
              aria-label="Active environment"
              value={activeEnvId ?? ''}
              disabled={envBusy}
              onChange={(e) => onSwitchEnvironment(e.target.value)}
            >
              {environments.map((env) => (
                <option key={env.environment_id} value={env.environment_id}>
                  {env.display_name}
                </option>
              ))}
            </select>
          ) : (
            <strong>{envName}</strong>
          )}
        </div>
        <div className="user">
          <span>{user.username}</span>
          <span className="role">{ROLE_LABELS[user.role] ?? user.role}</span>
        </div>
        <button type="button" className="btn btn-on-dark" onClick={onLogout}>
          Log out
        </button>
      </div>
    </header>
  );
}
