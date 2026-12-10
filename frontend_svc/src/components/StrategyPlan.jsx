import { formatCell, formatNumber, formatPercent, humanize } from '../format.js';
import { LayerBadge } from './Badge.jsx';

// Strategy plan (strategy_plan.v2): split journey, 3x3 matrices, justifications, line items,
// refined brief cells and the memory used. Values are shown as the API returns them.

const title = (s) => humanize(s ?? '');

function SplitJourney({ journey, channels, version }) {
  if (!journey) return null;
  return (
    <section className="plan-section" aria-labelledby="journey-title">
      <h3 id="journey-title">
        Channel split journey <LayerBadge layer="analysed" />
      </h3>
      <div className="table-wrap">
        <table className="data-table">
          <thead>
            <tr>
              <th scope="col">Channel</th>
              <th scope="col" className="num">Client brief</th>
              <th scope="col" className="num">AI proposal (v1)</th>
              <th scope="col" className="num">Current (v{version})</th>
              <th scope="col" className="num">Change vs client</th>
            </tr>
          </thead>
          <tbody>
            {channels.map((c) => {
              const delta = (journey.current?.[c] ?? 0) - (journey.client?.[c] ?? 0);
              return (
                <tr key={c}>
                  <th scope="row">{title(c)}</th>
                  <td className="num">{formatPercent(journey.client?.[c])}</td>
                  <td className="num">{formatPercent(journey.ai_initial?.[c])}</td>
                  <td className="num strong">{formatPercent(journey.current?.[c])}</td>
                  <td className={`num ${delta > 0 ? 'delta-up' : delta < 0 ? 'delta-down' : ''}`}>
                    {delta > 0 ? '+' : ''}
                    {formatNumber(delta, 2)} pts
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {journey.client?.basis && <p className="small muted">Client split basis: {journey.client.basis}</p>}
    </section>
  );
}

function MatrixTable({ caption, values, rowTotals, colTotals, channels, stages, format }) {
  const grand = channels.reduce((sum, c) => sum + (Number(rowTotals?.[c]) || 0), 0);
  return (
    <div className="table-wrap">
      <table className="data-table matrix-table">
        <caption>{caption}</caption>
        <thead>
          <tr>
            <th scope="col">Channel / stage</th>
            {stages.map((s) => (
              <th key={s} scope="col" className="num">
                {title(s)}
              </th>
            ))}
            <th scope="col" className="num">Total</th>
          </tr>
        </thead>
        <tbody>
          {channels.map((c) => (
            <tr key={c}>
              <th scope="row">{title(c)}</th>
              {stages.map((s) => (
                <td key={s} className="num">
                  {format(values?.[c]?.[s])}
                </td>
              ))}
              <td className="num total-cell">{format(rowTotals?.[c])}</td>
            </tr>
          ))}
          <tr className="total-row">
            <th scope="row">Total</th>
            {stages.map((s) => (
              <td key={s} className="num">
                {format(colTotals?.[s])}
              </td>
            ))}
            <td className="num">{format(grand)}</td>
          </tr>
        </tbody>
      </table>
    </div>
  );
}

function Justifications({ rows, currency }) {
  return (
    <details className="plan-details" open>
      <summary>
        Justification for each element ({rows.length}) <LayerBadge layer="justified" />
      </summary>
      <div className="table-wrap">
        <table className="data-table">
          <thead>
            <tr>
              <th scope="col">Element</th>
              <th scope="col" className="num">Share</th>
              <th scope="col" className="num">Budget ({currency})</th>
              <th scope="col">Why</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((e) => (
              <tr key={e.element} className={e.kind !== 'cell' ? 'total-row' : undefined}>
                <th scope="row">{e.label}</th>
                <td className="num">{formatPercent(e.pct)}</td>
                <td className="num">{formatNumber(e.budget, 2)}</td>
                <td className="justify-text">{e.justification}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}

function LineItems({ orders, currency }) {
  const lines = orders.flatMap((io) => (io.line_items ?? []).map((li) => ({ ...li, io_id: io.io_id })));
  return (
    <details className="plan-details" open>
      <summary>
        Line items ({lines.length}) <LayerBadge layer="proposed" />
      </summary>
      <div className="table-wrap">
        <table className="data-table">
          <thead>
            <tr>
              <th scope="col">Line item</th>
              <th scope="col">Geography</th>
              <th scope="col">Device</th>
              <th scope="col">Creative</th>
              <th scope="col" className="num">Share of IO</th>
              <th scope="col" className="num">Budget ({currency})</th>
              <th scope="col">KPI</th>
              <th scope="col">Why</th>
            </tr>
          </thead>
          <tbody>
            {lines.map((li) => (
              <tr key={li.line_item_id}>
                <th scope="row">
                  <div>{li.name}</div>
                  <div className="small muted">
                    {li.line_item_id} · {li.io_id}
                  </div>
                </th>
                <td>{li.geography}</td>
                <td>{li.device}</td>
                <td>{li.creative}</td>
                <td className="num">{formatPercent(li.share_of_io_pct)}</td>
                <td className="num">{formatNumber(li.budget, 2)}</td>
                <td>{li.kpi}</td>
                <td className="justify-text">{li.justification}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}

function BriefChanges({ refined }) {
  const changes = refined?.cell_changes ?? [];
  return (
    <details className="plan-details" open={changes.length > 0}>
      <summary>
        Refined brief: changed cells ({changes.length}) <LayerBadge layer="proposed" />
      </summary>
      {changes.length === 0 ? (
        <p className="muted">The model kept every value of the client brief.</p>
      ) : (
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col">Cell</th>
                <th scope="col">Original</th>
                <th scope="col">Refined</th>
                <th scope="col">Why</th>
              </tr>
            </thead>
            <tbody>
              {changes.map((c) => (
                <tr key={`${c.sheet}!${c.cell}`}>
                  <th scope="row">
                    {c.sheet}!{c.cell}
                  </th>
                  <td>{formatCell(c.old_value)}</td>
                  <td className="strong">{formatCell(c.new_value)}</td>
                  <td className="justify-text">{c.reasoning}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </details>
  );
}

function MemoryUsed({ memory }) {
  const campaigns = memory?.campaigns ?? [];
  return (
    <details className="plan-details">
      <summary>
        Historical memory used ({campaigns.length}) <LayerBadge layer="observed" />
      </summary>
      <p className="small muted">
        Match: {memory?.basis}
        {memory?.domains?.length ? ` (${memory.domains.join(', ')})` : ''}
      </p>
      {campaigns.map((m) => (
        <article key={m.campaign_id} className="memory-card">
          <h4>
            {m.campaign_id} · {m.brand_name} ({m.subdomain}, {m.market}, {m.objective})
          </h4>
          <p className="small muted">
            {m.start_date} to {m.end_date} · {m.kpi_results}
          </p>
          <pre className="learnings">{m.learnings}</pre>
        </article>
      ))}
    </details>
  );
}

export default function StrategyPlan({ plan }) {
  const m = plan.matrix;
  if (!m) return <p className="muted">This plan version has no insertion order matrix.</p>;
  const currency = plan.budget?.currency ?? '';
  const pct = (v) => formatPercent(v);
  const money = (v) => formatNumber(v, 2);
  return (
    <>
      <SplitJourney journey={plan.split_journey} channels={m.channels} version={plan.plan_meta?.version} />
      <section className="plan-section" aria-labelledby="matrix-title">
        <h3 id="matrix-title">
          Insertion order matrix <LayerBadge layer="proposed" />
        </h3>
        <div className="matrix-pair">
          <MatrixTable
            caption="Share of total budget"
            values={m.pct}
            rowTotals={m.row_totals_pct}
            colTotals={m.col_totals_pct}
            channels={m.channels}
            stages={m.stages}
            format={pct}
          />
          <MatrixTable
            caption={`Budget (${currency})`}
            values={m.budget}
            rowTotals={m.row_totals_budget}
            colTotals={m.col_totals_budget}
            channels={m.channels}
            stages={m.stages}
            format={money}
          />
        </div>
      </section>
      <Justifications rows={plan.matrix_explanations ?? []} currency={currency} />
      <LineItems orders={plan.insertion_orders ?? []} currency={currency} />
      <BriefChanges refined={plan.refined_brief} />
      <MemoryUsed memory={plan.memory} />
    </>
  );
}
