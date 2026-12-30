import test from 'node:test';
import assert from 'node:assert/strict';
import { icingSignal, icingSignals, precipitationEvidence, isPrecipitationOnly } from '../site/time.mjs';

test('retired atmospheric-deposition category cannot appear on the new map', () => {
  assert.equal(icingSignal({index:67,category:'High',mechanism:'Frost or vapor deposition'}),icingSignals.unknown);
  assert.equal(Object.hasOwn(icingSignals,'frost'),false);
  assert.equal(isPrecipitationOnly({schema:2}),false);
  assert.equal(isPrecipitationOnly({schema:2,icing_scope:'precipitation_only'}),true);
  assert.equal(icingSignal({index:100,mechanism:'Residual moisture refreezing'}),icingSignals.refreeze);
  assert.equal(icingSignal({index:100,mechanism:'Active icing'}),icingSignals.active);
  assert.equal(icingSignal({index:1,mechanism:null}),icingSignals.unspecified);
  assert.equal(icingSignal({index:null,mechanism:'Frost or vapor deposition'}),icingSignals.unknown);
  assert.equal(icingSignal({index:0}),icingSignals.none);
});

test('precipitation evidence excludes future hours and never converts gaps to dry input', () => {
  const p = {antecedent:[{qpf_mm:0}], hours:[{qpf_mm:0},{qpf_mm:1},{qpf_mm:null}]};
  assert.equal(precipitationEvidence(p,0).dryInputs,true);
  assert.equal(precipitationEvidence(p,1).dryInputs,false);
  assert.equal(precipitationEvidence(p,1).forecast.total,1);
  assert.deepEqual(precipitationEvidence(p,2).forecast,{total:1,missing:1});
  assert.equal(precipitationEvidence({antecedent:[{qpf_mm:null}],hours:[{qpf_mm:0}]},0).dryInputs,false);
  assert.equal(precipitationEvidence({antecedent:[],hours:[{qpf_mm:0}]},0).dryInputs,false);
});
