import { useEffect, useMemo, useState } from 'react';
import { api } from '../api/client.js';
import { formatNumber, humanize } from '../format.js';
import { AdminSection, BarList, EmptyState, KpiTile, Pill, ShortId, countBy, relativeTime, shortTime } from './AdminKit.jsx';
import { ErrorAlert } from './Alert.jsx';

// Audit actions grouped into families so the timeline reads at a glance.
const FAMILY = {
  login: 'access',
  logout: 'access',
  upload_stored: 'data',
  campaign_folder_selected: 'data',
  optimization_context_loaded: 'data',
  run_started: 'ai',
  plan_generated: 'ai',
  plan_regenerated: 'ai',
  run_needs_review: 'ai',
  chat_turn: 'ai',
  plan_approved: 'approval',
  export_created: 'export',
  export_downloaded: 'export',
  memory_row_added: 'memory',
  feedback_recorded: 'feedback',
};
const FAMILY_LABEL = {
  access: 'Access',
  data: 'Data in',
  ai: 'AI run',
  approval: 'Approval',
  export: 'Export',
  memory: 'Memory',
  feedback: 'Feedback',
  other: 'Other',
};
const FAMILY_TONE = { access: 'neutral', data: 'brand', ai: 'purple', approval: 'ok', export: 'teal', memory: 'warn', feedback: 'pink', other: 'neutral' };
const PII_TONE = { clean: 'ok', files_excluded: 'warn', masked: 'warn', blocked: 'bad', flagged: 'bad' };

function familyOf(action) {
  return FAMILY[action] ?? 'other';
}

function detailText(detail) {
  if (!detail || typeof detail !== 'object') return '';
  return Object.entries(detail)
    .slice(0, 3)
    .map(([k, v]) => `${humanize(k)}: ${typeof v === 'object' ? JSON.stringify(v) : v}`)
    .join(' · ');
}

// pii_findings is either a list or { file: [{ column, kind, count }] }.
function piiSummary(findings) {
  if (!findings) return [];
  if (Array.isArray(findings)) return findings.map((f) => (typeof f === 'string' ? f : `${f.column ?? ''} ${f.kind ?? ''} ×${f.count ?? 1}`));
  return Object.entries(findings).flatMap(([file, list]) =>
    (list ?? []).map((f) => `${file}: ${f.column} (${f.kind} ×${f.count})`),
  );
}

function bytes(n) {
  if (!Number.isFinite(n)) return '—';
  if (n >= 1e6) return `${formatNumber(n / 1e6, 1)} MB`;
  if (n >= 1e3) return `${formatNumber(n / 1e3, 0)} KB`;
  return `${n} B`;
}

export default function AdminGovernance() {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [family, setFamily] = useState('all');

  useEffect(() => {
    let cancelled = false;
    api
      .adminGovernance(200)
      .then((d) => {
        if (!cancelled) setData(d);
      })
      .catch((err) => {
        if (!cancelled) setError(err);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const view = useMemo(() => {
    const events = data?.audit_events ?? [];
    const uploads = data?.uploads ?? [];
    const approvals = data?.approvals ?? [];
    const fam = {};
    events.forEach((e) => {
      const f = familyOf(e.action);
      fam[f] = (fam[f] ?? 0) + 1;
    });
    const actors = new Set(events.map((e) => e.actor_user_id).filter(Boolean));
    const piiFlagged = uploads.filter((u) => u.pii_status && u.pii_status !== 'clean').length;
    return { events, uploads, approvals, fam, actors: actors.size, piiFlagged, actions: countBy(events, 'action') };
  }, [data]);

  if (error) return <ErrorAlert error={error} title="Could not load governance records" />;
  if (!data) return <p className="adm-loading">Loading governance records…</p>;

  const { events, uploads, approvals } = view;
  const shown = events.filter((e) => family === 'all' || familyOf(e.action) === family);

  return (
    <div className="adm-stack">
      <div className="adm-hero">
        <div>
          <h2>Governance and guardrails</h2>
          <p>Audit trail, PII scan results and human approvals. Every AI plan reaches a client only after a recorded approval.</p>
        </div>
        <div className="adm-hero-badges">
          <Pill tone="ok">Human approval required</Pill>
          <Pill tone="ok">PII scanned on upload</Pill>
          <Pill tone="ok">Plan hash recorded</Pill>
        </div>
      </div>

      <div className="adm-kpis">
        <KpiTile icon="☰" label="Audit events" value={formatNumber(events.length)} sub={`${formatNumber(view.actors)} distinct users`} />
        <KpiTile icon="⇪" label="Uploads scanned" value={formatNumber(uploads.length)} sub="files and campaign folders" />
        <KpiTile
          icon="⚑"
          label="PII findings"
          value={formatNumber(view.piiFlagged)}
          sub={view.piiFlagged ? 'uploads with excluded or masked data' : 'all uploads clean'}
          tone={view.piiFlagged ? 'warn' : 'ok'}
        />
        <KpiTile icon="✔" label="Approvals" value={formatNumber(approvals.length)} sub="with plan SHA-256" tone="ok" />
      </div>

      <div className="adm-grid-2">
        <AdminSection title="Activity by type" hint="Audit events grouped by family.">
          <BarList
            items={Object.entries(view.fam)
              .map(([k, v]) => ({ label: FAMILY_LABEL[k], value: v, tone: FAMILY_TONE[k] }))
              .sort((a, b) => b.value - a.value)}
          />
        </AdminSection>
        <AdminSection title="Top actions">
          <BarList
            items={Object.entries(view.actions)
              .map(([k, v]) => ({ label: humanize(k), value: v, tone: FAMILY_TONE[familyOf(k)] }))
              .sort((a, b) => b.value - a.value)
              .slice(0, 8)}
          />
        </AdminSection>
      </div>

      <AdminSection
        title="Audit trail"
        hint={`${formatNumber(shown.length)} of ${formatNumber(events.length)} latest events`}
        right={
          <div className="adm-filters" role="group" aria-label="Filter audit events">
            {['all', ...Object.keys(view.fam)].map((f) => (
              <button key={f} type="button" className={`adm-chip${family === f ? ' on' : ''}`} onClick={() => setFamily(f)}>
                {f === 'all' ? 'All' : FAMILY_LABEL[f]}
              </button>
            ))}
          </div>
        }
      >
        {shown.length ? (
          <ol className="adm-timeline">
            {shown.slice(0, 60).map((e) => {
              const f = familyOf(e.action);
              return (
                <li key={e.event_id} className={`adm-tl adm-tl-${FAMILY_TONE[f]}`}>
                  <span className="adm-tl-dot" aria-hidden="true" />
                  <div className="adm-tl-body">
                    <div className="adm-tl-head">
                      <strong>{humanize(e.action)}</strong>
                      <Pill tone={FAMILY_TONE[f]}>{FAMILY_LABEL[f]}</Pill>
                      <span className="adm-tl-time" title={shortTime(e.created_at)}>
                        {relativeTime(e.created_at)}
                      </span>
                    </div>
                    <div className="adm-tl-meta">
                      {humanize(e.entity_type ?? '')} <ShortId value={e.entity_id} size={14} /> · by <ShortId value={e.actor_user_id} /> · request{' '}
                      <ShortId value={e.request_id} />
                      {detailText(e.detail) && <span className="adm-tl-detail"> · {detailText(e.detail)}</span>}
                    </div>
                  </div>
                </li>
              );
            })}
          </ol>
        ) : (
          <EmptyState tone="info" title="No events for this filter" />
        )}
        {shown.length > 60 && <p className="adm-hint">Showing the latest 60.</p>}
      </AdminSection>

      <div className="adm-grid-2">
        <AdminSection title="Uploads and PII scan" hint="Files are scanned before any model call; flagged columns are excluded or masked.">
          {uploads.length ? (
            <ul className="adm-cards">
              {uploads.slice(0, 20).map((u) => {
                const pii = piiSummary(u.pii_findings);
                return (
                  <li key={u.upload_id} className="adm-card">
                    <div className="adm-card-head">
                      <strong title={u.filename}>{u.filename}</strong>
                      <Pill tone={PII_TONE[u.pii_status] ?? 'neutral'}>{humanize(u.pii_status ?? 'unknown')}</Pill>
                    </div>
                    <div className="adm-card-meta">
                      {humanize(u.use_case_id ?? '')} · {bytes(u.size_bytes)} · {relativeTime(u.created_at)}
                    </div>
                    {pii.length > 0 && (
                      <ul className="adm-pii">
                        {pii.slice(0, 3).map((p) => (
                          <li key={p}>⚑ {p}</li>
                        ))}
                      </ul>
                    )}
                    <div className="adm-card-foot">
                      sha256 <ShortId value={u.sha256} size={16} />
                    </div>
                  </li>
                );
              })}
            </ul>
          ) : (
            <EmptyState tone="info" title="No uploads yet" />
          )}
        </AdminSection>

        <AdminSection title="Human approvals" hint="Each approval stores who approved, the plan version and the plan's SHA-256.">
          {approvals.length ? (
            <ul className="adm-cards">
              {approvals.map((a) => (
                <li key={a.approval_id} className="adm-card adm-card-ok">
                  <div className="adm-card-head">
                    <strong>
                      Run <ShortId value={a.run_id} size={16} />
                    </strong>
                    <Pill tone="ok">v{a.plan_version} approved</Pill>
                  </div>
                  <div className="adm-card-meta">
                    by <ShortId value={a.approved_by} /> · {shortTime(a.approved_at)}
                  </div>
                  <div className="adm-card-foot">
                    plan sha256 <ShortId value={a.plan_sha256} size={16} />
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <EmptyState tone="info" title="No approvals yet" />
          )}
        </AdminSection>
      </div>
    </div>
  );
}
