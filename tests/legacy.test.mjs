import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';

const original = readFileSync(new URL('../legacy/black_ice_code.txt', import.meta.url), 'utf8');
const context = vm.createContext({
  Utilities: {formatDate: date => date.toISOString()},
  Session: {getScriptTimeZone: () => 'America/Chicago'},
  CacheService: {getScriptCache: () => ({get: () => null, put: () => {}})},
});
vm.runInContext(original, context);
const periods = [];
context.UrlFetchApp = {fetch: url => ({
  getResponseCode: () => 200,
  getContentText: () => JSON.stringify({properties: url.includes('/points/') ?
    {forecastHourly: 'fixture'} : {periods}}),
})};

function run(hours) {
  periods.splice(0);
  const axis = hours.map((_, i) => new Date(Date.UTC(2025, 0, 21, i)));
  hours.forEach(([temperature, pop = 0, shortForecast = '', dew = 15, wind = 5], i) => {
    periods.push({startTime: axis[i].toISOString(), temperature, shortForecast,
      windSpeed: wind + ' mph', probabilityOfPrecipitation: {value: pop},
      dewpoint: {value: (dew - 32) / 1.8}});
  });
  const inputs = context.fetchWeatherGovHourly_(30.4, -91, axis);
  return Array.from(context.computeBlackIce_(inputs).prob);
}

test('PoP alone produces 95 percent, including sunny hours', () =>
  assert.deepEqual(run([[29, 39, 'Sunny'], [29, 40, 'Sunny']]), [0, 95]));
test('snow, rain, freezing rain and freezing fog use the same score', () =>
  assert.deepEqual(run(['Snow', 'Rain', 'Freezing Rain', 'Freezing Fog'].map(wx => [30, 0, wx])), [95, 95, 95, 95]));
test('missing temperature suppresses wet risk', () => assert.deepEqual(run([[null, 100, 'Freezing Rain']]), [0]));
test('warm air suppresses active icing without a bridge or pavement estimate', () =>
  assert.deepEqual(run([[33, 100, 'Freezing Rain']]), [0]));
test('ongoing cold loses all residual risk after 24 hours', () => {
  const scores = run([[34, 0, 'Rain'], ...Array.from({length: 25}, () => [30])]);
  assert.ok(scores[22] > 0);
  assert.equal(scores[24], 0);
});
test('a forecast update loses antecedent rain and ignores thermal history, radiation and deck type', () => {
  assert.ok(run([[35, 0, 'Rain'], [30]])[1] > 0);
  assert.deepEqual(run([[30]]), [0]);
  const { prob } = context.computeBlackIce_({
    times: [new Date()], tempF: [30], dewF: [15], windMph: [5], rainFlag: [true],
    popPct: [0], wx: ['Rain'], skinF: [50], pavementF: [50], cloud: [100], solar: [600], surface: 'bridge',
  });
  assert.equal(prob[0], 95);
});
test('frost is discontinuous across wind and dewpoint-depression cutoffs', () => {
  assert.deepEqual(run([[30, 0, '', 27.1, 7], [30, 0, '', 26.9, 7], [30, 0, '', 27.1, 8]]), [50, 0, 0]);
});
