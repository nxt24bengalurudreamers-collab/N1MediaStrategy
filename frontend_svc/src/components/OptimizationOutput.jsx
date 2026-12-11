import { useState } from 'react';
import { formatCell, formatMoney, formatNumber, formatPercent } from '../format.js';
import { LayerBadge, StatusBadge } from './Badge.jsx';
import DataTable, { numCol, textCol } from './DataTable.jsx';
import Stat from './Stat.jsx';
import { Donut, TargetVsActual } from './Charts.jsx';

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

const SPLIT_COLUMNS = [
  textCol('stage', 'Funnel stage', ['stage']),
  numCol('b', 'Baseline share', ['baseline_share_pct'], formatPercent),
  numCol('n', 'New share', ['new_share_pct'], formatPercent),
  numCol('bm', 'Baseline remaining', ['baseline_remaining'], money),
  numCol('nm', 'New remaining', ['new_remaining'], money),
];

// Memory rows show the domain only: no brand, company or subdomain of other campaigns.
const MEMORY_COLUMNS = [
  textCol('domain', 'Domain', ['domain']),
  {
    id: 'cp',
    header: 'Checkpoint',
    keys: ['checkpoint_label'],
    render: (r) => (
      <>
        {formatCell(r.checkpoint_label)}
        {r.cited && <span className="tag tag-cited">cited</span>}
      </>
    ),
  },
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

function ItemList({ items }) {
  if (!items?.length) return <p className="muted small">Nothing listed.</p>;
  return (
    <ul className="plain-list">
      {items.map((w, i) => (
        <li key={i}>
          <strong>{w.item}</strong>: {w.evidence}
        </li>
      ))}
    </ul>
  );
}

// Executive summary: the verdict, where the campaign stands today, and the headline of what works and what does not.
function ExecutiveSummary({ plan }) {
  const c = plan.analysis_to_date?.campaign ?? {};
  const asOf = plan.analysis_to_date?.as_of ?? {};
  const v = plan.verdict ?? {};
  const s = plan.analysis_summary ?? {};
  const lines = plan.analysis_to_date?.line_items ?? [];
  const onTarget = lines.filter((l) => l.kpi?.status === 'good').length;
  const rated = lines.filter((l) => l.kpi?.status && l.kpi.status !== 'not_evaluated').length;
  return (
    <section className="plan-section exec-summary" aria-labelledby="exec-title">
      <h3 id="exec-title">Executive summary</h3>
      {v.headline && (
        <div className={`verdict verdict-${v.level}`}>
          <span className="verdict-label">{v.label}</span>
          <span className="verdict-headline">{v.headline}</span>
        </div>
      )}
      <dl className="summary-grid">
        <Stat label="Checkpoint" layer="observed" value={`Day ${asOf.days_elapsed ?? '—'} of ${asOf.flight_days ?? '—'}`} />
        <Stat label={`Spent (${c.currency ?? ''})`} layer="observed" value={money(c.spend_to_date)} />
        <Stat label="Remaining" layer="analysed" value={money(c.remaining_budget)} />
        <Stat label="Pacing" layer="analysed" value={formatPercent(c.pacing_pct)} />
        <Stat label="Line items on KPI target" layer="analysed" value={rated ? `${onTarget} of ${rated}` : '—'} />
        <Stat label="Confidence" layer="justified" value={plan.reasoning?.confidence ?? '—'} />
      </dl>
      {s.summary_lines?.length > 0 && <p className="exec-lede">{s.summary_lines[0]}</p>}
    </section>
  );
}

// How many line items each of the "Needs increase" and "Can decrease" lists shows (env, default 4).
const TOP_CHANGES = Math.max(1, Number(import.meta.env?.VITE_OPT_TOP_CHANGES ?? 4) || 4);

// Splits line items into those whose remaining budget goes up and those whose goes down, largest change first,
// at most `top` each. Amounts come from the plan (new_remaining minus baseline_remaining); nothing is re-allocated.
export function budgetShifts(lineItems, top = TOP_CHANGES) {
  const rows = lineItems
    .map((li) => ({ li, d: (Number(li.new_remaining) || 0) - (Number(li.baseline_remaining) || 0) }))
    .filter((x) => Math.abs(x.d) >= 0.5);
  const increases = rows.filter((x) => x.d > 0).sort((a, b) => b.d - a.d);
  const decreases = rows.filter((x) => x.d < 0).sort((a, b) => a.d - b.d);
  return {
    increases: increases.slice(0, top),
    decreases: decreases.slice(0, top),
    increaseCount: increases.length,
    decreaseCount: decreases.length,
  };
}

// One side of the proposal: a list of line items, each with its remaining budget before and after, and why.
function ShiftList({ kind, title, hint, rows, total, currency }) {
  if (!rows.length) return null;
  const m = (v) => formatMoney(v, currency);
  return (
    <div className={`shift-group shift-${kind}`}>
      <h4 className="shift-head">
        <span className="shift-icon" aria-hidden="true">{kind === 'up' ? '▲' : '▼'}</span>
        {title}
        <span className="shift-hint">{hint}</span>
        {total > rows.length && <span className="shift-more">top {rows.length} of {total}</span>}
      </h4>
      <ol className="shift-list">
        {rows.map(({ li, d }) => (
          <li key={li.line_item_id ?? li.name} className="shift">
            <div className="shift-what">
              <span className="shift-name" title={li.name}>{li.name}</span>
              <span className="shift-nums">
                <span className="shift-old">{m(li.baseline_remaining)}</span>
                <span className="shift-arrow" aria-hidden="true">→</span>
                <span className="shift-new">{m(li.new_remaining)}</span>
              </span>
              <span className="shift-delta">{d > 0 ? '+' : '−'}{m(Math.abs(d))}</span>
            </div>
            <p className="shift-why">{li.reason || '—'}</p>
          </li>
        ))}
      </ol>
    </div>
  );
}

// "Proposed changes": line items that need more budget (red, needs attention) and those that can give budget
// back (blue), top few of each, with remaining budget before and after and the justification.
// Then settings changes and dimension actions, each with its evidence.
function ProposedChanges({ plan }) {
  const proposal = plan.proposal ?? {};
  const currency = plan.campaign?.currency;
  const lines = (proposal.insertion_orders ?? []).flatMap((io) => io.line_items ?? []);
  const { increases, decreases, increaseCount, decreaseCount } = budgetShifts(lines);
  const settings = lines.flatMap((li) => (li.settings_changes ?? []).map((s) => ({ li, s })));
  const dims = proposal.dimension_actions ?? [];
  const shifted = increases.length + decreases.length > 0;
  return (
    <section className="plan-section proposed-changes" aria-labelledby="changes-title">
      <div className="changes-head">
        <h3 id="changes-title">
          Proposed changes <LayerBadge layer="proposed" />
        </h3>
        {shifted && (
          <span className="changes-total">
            {formatMoney(proposal.remaining_budget, currency)} remaining · {proposal.days_remaining} days left
          </span>
        )}
      </div>
      {!shifted && settings.length === 0 && dims.length === 0 && (
        <p className="muted">No change proposed: every line keeps its remaining budget.</p>
      )}
      {shifted && (
        <div className="shift-groups">
          <ShiftList kind="up" title="Needs increase" hint="needs attention" rows={increases}
            total={increaseCount} currency={currency} />
          <ShiftList kind="down" title="Can decrease" hint="budget released" rows={decreases}
            total={decreaseCount} currency={currency} />
        </div>
      )}
      {(settings.length > 0 || dims.length > 0) && (
        <ol className="change-list">
          {settings.map(({ li, s }, i) => (
            <li key={`s${i}`} className="change">
              <div className="change-what">
                <span className="change-n">{i + 1}</span>
                <span className="change-amount change-amount-setting">Setting</span>
                <span className="move-ends">
                  <span className="move-node">
                    <span className="move-name">{li.name}</span>
                    <span className="move-sub">{s}</span>
                  </span>
                </span>
              </div>
              <div className="change-why">
                <span className="change-why-label">Why</span>
                <p>{li.reason || '—'}</p>
              </div>
            </li>
          ))}
          {dims.map((d, i) => (
            <li key={`d${i}`} className="change">
              <div className="change-what">
                <span className="change-n">{settings.length + i + 1}</span>
                <span className="change-amount change-amount-setting">{formatCell(d.dimension)}</span>
                <span className="move-ends">
                  <span className="move-node">
                    <span className="move-name">{formatCell(d.value)}</span>
                    <span className="move-sub">{formatCell(d.change)}</span>
                  </span>
                </span>
              </div>
              <div className="change-why">
                <span className="change-why-label">Why</span>
                <p>{formatCell(d.evidence)}</p>
              </div>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

function ChartsBlock({ plan }) {
  const split = plan.proposal?.stage_split ?? [];
  const label = (r) => formatCell(r.stage);
  const lines = plan.analysis_to_date?.line_items ?? [];
  return (
    <Block n="2" title="Allocation and KPIs at a glance" layer="analysed">
      <div className="chart-grid">
        <Donut
          title="Remaining budget by funnel stage: baseline"
          items={split.map((r) => ({ label: label(r), value: r.baseline_share_pct }))}
          centerLabel="Baseline"
        />
        <Donut
          title="Remaining budget by funnel stage: proposed"
          items={split.map((r) => ({ label: label(r), value: r.new_share_pct }))}
          centerLabel="Proposed"
        />
      </div>
      <TargetVsActual
        title="KPI performance vs target, to date"
        rows={lines.map((l) => ({
          label: l.name,
          kpi: l.kpi?.name,
          target: l.kpi?.target,
          actual: l.kpi?.actual_to_date,
          index: l.kpi?.index_to_date,
          status: l.kpi?.status,
        }))}
      />
    </Block>
  );
}

function WorkingBlock({ summary }) {
  return (
    <Block n="3" title="What is working and what is not" layer="analysed">
      <div className="opt-two">
        <div>
          <h4 className="opt-good">Working well</h4>
          <ItemList items={summary?.working_well} />
        </div>
        <div>
          <h4 className="opt-bad">Not working</h4>
          <ItemList items={summary?.not_working} />
        </div>
      </div>
    </Block>
  );
}

function AnalysisBlock({ plan }) {
  const an = plan.analysis_to_date;
  const c = an.campaign;
  const s = plan.analysis_summary;
  return (
    <Block n="4" title="Analysis to date" layer="analysed">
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
    <Block n="5" title="Is a strategy change necessary?" layer="proposed">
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
    <Block n="6" title="Reasoning (data, playbook and memory)" layer="justified">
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

function changeClass(v) {
  if (typeof v !== 'number' || Math.abs(v) < 0.05) return 'chg chg-flat';
  return v > 0 ? 'chg chg-up' : 'chg chg-down';
}

// One insertion order: header with its numbers, then its line items in a fixed-column table, so every
// insertion order lines up the same way. Each line's reason and settings sit under its name.
function IoCard({ io, currency }) {
  const m = (v) => formatMoney(v, currency);
  return (
    <article className="io-card">
      <header className="io-card-head">
        <div className="io-card-title">
          <h4 title={io.name}>{io.name}</h4>
          <span className="tag">{formatCell(io.stage)}</span>
        </div>
        <div className="io-card-facts">
          <span className="io-fact">
            <span className="io-fact-label">Remaining</span>
            {m(io.baseline_remaining)} → <strong>{m(io.new_remaining)}</strong>
          </span>
          <span className={changeClass(io.change_pct)}>{signed(io.change_pct)}</span>
          <span className="io-fact">
            <span className="io-fact-label">New flight budget</span>
            <strong>{m(io.new_total_budget)}</strong> of {m(io.original_budget)}
          </span>
        </div>
      </header>
      <div className="table-wrap">
        <table className="data-table io-table">
          <colgroup>
            <col className="io-col-name" />
            <col span="6" className="io-col-num" />
          </colgroup>
          <thead>
            <tr>
              <th scope="col">Line item</th>
              <th scope="col" className="num">Original</th>
              <th scope="col" className="num">Spent</th>
              <th scope="col" className="num">Remaining now</th>
              <th scope="col" className="num">Proposed</th>
              <th scope="col" className="num">Change</th>
              <th scope="col" className="num">New flight</th>
            </tr>
          </thead>
          <tbody>
            {(io.line_items ?? []).map((li) => (
              <tr key={li.line_item_id ?? li.name}>
                <th scope="row" className="io-li">
                  <span className="io-li-name" title={li.name}>{li.name}</span>
                  {li.reason && <span className="io-li-reason">{li.reason}</span>}
                  {li.settings_changes?.length > 0 && (
                    <span className="io-li-settings">Settings: {li.settings_changes.join('; ')}</span>
                  )}
                </th>
                <td className="num">{m(li.original_budget)}</td>
                <td className="num">{m(li.spend_to_date)}</td>
                <td className="num">{m(li.baseline_remaining)}</td>
                <td className="num strong">{m(li.new_remaining)}</td>
                <td className="num">
                  <span className={changeClass(li.change_pct)}>{signed(li.change_pct)}</span>
                </td>
                <td className="num">{m(li.new_total_budget)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </article>
  );
}

function MatrixBlock({ proposal, currency }) {
  return (
    <Block
      n="7"
      title={`New assignment matrix · ${formatMoney(proposal.remaining_budget, currency)} remaining over ${proposal.days_remaining} days`}
      layer="proposed"
    >
      <div className="io-cards">
        {proposal.insertion_orders.map((io) => (
          <IoCard key={io.io_id} io={io} currency={currency} />
        ))}
      </div>
      <h4 className="sub-head">Funnel stage split of the remaining budget</h4>
      <DataTable columns={SPLIT_COLUMNS} rows={proposal.stage_split} />
      {proposal.dimension_actions.length > 0 && (
        <>
          <h4 className="sub-head">Dimension actions</h4>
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
    <Block n="8" title="Pivot KPIs by dimension" layer="observed">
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
  const rows = (memory?.rows ?? []).map((r) => ({ ...r, cited: cited.includes(r.memory_id) }));
  return (
    <Block n="9" title="Historical memory used" layer="observed">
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
      <ExecutiveSummary plan={plan} />
      <ProposedChanges plan={plan} />
      <ChartsBlock plan={plan} />
      <WorkingBlock summary={plan.analysis_summary} />
      <AnalysisBlock plan={plan} />
      <VerdictBlock verdict={plan.verdict} />
      <ReasoningBlock reasoning={plan.reasoning} />
      <MatrixBlock proposal={plan.proposal} currency={plan.campaign.currency} />
      <PivotBlock pivots={plan.dimension_pivots} />
      <MemoryBlock memory={plan.memory_used} cited={plan.reasoning.memory_refs} />
    </>
  );
}
