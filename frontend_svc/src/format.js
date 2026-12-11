// Display helpers. Values come from the API as-is; nothing here changes the data.

export function humanize(key) {
  const text = String(key).replace(/_/g, ' ').trim();
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export function isNumber(value) {
  return typeof value === 'number' && Number.isFinite(value);
}

// Numbers are shown with thousands separators. Missing values show a dash.
export function formatNumber(value, digits = 0) {
  const n = typeof value === 'string' && value.trim() !== '' ? Number(value) : value;
  return isNumber(n) ? n.toLocaleString('en-US', { maximumFractionDigits: digits }) : '—';
}

export function formatPercent(value) {
  const text = formatNumber(value, 1);
  return text === '—' ? text : `${text}%`;
}

// Money with the currency symbol when the code is a valid ISO currency ("GBP" gives £2,578). Missing values show a dash.
export function formatMoney(value, currency, digits = 0) {
  const n = typeof value === 'string' && value.trim() !== '' ? Number(value) : value;
  if (!isNumber(n)) return '—';
  try {
    return n.toLocaleString('en-US', {
      style: 'currency',
      currency: String(currency || '').toUpperCase(),
      maximumFractionDigits: digits,
      minimumFractionDigits: 0,
    });
  } catch {
    return `${formatNumber(n, digits)}${currency ? ` ${currency}` : ''}`;
  }
}

const ISO_DATE_TIME = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/;

export function formatCell(value) {
  if (value === null || value === undefined || value === '') return '—';
  if (typeof value === 'boolean') return value ? 'Yes' : 'No';
  if (typeof value === 'number') return formatNumber(value, 2);
  if (typeof value === 'string') {
    return ISO_DATE_TIME.test(value) ? new Date(value).toLocaleString() : value;
  }
  if (typeof value === 'object') {
    const text = JSON.stringify(value);
    return text.length > 120 ? `${text.slice(0, 117)}...` : text;
  }
  return String(value);
}

// Returns the first key in `keys` that has a value on the row.
export function pick(row, keys) {
  if (!row) return undefined;
  for (const key of [].concat(keys)) {
    if (row[key] !== undefined && row[key] !== null) return row[key];
  }
  return undefined;
}

// Display bands for the confidence score (0 to 100). Set in the environment; the defaults apply when unset.
const CONF_HIGH = Number(import.meta.env?.VITE_CONFIDENCE_HIGH ?? 75);
const CONF_MEDIUM = Number(import.meta.env?.VITE_CONFIDENCE_MEDIUM ?? 50);

export function confidenceBand(score) {
  if (score >= CONF_HIGH) return { key: 'high', label: 'High: close to the client brief' };
  if (score >= CONF_MEDIUM) return { key: 'medium', label: 'Medium: moderate changes to the client brief' };
  return { key: 'low', label: 'Low: differs a lot from the client brief' };
}
