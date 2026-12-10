import { useId, useState } from 'react';
import AdminAiOps from './AdminAiOps.jsx';
import AdminAnalytics from './AdminAnalytics.jsx';
import AdminGovernance from './AdminGovernance.jsx';
import UsersPanel from './UsersPanel.jsx';

const SUB_TABS = [
  { id: 'analytics', label: 'Analytics' },
  { id: 'ai-ops', label: 'AI Ops' },
  { id: 'governance', label: 'Governance' },
  { id: 'users', label: 'Users' },
];

const PANELS = {
  analytics: AdminAnalytics,
  'ai-ops': AdminAiOps,
  governance: AdminGovernance,
  users: UsersPanel,
};

// Admin tab. Sub-tabs are read-only views except Users (create user).
export default function AdminPanel({ environments }) {
  const [active, setActive] = useState('analytics');
  const baseId = useId();
  const Panel = PANELS[active];

  return (
    <div className="admin">
      <div className="subtabs" role="tablist" aria-label="Admin sections">
        {SUB_TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            id={`${baseId}-${t.id}`}
            aria-selected={active === t.id}
            aria-controls={`${baseId}-panel`}
            className="subtab"
            onClick={() => setActive(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>
      <div role="tabpanel" id={`${baseId}-panel`} aria-labelledby={`${baseId}-${active}`}>
        <Panel environments={environments} />
      </div>
    </div>
  );
}
