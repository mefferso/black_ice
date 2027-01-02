import test from 'node:test';
import assert from 'node:assert/strict';
import { toInches, formatInches } from '../site/depth.mjs';
import * as depthDisplay from '../site/depth.mjs';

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

test('all displayed water depths default to tenths without hiding trace or missingness', () => {
  assert.equal(formatInches(toInches(0.7874)), '<0.1');
  assert.equal(formatInches(toInches(0)), '0.0');
  assert.equal(formatInches(toInches(6.35)), '0.3');
  assert.equal(formatInches(toInches(null)), '—');
});

test('surface-water axis uses distinct tenth-inch ticks even with tiny or missing values', () => {
  for (const values of [[], [null, 0.004], [0], [0.1]]) {
    assert.deepEqual(depthDisplay.waterAxisTicks(values), [0, 0.1]);
  }
  assert.deepEqual(depthDisplay.waterAxisTicks([0.101]), [0, 0.1, 0.2]);
  assert.deepEqual(depthDisplay.waterAxisTicks([null, 0.56]), [0, 0.3, 0.6]);
});
