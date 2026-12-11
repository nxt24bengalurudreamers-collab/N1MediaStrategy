import { formatCell, formatNumber, formatPercent, pick } from '../format.js';
import { LayerBadge, StatusBadge } from './Badge.jsx';
import DataTable, { numCol, textCol } from './DataTable.jsx';
import { LayerValue } from './FourLayers.jsx';
import Stat from './Stat.jsx';

const dec2 = (v) => formatNumber(v, 2);

const LINE_ITEM_COLUMNS = [
  textCol('name', 'Line item', ['name', 'label', 'line_item_id']),
  textCol('channel', 'Channel', ['channel']),
  numCol('allocated', 'Allocated', ['allocated', 'amount']),
  numCol('share', 'Share', ['share_pct', 'share'], formatPercent),
];

const OPERATORS = { '>=': '≥', '<=': '≤', '>': '>', '<': '<', '==': '=' };

// "≥ 70%" from operator ">=" and threshold 0.7. Thresholds up to 1 are rates, shown as percentages.
function guardrailRule(row) {
  const threshold = pick(row, ['threshold', 'limit']);
  if (threshold === undefined || threshold === null) return '—';
  const op = OPERATORS[row.operator] ?? row.operator ?? '';
  const value = typeof threshold === 'number' && threshold <= 1 ? formatPercent(threshold * 100) : formatCell(threshold);
  return `${op} ${value}`.trim();
}

// Failing line items when the guardrail fails, otherwise the note (for example why it was not evaluated).
function guardrailDetail(row) {
  const failing = row.failing_line_items ?? [];
  if (failing.length) {
    return (
      <ul className="guardrail-failing">
        {failing.map((name) => (
          <li key={name}>{name}</li>
        ))}
      </ul>
    );
  }
  return pick(row, ['detail', 'message', 'note']) ?? '—';
}

const GUARDRAIL_COLUMNS = [
  textCol('name', 'Guardrail', ['metric', 'name', 'label', 'guardrail_id']),
  { id: 'rule', header: 'Rule', keys: ['threshold'], render: guardrailRule },
  textCol('applies', 'Applies to', ['applies_to']),
  {
    id: 'status',
    header: 'Result',
    keys: ['status'],
    render: (row) => <StatusBadge status={pick(row, ['status']) || 'not_evaluated'} />,
  },
  { id: 'detail', header: 'Detail', keys: ['failing_line_items', 'note'], render: guardrailDetail },
];

const DIAGNOSIS_COLUMNS = [
  textCol('item', 'Line item', ['line_item', 'name', 'line_item_id']),
  numCol('pacing', <>Pacing % <LayerBadge layer="analysed" /></>, ['pacing_pct'], formatPercent),
  numCol('kpi', <>KPI index <LayerBadge layer="analysed" /></>, ['kpi_index'], dec2),
  textCol('quadrant', <>Quadrant <LayerBadge layer="analysed" /></>, ['quadrant']),
  numCol('spend', <>Spend <LayerBadge layer="observed" /></>, ['spend']),
  numCol('conversions', <>Conversions <LayerBadge layer="observed" /></>, ['conversions']),
];

const ACTION_COLUMNS = [
  textCol('item', 'Line item', ['line_item', 'name']),
  textCol('action', 'Action', ['action', 'type']),
  numCol('current', 'Current', ['current_value', 'from']),
  numCol('proposed', 'Proposed', ['proposed_value', 'to']),
  numCol('change', 'Change', ['change_pct'], formatPercent),
];

export function BudgetSection({ budget }) {
  if (!budget) return null;
  const total = Number(budget.total) || 0;
  const allocated = Number(budget.allocated) || 0;
  const unallocated = budget.unallocated ?? total - allocated;
  const fill = total > 0 ? Math.min((allocated / total) * 100, 100) : 0;
  const over = total > 0 && allocated > total;
  return (
    <section className="plan-section" aria-labelledby="budget-title">
      <h3 id="budget-title">Budget</h3>
      <div
        className="budget-bar"
        role="img"
        aria-label={`Allocated ${formatNumber(allocated)} of ${formatNumber(total)}`}
      >
        <div className={over ? 'budget-fill budget-over' : 'budget-fill'} style={{ width: `${fill}%` }} />
      </div>
      <dl className="summary-grid">
        <Stat label="Total" layer="observed" value={formatNumber(budget.total)} />
        <Stat label="Allocated" layer="proposed" value={formatNumber(budget.allocated)} />
        <Stat label="Unallocated" layer="analysed" value={formatNumber(unallocated)} />
      </dl>
    </section>
  );
}

function InsertionOrders({ orders }) {
  if (orders.length === 0) return <p className="muted">No insertion orders returned.</p>;
  return orders.map((io, index) => (
    <article key={index} className="io-block">
      <h4>{pick(io, ['name', 'io_name', 'label']) ?? `Insertion order ${index + 1}`}</h4>
      <p className="small muted">
        Budget <span className="num">{formatNumber(pick(io, ['budget']))}</span>; Allocated{' '}
        <span className="num">{formatNumber(pick(io, ['allocated']))}</span>
      </p>
      <DataTable columns={LINE_ITEM_COLUMNS} rows={io.line_items ?? []} empty="No line items." />
    </article>
  ));
}

function HorizonBlock({ horizon }) {
  if (horizon === null || horizon === undefined) return null;
  if (typeof horizon !== 'object') {
    return (
      <section className="plan-section">
        <h3>Horizon window</h3>
        <p>{String(horizon)}</p>
      </section>
    );
  }
  const start = pick(horizon, ['start_date', 'start']);
  const end = pick(horizon, ['end_date', 'end']);
  const days = pick(horizon, ['days', 'horizon_days']);
  return (
    <section className="plan-section">
      <h3>
        Horizon window <LayerBadge layer="proposed" />
      </h3>
      <p>
        {formatCell(start)} to {formatCell(end)}
        {days !== undefined ? ` (${days} days)` : ''}
      </p>
    </section>
  );
}

export function OptimizationSections({ plan }) {
  return (
    <>
      <InsertionOrders orders={plan.insertion_orders ?? []} />
      <section className="plan-section" aria-labelledby="diagnosis-title">
        <h3 id="diagnosis-title">Diagnosis</h3>
        <DataTable columns={DIAGNOSIS_COLUMNS} rows={plan.diagnosis ?? []} empty="No diagnosis rows returned." />
      </section>
      <section className="plan-section" aria-labelledby="actions-title">
        <h3 id="actions-title">
          Actions <LayerBadge layer="proposed" />
        </h3>
        <DataTable columns={ACTION_COLUMNS} rows={plan.actions ?? []} empty="No actions proposed." />
      </section>
      <HorizonBlock horizon={plan.horizon ?? plan.next_window} />
    </>
  );
}

export function GuardrailsSection({ guardrails }) {
  return (
    <section className="plan-section" aria-labelledby="guardrail-title">
      <h3 id="guardrail-title">
        Guardrails <LayerBadge layer="analysed" />
      </h3>
      <DataTable columns={GUARDRAIL_COLUMNS} rows={guardrails ?? []} empty="No guardrails recorded." />
    </section>
  );
}

// Projections are kept apart from observed numbers and labelled as assumptions.
export function ProjectionsBox({ projections }) {
  if (!projections) return null;
  return (
    <section className="projected-box" aria-labelledby="projection-title">
      <h3 id="projection-title">
        <span className="badge badge-projected">projected, assumption-based</span>
      </h3>
      <LayerValue value={projections} />
    </section>
  );
}
