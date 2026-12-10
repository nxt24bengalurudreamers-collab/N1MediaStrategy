import { formatCell, formatNumber, humanize, pick } from '../format.js';

// Column helpers. `keys` lists the field names to try, in order, on each row.
export function textCol(id, header, keys) {
  return { id, header, keys };
}

export function numCol(id, header, keys, format = (v) => formatNumber(v)) {
  return { id, header, keys, num: true, render: (row) => format(pick(row, keys)) };
}

// Builds columns from the keys of the rows (plain values only). Used when the
// shape of a list is not fixed by the contract, for example governance records.
export function autoColumns(rows, max = 8) {
  const keys = [];
  rows.forEach((row) => {
    Object.keys(row).forEach((key) => {
      const value = row[key];
      if (!keys.includes(key) && (value === null || typeof value !== 'object')) keys.push(key);
    });
  });
  return keys.slice(0, max).map((key) => {
    const numeric =
      rows.some((r) => typeof r[key] === 'number') &&
      rows.every((r) => r[key] === null || r[key] === undefined || typeof r[key] === 'number');
    return { id: key, header: humanize(key), keys: [key], num: numeric };
  });
}

export default function DataTable({ columns, rows, empty = 'No rows.', caption }) {
  if (!rows?.length) return <p className="muted">{empty}</p>;
  return (
    <div className="table-wrap">
      <table className="data-table">
        {caption && <caption>{caption}</caption>}
        <thead>
          <tr>
            {columns.map((c) => (
              <th key={c.id} scope="col" className={c.num ? 'num' : undefined}>
                {c.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, rowIndex) => (
            <tr key={rowIndex}>
              {columns.map((c) => (
                <td key={c.id} className={c.num ? 'num' : undefined}>
                  {c.render ? c.render(row) : formatCell(pick(row, c.keys))}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
