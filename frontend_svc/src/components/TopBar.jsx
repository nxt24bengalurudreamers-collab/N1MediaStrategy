import { useEffect, useRef, useState } from 'react';

const ROLE_LABELS = { admin: 'Admin', end_user: 'Planner' };

// Up to two initials from a user name such as "nike.planner" or "Asha Rao".
export function initials(username) {
  const parts = String(username ?? '')
    .split(/[\s._-]+/)
    .filter(Boolean);
  if (parts.length === 0) return '?';
  const letters = parts.length === 1 ? parts[0].slice(0, 2) : parts[0][0] + parts[1][0];
  return letters.toUpperCase();
}

// Avatar button with the profile menu: who is signed in, the role and environment, and log out.
function UserMenu({ user, envName, onLogout }) {
  const [open, setOpen] = useState(false);
  const ref = useRef(null);

  useEffect(() => {
    if (!open) return undefined;
    const close = (event) => {
      if (event.type === 'keydown' ? event.key === 'Escape' : !ref.current?.contains(event.target)) setOpen(false);
    };
    document.addEventListener('mousedown', close);
    document.addEventListener('keydown', close);
    return () => {
      document.removeEventListener('mousedown', close);
      document.removeEventListener('keydown', close);
    };
  }, [open]);

  const role = ROLE_LABELS[user.role] ?? user.role;
  return (
    <div className="user-menu" ref={ref}>
      <button
        type="button"
        className="avatar"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={`Account menu for ${user.username}`}
        title={user.username}
        onClick={() => setOpen((o) => !o)}
      >
        {initials(user.username)}
      </button>
      {open && (
        <div className="menu" role="menu">
          <div className="menu-profile">
            <span className="avatar avatar-lg" aria-hidden="true">
              {initials(user.username)}
            </span>
            <span className="menu-identity">
              <strong>{user.username}</strong>
              <span className="menu-meta">
                {role}
                {envName ? ` · ${envName}` : ''}
              </span>
            </span>
          </div>
          <dl className="menu-facts">
            <div>
              <dt>Role</dt>
              <dd>{role}</dd>
            </div>
            <div>
              <dt>Environment</dt>
              <dd>{envName || '—'}</dd>
            </div>
          </dl>
          <button type="button" role="menuitem" className="menu-item menu-item-danger" onClick={onLogout}>
            Log out
          </button>
        </div>
      )}
    </div>
  );
}

// Top bar: product name, section tabs, environment and the account menu, all in one row.
export default function TopBar({
  user,
  environments,
  activeEnvId,
  envBusy,
  onSwitchEnvironment,
  onLogout,
  tabs,
  activeTab,
  onSelectTab,
}) {
  const isAdmin = user.role === 'admin';
  const current = environments.find((env) => env.environment_id === activeEnvId);
  const envName = current?.display_name ?? activeEnvId ?? '';

  return (
    <header className="topbar">
      <div className="product">
        <span className="product-mark" aria-hidden="true" />
        <span className="product-name">Media Strategy &amp; Optimization</span>
      </div>
      <nav className="topnav" role="tablist" aria-label="Sections">
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            id={`tab-${t.id}`}
            aria-selected={activeTab === t.id}
            aria-controls={`panel-${t.id}`}
            className="topnav-tab"
            onClick={() => onSelectTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </nav>
      <div className="topbar-right">
        <label className="env-chip">
          <span className="env-dot" aria-hidden="true" />
          <span className="sr-only">Active environment</span>
          {isAdmin ? (
            <select value={activeEnvId ?? ''} disabled={envBusy} onChange={(e) => onSwitchEnvironment(e.target.value)}>
              {environments.map((env) => (
                <option key={env.environment_id} value={env.environment_id}>
                  {env.display_name}
                </option>
              ))}
            </select>
          ) : (
            <span className="env-name">{envName}</span>
          )}
        </label>
        <UserMenu user={user} envName={envName} onLogout={onLogout} />
      </div>
    </header>
  );
}
