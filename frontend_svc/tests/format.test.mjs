// Unit tests for the display helpers. Run: npm test (uses Node's built-in test runner, no extra packages).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { humanize, formatNumber, formatPercent, formatCell, pick } from '../src/format.js';

test('humanize turns keys into labels', () => {
  assert.equal(humanize('line_item_type'), 'Line item type');
});

test('formatNumber adds separators and shows a dash for missing values', () => {
  assert.equal(formatNumber(235300), '235,300');
  assert.equal(formatNumber('1234.5', 1), '1,234.5');
  assert.equal(formatNumber(null), '—');
  assert.equal(formatNumber('not a number'), '—');
});

test('formatPercent adds the percent sign', () => {
  assert.equal(formatPercent(12.34), '12.3%');
  assert.equal(formatPercent(undefined), '—');
});

test('formatCell handles booleans, numbers, nulls and objects', () => {
  assert.equal(formatCell(true), 'Yes');
  assert.equal(formatCell(false), 'No');
  assert.equal(formatCell(null), '—');
  assert.equal(formatCell(''), '—');
  assert.equal(formatCell(1234.5), '1,234.5');
  assert.equal(formatCell({ a: 1 }), '{"a":1}');
  const long = formatCell({ text: 'x'.repeat(200) });
  assert.equal(long.length, 120);
  assert.ok(long.endsWith('...'));
});

test('pick returns the first key with a value', () => {
  assert.equal(pick({ a: null, b: 2 }, ['a', 'b']), 2);
  assert.equal(pick({ a: 1 }, 'a'), 1);
  assert.equal(pick(null, 'a'), undefined);
});
