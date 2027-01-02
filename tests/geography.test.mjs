import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { interstateLines } from '../site/interstate-lines.mjs';

test('locally shipped interstate references match the pinned inventory and preserve routes',()=>{
  const receipt=JSON.parse(readFileSync(new URL('../research/transportation/interstate-reference-receipt.json',import.meta.url)));
  const bytes=readFileSync(new URL('../site/interstate-lines.mjs',import.meta.url));
  assert.equal(createHash('sha256').update(bytes).digest('hex'),receipt.output_sha256);
  assert.deepEqual(Object.keys(interstateLines).sort(), ['10','110','12','310','510','55','59','610']);
  assert.equal(Object.values(interstateLines).flat().length,82);
  for(const line of Object.values(interstateLines).flat()) {
    assert.ok(line.length>=2);
    for(const [lon,lat] of line) assert.ok(lon>-93 && lon<-87 && lat>28 && lat<33);
  }
});
