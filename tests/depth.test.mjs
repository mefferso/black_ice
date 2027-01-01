import test from 'node:test';
import assert from 'node:assert/strict';
import { toInches, formatInches } from '../site/depth.mjs';

test('depths use inches with the requested display precision', () => {
  assert.equal(toInches(25.4), 1);
  assert.equal(formatInches(toInches(6.35), 2), '0.25');
  assert.equal(formatInches(toInches(0.254), 3), '0.010');
  assert.equal(formatInches(toInches(0.02032), 3), '0.001');
});

test('trace depths stay distinguishable from zero and missing data', () => {
  assert.equal(formatInches(toInches(0.0254), 2), '<0.01');
  assert.equal(formatInches(toInches(0.00254), 3), '<0.001');
  assert.equal(formatInches(toInches(0), 2), '0.00');
  assert.equal(formatInches(toInches(0), 3), '0.000');
  for (const missing of [null, undefined, NaN, Infinity]) {
    assert.equal(toInches(missing), null);
    assert.equal(formatInches(toInches(missing), 3), '—');
  }
});
