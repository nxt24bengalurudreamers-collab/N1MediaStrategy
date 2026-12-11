import { formatCell, formatNumber, formatPercent, humanize } from '../format.js';
import { LayerBadge } from './Badge.jsx';
import { Donut } from './Charts.jsx';
import Stat from './Stat.jsx';
import Why from './Why.jsx';
import { confidenceBand } from '../format.js';

// Strategy plan (strategy_plan.v2): split journey, 3x3 matrices, justifications, line items,
// the ML timing forecast, refined brief cells and the memory used. Values are shown as the API returns them.

const title = (s) => humanize(s ?? '');

// Reasoning per channel: from the split journey, or (plans saved before it carried reasoning) from the
// channel-total justifications of this version. The AI proposal column falls back only on version 1.
function channelReasoning(journey, explanations, version) {
  const fromTotals = Object.fromEntries(
    (explanations ?? []).filter((e) => e.kind === 'channel_total').map((e) => [e.element.replace(/^total_/, ''), e.justification])
  );
  const current = journey.current_reasoning ?? fromTotals;
  const initial = journey.ai_initial_reasoning ?? (Number(version) === 1 ? fromTotals : null);
  return { current, initial };
}

function SplitJourney({ journey, channels, version, explanations }) {
  if (!journey) return null;
  const why = channelReasoning(journey, explanations, version);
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
                  <td className="num">
                    <Why reasoning={why.initial?.[c]} title={`Why ${title(c)} at ${formatPercent(journey.ai_initial?.[c])} (AI proposal)`}>
                      {formatPercent(journey.ai_initial?.[c])}
                    </Why>
                  </td>
                  <td className="num strong">
                    <Why reasoning={why.current?.[c]} title={`Why ${title(c)} at ${formatPercent(journey.current?.[c])} (v${version})`}>
                      {formatPercent(journey.current?.[c])}
                    </Why>
                  </td>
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
      {Object.keys(why.current ?? {}).length > 0 && (
        <p className="small muted">Hover a proposed number to see the model's reasoning for it.</p>
      )}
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

// Timing (plan.timing): the ML forecast is a projection from synthetic history, shown apart from the timing the
// plan adopts. Three models (LightGBM, random forest, neural network) and their agreement are shown side by side.
function TimingForecast({ timing }) {
  if (!timing) return null;
  const ml = timing.ml ?? {};
  const rec = timing.recommendation;
  const list = (v) => (Array.isArray(v) ? v.map(title).join(', ') : title(v));
  const why = rec?.justification;
  const whyText = why && typeof why === 'object' ? Object.values(why).join(' ') : why;
  return (
    <details className="plan-details" open>
      <summary>
        Timing (ML forecast) <LayerBadge layer="proposed" /> <LayerBadge layer="projected" />
      </summary>
      {rec ? (
        <div className="table-wrap">
          <table className="data-table">
            <tbody>
              <tr>
                <th scope="row">Flight</th>
                <td>
                  {rec.start_date} to {rec.end_date} · {rec.decision === 'shift'
                    ? `move ${Math.abs(rec.shift_days)} days ${rec.shift_days < 0 ? 'earlier' : 'later'}`
                    : 'keep the brief date'}
                  {ml.inputs?.flight_start ? ` (brief: ${ml.inputs.flight_start})` : ''}
                </td>
              </tr>
              <tr><th scope="row">Days of week</th><td>{list(rec.days_of_week)}</td></tr>
              <tr><th scope="row">Dayparts</th><td>{list(rec.dayparts)}</td></tr>
              <tr><th scope="row">Devices</th><td>{list(rec.devices)}</td></tr>
              <tr><th scope="row">Geographies</th><td>{list(rec.geo_regions)}</td></tr>
              <tr>
                <th scope="row">Why</th>
                <td className="justify-text">
                  {whyText}
                  <div className="small muted">
                    {rec.source === 'ml_only' ? 'ML proposal as is (the strategy model gave no timing).'
                      : 'Decided by the strategy model using the ML forecast.'}
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      ) : (
        <p className="small muted">ML forecast unavailable: {ml.reason ?? 'not run'}. Timing follows the brief.</p>
      )}
      {ml.status === 'ok' && (
        <>
          <p className="small muted">
            Projection, not observed: {ml.dataset_version} (synthetic history). Ensemble holdout R²{' '}
            {ml.ensemble_holdout?.holdout_r2} · models {ml.models_agree_on_direction ? 'agree' : 'disagree'} on
            direction · confidence {ml.justified?.confidence} · {(ml.timing_ms?.total ?? 0) / 1000}s
          </p>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th scope="col">Model</th>
                  <th scope="col">Best start</th>
                  <th scope="col" className="num">Shift (days)</th>
                  <th scope="col" className="num">Uplift</th>
                  <th scope="col" className="num">Holdout R²</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(ml.per_model ?? {}).map(([name, p]) => (
                  <tr key={name}>
                    <th scope="row">{p.label}</th>
                    <td>{p.best_start}</td>
                    <td className="num">{p.shift_days}</td>
                    <td className="num">{formatPercent(p.uplift_pct)}</td>
                    <td className="num">{ml.models?.[name]?.holdout_r2}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th scope="col">Segment</th>
                  <th scope="col">Strongest (vs average)</th>
                  <th scope="col">Weakest</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(ml.segments ?? {}).map(([dim, items]) => (
                  <tr key={dim}>
                    <th scope="row">{title(dim)}</th>
                    <td>
                      {items.slice(0, 2).map((i) => `${title(i.value)} ${i.vs_average_pct > 0 ? '+' : ''}${i.vs_average_pct}%`).join(' · ')}
                    </td>
                    <td>
                      {title(items[items.length - 1]?.value)} {items[items.length - 1]?.vs_average_pct}%
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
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
            {m.domain} · {m.market} · {m.objective}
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

// Confidence score (0 to 100): how close the proposed channel split is to the client brief's split.
// The service computes and stores it; the same formula is applied here for plans saved before it did.
function ConfidenceScore({ journey, channels }) {
  let score = journey?.confidence_score;
  if (score == null && journey?.client && journey?.current) {
    const clientTotal = channels.reduce((s, c) => s + (Number(journey.client[c]) || 0), 0);
    if (clientTotal > 0) {
      const moved = channels.reduce((s, c) => s + Math.abs((Number(journey.current[c]) || 0) - (Number(journey.client[c]) || 0)), 0) / 2;
      score = Math.max(0, Math.round((100 - moved) * 10) / 10);
    }
  }
  if (score == null) return null;
  const band = confidenceBand(score);
  return (
    <div className={`confidence confidence-${band.key}`}>
      <span className="confidence-label">
        Confidence score <LayerBadge layer="analysed" />
      </span>
      <span className="confidence-value">
        {formatNumber(score, 0)}
        <span className="confidence-max">/100</span>
      </span>
      <span className="confidence-band">{band.label}</span>
      <span className="confidence-hint">Agreement between the proposed and the client channel split</span>
    </div>
  );
}

// Executive summary: confidence, budget and the largest channel on the left; on the right, each channel's move
// against the client brief (points of share), from the client split to the current proposal.
function ExecutiveSummary({ plan, m }) {
  const currency = plan.budget?.currency ?? '';
  const shares = m.channels.map((c) => ({ c, v: Number(m.row_totals_pct?.[c]) || 0 }));
  const top = [...shares].sort((a, b) => b.v - a.v)[0];
  const j = plan.split_journey;
  const moves = j
    ? m.channels.map((c) => ({
        c,
        client: Number(j.client?.[c]) || 0,
        now: Number(j.current?.[c]) || 0,
        d: (Number(j.current?.[c]) || 0) - (Number(j.client?.[c]) || 0),
      }))
    : [];
  return (
    <section className="plan-section exec-summary" aria-labelledby="exec-title">
      <h3 id="exec-title">Executive summary</h3>
      <div className="exec-grid">
        <div className="exec-left">
          <ConfidenceScore journey={j} channels={m.channels} />
          <dl className="summary-grid">
            <Stat label={`Total budget (${currency})`} layer="observed" value={formatNumber(plan.budget?.total, 0)} />
            <Stat label="Largest channel" layer="proposed" value={top ? `${title(top.c)} · ${formatPercent(top.v)}` : '—'} />
          </dl>
        </div>
        {moves.length > 0 && (
          <div className="exec-moves" aria-label="Channel moves against the client brief">
            <span className="exec-moves-title">Against the client brief</span>
            {moves.map((x) => {
              const dir = x.d >= 0.05 ? 'up' : x.d <= -0.05 ? 'down' : 'flat';
              return (
                <div key={x.c} className={`move-card move-card-${dir}`}>
                  <span className="move-card-channel">{title(x.c)}</span>
                  <span className="move-card-delta">
                    {dir === 'up' ? '▲' : dir === 'down' ? '▼' : '■'} {x.d > 0 ? '+' : ''}
                    {formatNumber(x.d, 1)} pts
                  </span>
                  <span className="move-card-range">
                    {formatPercent(x.client)} → <strong>{formatPercent(x.now)}</strong>
                  </span>
                  <span className="move-card-bar" aria-hidden="true">
                    <span className="move-card-bar-client" style={{ width: `${Math.min(x.client, 100)}%` }} />
                    <span className="move-card-bar-now" style={{ width: `${Math.min(x.now, 100)}%` }} />
                  </span>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </section>
  );
}

function SplitCharts({ m }) {
  return (
    <section className="plan-section" aria-labelledby="split-charts-title">
      <h3 id="split-charts-title">
        Proposed split <LayerBadge layer="proposed" />
      </h3>
      <div className="chart-grid">
        <Donut
          title="Share of budget by channel"
          items={m.channels.map((c) => ({ label: title(c), value: m.row_totals_pct?.[c] }))}
          centerLabel="Channels"
        />
        <Donut
          title="Share of budget by funnel stage"
          items={m.stages.map((st) => ({ label: title(st), value: m.col_totals_pct?.[st] }))}
          centerLabel="Stages"
        />
      </div>
    </section>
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
      <ExecutiveSummary plan={plan} m={m} />
      <SplitCharts m={m} />
      <SplitJourney
        journey={plan.split_journey}
        channels={m.channels}
        version={plan.plan_meta?.version}
        explanations={plan.matrix_explanations}
      />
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
      <TimingForecast timing={plan.timing} />
      <BriefChanges refined={plan.refined_brief} />
      <MemoryUsed memory={plan.memory} />
    </>
  );
}
