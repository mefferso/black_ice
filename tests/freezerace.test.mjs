import { test } from 'node:test';
import assert from 'node:assert/strict';
import { freezeRace, surfaceRace } from '../site/freezerace.mjs';

const HOUR = 3600000;
const START = Date.parse('2027-01-10T00:00:00Z');
const iso = i => new Date(START + i * HOUR).toISOString();

function point({pavements, liquids, ices, qpfs, antecedent = []}) {
  const at = (values, i) => values === undefined ? 0 : values[i];
  const hours = pavements.map((pavement_c, i) => ({
    interval_start: iso(i), state_time: iso(i + 1), qpf_mm: qpfs?.[i] ?? 0,
    bridge: {pavement_c, liquid_mm: at(liquids, i), ice_mm: at(ices, i)},
    road: {pavement_c: pavement_c === null ? null : pavement_c + 1.5,
           liquid_mm: at(liquids, i), ice_mm: at(ices, i)},
  }));
  return {hours, antecedent};
}

test('bracketed crossing reports water at crossing and the drying window', () => {
  const race = surfaceRace(point({
    pavements: [4, 3, 1, -1, -2],
    liquids: [0.8, 0.7, 0.55, 0.3, 0.1],
    ices: [0, 0, 0, 0.2, 0.35],
    qpfs: [2, 0, 0, 0, 0],
  }), 'bridge');
  assert.equal(race.status, 'crossed');
  assert.equal(race.crossingAfter, iso(3));
  assert.equal(race.crossingBy, iso(4));
  assert.equal(race.filmBeforeMm, 0.55);
  assert.ok(Math.abs(race.waterAtCrossingMm - 0.5) < 1e-9);
  assert.equal(race.margin, 'substantial');
  assert.equal(race.precipEnd, iso(1));
  assert.equal(race.dryingWindowHours, 3);
  assert.equal(race.gapBefore, false);
});

test('film that evaporates before the crossing is a dry freeze', () => {
  const race = surfaceRace(point({
    pavements: [4, 2, 0.5, -1],
    liquids: [0.25, 0.1, 0.005, 0.002],
    ices: [0, 0, 0, 0.004],
  }), 'bridge');
  assert.equal(race.status, 'crossed');
  assert.equal(race.margin, 'dry');
});

test('thin film at the crossing is flagged marginal', () => {
  const race = surfaceRace(point({
    pavements: [2, -0.5], liquids: [0.06, 0.03], ices: [0, 0.02],
  }), 'bridge');
  assert.equal(race.margin, 'thin');
  assert.ok(Math.abs(race.waterAtCrossingMm - 0.05) < 1e-9);
});

test('no crossing reports the minimum pavement temperature', () => {
  const race = surfaceRace(point({pavements: [6, 3, 1.2, 2]}), 'bridge');
  assert.equal(race.status, 'no-freeze');
  assert.equal(race.minPavementC, 1.2);
  assert.equal(race.crossingBy, null);
});

test('first sample already frozen is left-censored, not bracketed', () => {
  const race = surfaceRace(point({pavements: [-1, -2], liquids: [0.2, 0.1], ices: [0.1, 0.2]}), 'bridge');
  assert.equal(race.status, 'already-frozen');
  assert.equal(race.crossingAfter, null);
  assert.equal(race.crossingBy, iso(1));
});

test('crossing after an unknown sample is gap-censored with unresolved margin when water is missing', () => {
  const race = surfaceRace(point({
    pavements: [3, null, -1],
    liquids: [0.5, null, null], ices: [0, null, null],
  }), 'bridge');
  assert.equal(race.status, 'crossed');
  assert.equal(race.gapBefore, true);
  assert.equal(race.crossingAfter, null);
  assert.equal(race.margin, 'unknown');
});

test('all-unknown surface reports unknown, and antecedent precipitation ends the drying window', () => {
  const empty = surfaceRace(point({pavements: [null, null]}), 'bridge');
  assert.equal(empty.status, 'unknown');

  const withAntecedent = point({
    pavements: [3, -1], liquids: [0.4, 0.2], ices: [0, 0.15],
    antecedent: [{interval_start: iso(-3), interval_end: iso(-2), qpf_mm: 1.5},
                 {interval_start: iso(-2), interval_end: iso(-1), qpf_mm: 0},
                 {interval_start: iso(-1), interval_end: iso(0), qpf_mm: 0}],
  });
  const race = surfaceRace(withAntecedent, 'bridge');
  assert.equal(race.precipEnd, iso(-2));
  assert.equal(race.dryingWindowHours, 4);
});

test('freezeRace returns bridge before road', () => {
  const races = freezeRace(point({pavements: [2, -1], liquids: [0.3, 0.1], ices: [0, 0.1]}));
  assert.deepEqual(races.map(race => race.surface), ['bridge', 'road']);
  // Road runs 1.5 C warmer in the fixture, so it has not crossed yet.
  assert.equal(races[1].status, 'no-freeze');
});
