import { test } from 'node:test';
import assert from 'node:assert/strict';
import { formatInterval } from '../site/time.mjs';
import { summarizePeriod } from '../site/period.mjs';

const HOUR = 3600000;
const stamp = (start, offset) => new Date(start + offset * HOUR).toISOString();
function point(indices, {start = Date.parse('2025-01-01T06:00:00Z'), temps = [], snow = []} = {}) {
  return {hours: indices.map((index, i) => ({
    interval_start: stamp(start, i), state_time: stamp(start, i + 1),
    bridge: {index, pavement_c: temps[i] ?? null, snow_status: snow.includes(i) ? 'unassessed' : 'below_indicator'},
    road: {index, pavement_c: Number.isFinite(temps[i]) ? temps[i] + 1 : null,
      snow_status: snow.includes(i) ? 'unassessed' : 'below_indicator'},
  }))};
}

test('period map uses any positive signal, keeps separate episodes, minimum temperature and snow status', () => {
  const indices = Array(72).fill(0);
  indices[2] = 8; indices[3] = 1; indices[7] = 4; indices[8] = null;
  const temperatures = Array(72).fill(2);
  temperatures[5] = -8;
  const summary = summarizePeriod(point(indices, {temps: temperatures, snow: [5]}), 'bridge', 24);
  assert.equal(summary.classification, 'positive-incomplete');
  assert.equal(summary.anyPositive, true);
  assert.equal(summary.positiveHours, 3);
  assert.equal(summary.unknownHours, 1);
  assert.equal(summary.minPavementC, -8);
  assert.equal(summary.temperatureHours, 24);
  assert.equal(summary.snowUnassessedHours, 1);
  assert.equal(summary.episodes.length, 2);
  assert.equal(summary.episodes[0].onsetStatus, 'bracketed');
  assert.equal(summary.episodes[0].endingStatus, 'bracketed');
  assert.equal(summary.episodes[1].endingStatus, 'gap');
});

test('fully known zero period is no modeled signal, not a dry-road assertion', () => {
  const summary = summarizePeriod(point(Array(72).fill(0), {temps: Array(72).fill(4)}), 'road', 24);
  assert.equal(summary.classification, 'none');
  assert.equal(summary.anyPositive, false);
  assert.equal(summary.unknownHours, 0);
  assert.equal(summary.episodes.length, 0);
  assert.equal(summary.temperatureHours, 24);
});

test('unknown and mixed coverage do not become a negative period', () => {
  const unknown = Array(72).fill(0);
  unknown.fill(null, 12, 24);
  assert.equal(summarizePeriod(point(unknown), 'bridge', 24).classification, 'unknown');
  const mixed = [...unknown];
  mixed[4] = 3;
  const result = summarizePeriod(point(mixed), 'bridge', 24);
  assert.equal(result.classification, 'positive-incomplete');
  assert.equal(result.anyPositive, true);
  assert.equal(result.unknownHours, 12);
});

test('periods are not silently shortened when the forecast tail is unavailable', () => {
  const indices = Array(23).fill(0);
  indices[22] = 2;
  const summary = summarizePeriod(point(indices), 'bridge', 24);
  assert.equal(summary.classification, 'incomplete-period');
  assert.equal(summary.complete, false);
  assert.equal(summary.availableHours, 23);
  assert.equal(summary.expectedHours, 24);
  assert.equal(summary.anyPositive, true);
  assert.equal(summary.unknownHours, 1);
  assert.equal(summary.end, stamp(Date.parse('2025-01-01T06:00:00Z'), 24));
});

test('start index excludes expired rows before the current valid interval', () => {
  const indices = Array(72).fill(0);
  indices[1] = 5;
  indices[6] = 2;
  const summary = summarizePeriod(point(indices), 'bridge', 24, 5);
  assert.equal(summary.anyPositive, true);
  assert.equal(summary.positiveHours, 1);
  assert.equal(summary.start, stamp(Date.parse('2025-01-01T06:00:00Z'), 5));
  assert.equal(summary.episodes.length, 1);
});

test('24, 48 and 72 hour periods have explicit Central-time DST boundaries', () => {
  const start = Date.parse('2025-03-09T06:00:00Z');
  const forecast = point(Array(72).fill(0), {start});
  const day = summarizePeriod(forecast, 'bridge', 24);
  assert.equal(day.end, '2025-03-10T06:00:00.000Z');
  assert.match(formatInterval(day.start, day.end), /12:00 AM CST.*1:00 AM CDT/);
  for (const hours of [24, 48, 72]) {
    const result = summarizePeriod(forecast, 'bridge', hours);
    assert.equal(result.complete, true);
    assert.equal((Date.parse(result.end) - Date.parse(result.start)) / HOUR, hours);
  }
});

test('period ending at the forecast horizon is right-censored', () => {
  const indices = Array(72).fill(0);
  indices[70] = 1; indices[71] = 2;
  const summary = summarizePeriod(point(indices), 'bridge', 72);
  assert.equal(summary.episodes.length, 1);
  assert.equal(summary.episodes[0].endingStatus, 'horizon');
  assert.equal(summary.episodes[0].fullEndingStatus, 'horizon');
});
