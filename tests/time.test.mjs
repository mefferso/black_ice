import { test } from 'node:test';
import assert from 'node:assert/strict';
import { formatTime, formatInterval, isStale } from '../site/time.mjs';

test('New Year rolls over at midnight Central across UTC dates', () => {
  assert.match(formatTime('2026-01-01T05:00:00Z'), /Dec 31, 2025.*11:00 PM CST/);
  assert.match(formatTime('2026-01-01T06:00:00Z'), /Jan 1, 2026.*12:00 AM CST/);
});
test('Daylight Saving changes skip and distinguish local hours', () => {
  assert.match(formatTime('2025-03-09T07:00:00Z'), /1:00 AM CST/);
  assert.match(formatTime('2025-03-09T08:00:00Z'), /3:00 AM CDT/);
  assert.match(formatTime('2025-11-02T06:00:00Z'), /1:00 AM CDT/);
  assert.match(formatTime('2025-11-02T07:00:00Z'), /1:00 AM CST/);
});
test('stale threshold uses elapsed UTC time', () => {
  const forecast = {generated_at: '2025-11-02T05:00:00Z', stale_after_hours: 3};
  assert.equal(isStale(forecast, Date.parse('2025-11-02T08:00:00Z')), false);
  assert.equal(isStale(forecast, Date.parse('2025-11-02T08:01:00Z')), true);
});

test('Forcing interval keeps both zones across the repeated hour', () => {
  assert.match(formatInterval('2025-11-02T06:00:00Z', '2025-11-02T07:00:00Z'),
    /1:00 AM CDT.*1:00 AM CST/);
});

test('stale initialization selects the interval containing now and reports expiration separately', async () => {
  const { forecastStatus, defaultForecastHour } = await import('../site/time.mjs');
  const iso = hour => new Date(hour * 3600000).toISOString();
  const publication = {generated_at: iso(0), stale_after_hours: 3, points: [{
    hours: [2, 3, 4, 5].map(hour => ({interval_start: iso(hour), state_time: iso(hour + 1)})),
  }]};
  assert.equal(forecastStatus(null, 0), 'unavailable');
  assert.equal(defaultForecastHour(publication, 3 * 3600000), 1);
  assert.equal(forecastStatus(publication, 4 * 3600000), 'stale');
  assert.equal(defaultForecastHour(publication, 4 * 3600000), 2);
  assert.equal(forecastStatus(publication, 6 * 3600000), 'expired');
  assert.equal(defaultForecastHour(publication, 6 * 3600000), 0);
});

test('six-hour publications warn after seven elapsed hours while legacy and expiration remain intact', async () => {
  const { forecastStatus, defaultForecastHour } = await import('../site/time.mjs');
  const start = Date.parse('2027-01-02T00:00:00Z');
  const iso = hour => new Date(start + hour * 3600000).toISOString();
  const modern = {generated_at: iso(0), stale_after_hours: 7, points: [{
    hours: Array.from({length:72}, (_, i) => ({interval_start:iso(i), state_time:iso(i+1)}))
  }]};
  assert.equal(forecastStatus(modern, start + 6*3600000), 'current');
  assert.equal(forecastStatus(modern, start + 7*3600000), 'current');
  assert.equal(forecastStatus(modern, start + 7*3600000+1), 'stale');
  assert.equal(defaultForecastHour(modern, start + 8*3600000), 8);
  assert.equal(forecastStatus(modern, start + 72*3600000), 'expired');
  assert.equal(forecastStatus({...modern, stale_after_hours:3}, start + 4*3600000), 'stale');
  assert.equal(forecastStatus(null, start), 'unavailable');
});
