import { useState } from 'react';
import { formatCell, formatNumber, formatPercent } from '../format.js';
import { LayerBadge, StatusBadge } from './Badge.jsx';
import DataTable, { numCol, textCol } from './DataTable.jsx';
import Stat from './Stat.jsx';

// Optimization v1 output in major blocks (doc/data/optimization_v1_pipeline.md section 11):
// 1 Analysis to date, 2 Verdict, 3 Reasoning, 4 New assignment matrix, then dimension KPIs and memory used.

const money = (v) => formatNumber(v, 0);
const ratio = (v) => (typeof v === 'number' ? formatNumber(v, 4) : '—');
const pctOf = (v) => (typeof v === 'number' ? formatPercent(v * 100) : '—');
const signed = (v) => (typeof v === 'number' ? `${v > 0 ? '+' : ''}${formatNumber(v, 1)}%` : '—');

const IO_COLUMNS = [
  textCol('name', 'Insertion order', ['name']),
  textCol('stage', 'Stage', ['stage']),
  numCol('budget', 'Budget', ['budget'], money),
  numCol('spend', 'Spend to date', ['spend_to_date'], money),
  numCol('expected', 'Expected', ['expected_spend_to_date'], money),
  numCol('pacing', 'Pacing', ['pacing_pct'], formatPercent),
  { id: 'status', header: 'Pace', keys: ['pace_status'], render: (r) => <StatusBadge status={r.pace_status} /> },
  numCol('remaining', 'Remaining', ['remaining_budget'], money),
];

const STAGE_COLUMNS = [
  textCol('stage', 'Funnel stage', ['stage']),
  numCol('sb', 'Share of budget', ['share_of_budget_pct'], formatPercent),
  numCol('ss', 'Share of spend', ['share_of_spend_pct'], formatPercent),
  numCol('pacing', 'Pacing', ['pacing_pct'], formatPercent),
  numCol('remaining', 'Remaining', ['remaining_budget'], money),
];

const LI_COLUMNS = [
  textCol('name', 'Line item', ['name']),
  textCol('type', 'Type', ['type']),
  numCol('spend', 'Spend', ['spend_to_date'], money),
  numCol('pacing', 'Pacing', ['pacing_pct'], formatPercent),
  { id: 'kpi', header: 'KPI', keys: ['kpi'], render: (r) => r.kpi?.name },
  { id: 'target', header: 'Target', num: true, keys: ['kpi'], render: (r) => ratio(r.kpi?.target) },
  { id: 'actual', header: 'Actual', num: true, keys: ['kpi'], render: (r) => ratio(r.kpi?.actual_to_date) },
  { id: 'index', header: 'Index', num: true, keys: ['kpi'], render: (r) => formatNumber(r.kpi?.index_to_date, 3) },
  { id: 'trail', header: 'Index (trailing)', num: true, keys: ['kpi'], render: (r) => formatNumber(r.kpi?.index_trailing, 3) },
  { id: 'kstatus', header: 'KPI', keys: ['kpi'], render: (r) => <StatusBadge status={r.kpi?.status} /> },
  {
    id: 'view',
    header: 'Viewability',
    keys: ['viewability_guardrail'],
    render: (r) =>
      r.viewability_guardrail ? (
        <>
          {pctOf(r.viewability_guardrail.observed)} <StatusBadge status={r.viewability_guardrail.status} />
        </>
      ) : (
        '—'
      ),
  },
];

const NEW_LI_COLUMNS = [
  textCol('name', 'Line item', ['name']),
  numCol('orig', 'Original budget', ['original_budget'], money),
  numCol('spend', 'Spent', ['spend_to_date'], money),
  numCol('base', 'Baseline remaining', ['baseline_remaining'], money),
  numCol('new', 'New remaining', ['new_remaining'], money),
  numCol('chg', 'Change', ['change_pct'], signed),
  numCol('total', 'New flight budget', ['new_total_budget'], money),
  {
    id: 'settings',
    header: 'Settings changes',
    keys: ['settings_changes'],
    render: (r) => (r.settings_changes?.length ? r.settings_changes.join('; ') : '—'),
  },
  textCol('reason', 'Reason', ['reason']),
];

const SPLIT_COLUMNS = [
  textCol('stage', 'Funnel stage', ['stage']),
  numCol('b', 'Baseline share', ['baseline_share_pct'], formatPercent),
  numCol('n', 'New share', ['new_share_pct'], formatPercent),
  numCol('bm', 'Baseline remaining', ['baseline_remaining'], money),
  numCol('nm', 'New remaining', ['new_remaining'], money),
];

const MEMORY_COLUMNS = [
  textCol('id', 'Memory id', ['memory_id']),
  textCol('cited', 'Cited', ['cited']),
  textCol('brand', 'Brand', ['brand_name']),
  textCol('sub', 'Subdomain', ['subdomain']),
  textCol('cp', 'Checkpoint', ['checkpoint_label']),
  textCol('verdict', 'Verdict', ['verdict_level']),
  textCol('situation', 'Situation', ['situation']),
  textCol('action', 'Action taken', ['action_taken']),
];

const PIVOT_KPIS = ['spend', 'impressions', 'ctr', 'cpm', 'viewability', 'vcr', 'cpcv', 'vcpm', 'conversions', 'cpa'];
const PIVOT_FORMAT = {
  spend: money,
  impressions: money,
  conversions: money,
  ctr: pctOf,
  viewability: pctOf,
  vcr: pctOf,
  cpm: (v) => formatNumber(v, 2),
  vcpm: (v) => formatNumber(v, 2),
  cpcv: ratio,
  cpa: (v) => formatNumber(v, 2),
};

function Block({ n, title, layer, children }) {
  return (
    <section className="plan-section opt-block" aria-label={title}>
      <h3>
        <span className="opt-block-n">{n}</span> {title} {layer && <LayerBadge layer={layer} />}
      </h3>
      {children}
    </section>
  );
}

function AnalysisBlock({ plan }) {
  const an = plan.analysis_to_date;
  const c = an.campaign;
  const s = plan.analysis_summary;
  return (
    <Block n="1" title="Analysis to date" layer="analysed">
      <dl className="summary-grid">
        <Stat label="Checkpoint" layer="observed" value={`Day ${an.as_of.days_elapsed} of ${an.as_of.flight_days}`} />
        <Stat label={`Spent (${c.currency})`} layer="observed" value={money(c.spend_to_date)} />
        <Stat label="Remaining" layer="analysed" value={money(c.remaining_budget)} />
        <Stat label="Pacing" layer="analysed" value={formatPercent(c.pacing_pct)} />
        <Stat label="Daily: trailing vs required" layer="analysed"
          value={`${money(c.trailing_avg_daily_spend)} / ${money(c.required_daily_spend)}`} />
        <Stat label="Days left" layer="observed" value={an.as_of.days_remaining} />
      </dl>
      <ul className="plain-list opt-narrative">
        {s.summary_lines.map((line, i) => (
          <li key={i}>{line}</li>
        ))}
      </ul>
      <div className="opt-two">
        <div>
          <h4 className="opt-good">Working well</h4>
          <ul className="plain-list">
            {s.working_well.length ? s.working_well.map((w, i) => (
              <li key={i}><strong>{w.item}</strong>: {w.evidence}</li>
            )) : <li className="muted">Nothing listed.</li>}
          </ul>
        </div>
        <div>
          <h4 className="opt-bad">Not working</h4>
          <ul className="plain-list">
            {s.not_working.length ? s.not_working.map((w, i) => (
              <li key={i}><strong>{w.item}</strong>: {w.evidence}</li>
            )) : <li className="muted">Nothing listed.</li>}
          </ul>
        </div>
      </div>
      <details className="opt-details">
        <summary>Insertion orders, funnel stages and line items (computed by code)</summary>
        <DataTable columns={IO_COLUMNS} rows={an.insertion_orders} />
        <DataTable columns={STAGE_COLUMNS} rows={an.stages} />
        <DataTable columns={LI_COLUMNS} rows={an.line_items} />
      </details>
    </Block>
  );
}

function VerdictBlock({ verdict }) {
  return (
    <Block n="2" title="Is a strategy change necessary?" layer="proposed">
      <div className={`verdict verdict-${verdict.level}`}>
        <span className="verdict-label">{verdict.label}</span>
        <span className="verdict-headline">{verdict.headline}</span>
      </div>
      <p className="small muted">
        Code signal: {verdict.code_signal.replace(/_/g, ' ')}
        {verdict.agrees_with_code ? ' (agrees with the model)' : ' (differs from the model: read the reasoning)'}
      </p>
    </Block>
  );
}

function ReasoningBlock({ reasoning }) {
  return (
    <Block n="3" title="Reasoning (data, playbook and memory)" layer="justified">
      <ol className="opt-reasoning">
        {reasoning.lines.map((line, i) => (
          <li key={i}>{line}</li>
        ))}
      </ol>
      <dl className="kv">
        <div className="kv-row"><dt>Playbook</dt><dd>{reasoning.playbook_refs.join(' | ') || '—'}</dd></div>
        <div className="kv-row"><dt>Memory</dt><dd>{reasoning.memory_refs.join(', ') || '—'}</dd></div>
        <div className="kv-row"><dt>Confidence</dt><dd>{reasoning.confidence}</dd></div>
        <div className="kv-row"><dt>Assumptions</dt><dd>{reasoning.assumptions.join(' | ') || '—'}</dd></div>
        <div className="kv-row"><dt>Risks</dt><dd>{reasoning.risks.join(' | ') || '—'}</dd></div>
        <div className="kv-row"><dt>Would change the answer</dt><dd>{reasoning.what_would_change.join(' | ') || '—'}</dd></div>
      </dl>
    </Block>
  );
}

function MatrixBlock({ proposal, currency }) {
  return (
    <Block n="4" title={`New assignment matrix (remaining ${money(proposal.remaining_budget)} ${currency}, ${proposal.days_remaining} days)`} layer="proposed">
      {proposal.insertion_orders.map((io) => (
        <article key={io.io_id} className="io-block">
          <h4>
            {io.name} <span className="muted small">({io.stage})</span>
          </h4>
          <p className="small">
            Remaining {money(io.baseline_remaining)} → {money(io.new_remaining)} ({signed(io.change_pct)}); new flight
            budget {money(io.new_total_budget)} of original {money(io.original_budget)}
          </p>
          <DataTable columns={NEW_LI_COLUMNS} rows={io.line_items} />
        </article>
      ))}
      <h4>Funnel stage split of the remaining budget</h4>
      <DataTable columns={SPLIT_COLUMNS} rows={proposal.stage_split} />
      {proposal.dimension_actions.length > 0 && (
        <>
          <h4>Dimension actions</h4>
          <DataTable
            columns={[textCol('d', 'Dimension', ['dimension']), textCol('v', 'Value', ['value']),
              textCol('c', 'Change', ['change']), textCol('e', 'Evidence', ['evidence'])]}
            rows={proposal.dimension_actions}
          />
        </>
      )}
    </Block>
  );
}

function PivotBlock({ pivots }) {
  const names = Object.keys(pivots ?? {});
  const [active, setActive] = useState(names[0]);
  if (!names.length) return null;
  const pivot = pivots[active] ?? pivots[names[0]];
  const kpis = PIVOT_KPIS.filter((k) => pivot.kpis.includes(k));
  const columns = [
    textCol('value', active, ['value']),
    numCol('share', 'Share of spend', ['share_of_spend'], pctOf),
    ...kpis.map((k) => numCol(k, k.toUpperCase(), [k], PIVOT_FORMAT[k] ?? formatCell)),
  ];
  return (
    <Block n="5" title="Pivot KPIs by dimension (no cross-dimension merge)" layer="observed">
      <div className="tabs-inline" role="tablist">
        {names.map((n) => (
          <button key={n} type="button" role="tab" aria-selected={n === active}
            className={n === active ? 'tab-inline active' : 'tab-inline'} onClick={() => setActive(n)}>
            {n}
          </button>
        ))}
      </div>
      <DataTable columns={columns} rows={[...pivot.rows, { value: 'TOTAL', share_of_spend: 1, ...pivot.total }]} />
      <p className="small muted">Grouped by {pivot.group_by.join(', ')} from {pivot.file_name}.</p>
    </Block>
  );
}

function MemoryBlock({ memory, cited }) {
  const rows = (memory?.rows ?? []).map((r) => ({ ...r, cited: cited.includes(r.memory_id) ? 'yes' : '' }));
  return (
    <Block n="6" title={`Historical memory used (${memory?.basis ?? ''})`} layer="observed">
      <DataTable columns={MEMORY_COLUMNS} rows={rows} empty="No memory rows matched this domain." />
    </Block>
  );
}

export default function OptimizationOutput({ plan }) {
  if (plan.schema_version !== 'optimization.v1') {
    return <p className="muted">This plan was made by an earlier optimization version and cannot be shown here.</p>;
  }
  return (
    <>
      <AnalysisBlock plan={plan} />
      <VerdictBlock verdict={plan.verdict} />
      <ReasoningBlock reasoning={plan.reasoning} />
      <MatrixBlock proposal={plan.proposal} currency={plan.campaign.currency} />
      <PivotBlock pivots={plan.dimension_pivots} />
      <MemoryBlock memory={plan.memory_used} cited={plan.reasoning.memory_refs} />
    </>
  );
}
