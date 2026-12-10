import { useEffect, useState } from 'react';
import { api, clearToken, getToken, setUnauthorizedHandler } from './api/client.js';
import Login from './components/Login.jsx';
import TopBar from './components/TopBar.jsx';
import StrategyPage from './pages/StrategyPage.jsx';
import OptimizationPage from './pages/OptimizationPage.jsx';
import AdminPage from './pages/AdminPage.jsx';
import { ErrorAlert } from './components/Alert.jsx';

const TAB_KEY = 'mse_tab';
const WORKSPACES = [
  { id: 'strategy', label: 'Strategy' },
  { id: 'optimization', label: 'Optimization' },
];
const ADMIN_TAB = { id: 'admin', label: 'Admin' };

// The login and /me responses differ in shape. Both are accepted here.
function normalizeUser(data) {
  const u = data?.user ?? data ?? {};
  return {
    username: u.username ?? '',
    role: u.role ?? 'end_user',
    active_environment_id: data?.active_environment_id ?? u.active_environment_id ?? null,
  };
}

// Removes the token and every saved view state (run ids, tab).
function clearAppSession() {
  clearToken();
  for (let i = sessionStorage.length - 1; i >= 0; i -= 1) {
    const key = sessionStorage.key(i);
    if (key && key.startsWith('mse_')) sessionStorage.removeItem(key);
  }
}

function Banner() {
  return (
    <div className="demo-banner" role="note">
      Synthetic demo data · AI proposes only · nothing is sent to an ad platform
    </div>
  );
}

export default function App() {
  const [phase, setPhase] = useState(() => (getToken() ? 'checking' : 'anonymous'));
  const [user, setUser] = useState(null);
  const [environments, setEnvironments] = useState([]);
  const [activeEnvId, setActiveEnvId] = useState(null);
  const [savedTab, setSavedTab] = useState(() => sessionStorage.getItem(TAB_KEY) || 'strategy');
  const [envBusy, setEnvBusy] = useState(false);
  const [envError, setEnvError] = useState(null);

  const isAdmin = user?.role === 'admin';
  const tab = savedTab === 'admin' && !isAdmin ? 'strategy' : savedTab;

  useEffect(() => {
    sessionStorage.setItem(TAB_KEY, tab);
  }, [tab]);

  function endSession() {
    clearAppSession();
    setUser(null);
    setEnvironments([]);
    setActiveEnvId(null);
    setEnvError(null);
    setSavedTab('strategy');
    setPhase('anonymous');
  }

  // Any 401 on an authenticated call returns the user to the login page.
  useEffect(() => {
    setUnauthorizedHandler(endSession);
    return () => setUnauthorizedHandler(null);
  }, []);

  async function loadEnvironments() {
    try {
      const data = await api.environments();
      setEnvironments(data.items ?? []);
    } catch (err) {
      setEnvError(err);
    }
  }

  // After a page reload, check the stored token and restore the user.
  useEffect(() => {
    if (phase !== 'checking') return undefined;
    let cancelled = false;
    (async () => {
      try {
        const me = normalizeUser(await api.me());
        if (cancelled) return;
        setUser(me);
        setActiveEnvId(me.active_environment_id);
        setPhase('ready');
        loadEnvironments();
      } catch {
        if (!cancelled) endSession();
      }
    })();
    return () => {
      cancelled = true;
    };
    // Runs once per phase change. endSession and loadEnvironments only use state setters.
  }, [phase]);

  function handleLogin(data) {
    const me = normalizeUser(data);
    setUser(me);
    setActiveEnvId(me.active_environment_id);
    setSavedTab('strategy');
    setPhase('ready');
    loadEnvironments();
  }

  async function handleLogout() {
    try {
      await api.logout();
    } catch {
      // The local session is dropped below even if the server call fails.
    }
    endSession();
  }

  async function handleSwitchEnvironment(environmentId) {
    if (!environmentId || environmentId === activeEnvId) return;
    setEnvBusy(true);
    setEnvError(null);
    try {
      const res = await api.switchEnvironment(environmentId);
      setActiveEnvId(res?.active_environment_id ?? environmentId);
    } catch (err) {
      setEnvError(err);
    } finally {
      setEnvBusy(false);
    }
  }

  if (phase === 'checking') {
    return <div className="centered muted">Loading session...</div>;
  }

  if (phase === 'anonymous') {
    return (
      <div className="app-shell">
        <Banner />
        <Login onLogin={handleLogin} />
      </div>
    );
  }

  const tabs = isAdmin ? [...WORKSPACES, ADMIN_TAB] : WORKSPACES;

  return (
    <div className="app-shell">
      <TopBar
        user={user}
        environments={environments}
        activeEnvId={activeEnvId}
        envBusy={envBusy}
        onSwitchEnvironment={handleSwitchEnvironment}
        onLogout={handleLogout}
      />
      <Banner />
      {envError && (
        <div className="page-alert">
          <ErrorAlert error={envError} title="Environment" />
        </div>
      )}
      <div className="tabs" role="tablist" aria-label="Sections">
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            id={`tab-${t.id}`}
            aria-selected={tab === t.id}
            aria-controls={`panel-${t.id}`}
            className="tab"
            onClick={() => setSavedTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>
      <main className="app-main">
        {/* Both workspaces stay mounted so a running stage strip keeps polling when the tab is hidden. */}
        {WORKSPACES.map((ws) => (
          <section
            key={`${activeEnvId}:${ws.id}`}
            role="tabpanel"
            id={`panel-${ws.id}`}
            aria-labelledby={`tab-${ws.id}`}
            hidden={tab !== ws.id}
            className="tab-panel"
          >
            {ws.id === 'optimization' ? <OptimizationPage envId={activeEnvId} /> : <StrategyPage envId={activeEnvId} />}
          </section>
        ))}
        {isAdmin && tab === 'admin' && (
          <section role="tabpanel" id="panel-admin" aria-labelledby="tab-admin" className="tab-panel">
            <AdminPage key={activeEnvId} environments={environments} />
          </section>
        )}
      </main>
    </div>
  );
}
