// Run the preserved Apps Script algorithm with observational weather mapped to its inputs.
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
const source = readFileSync(new URL('../legacy/black_ice_code.txt', import.meta.url), 'utf8');
const context = vm.createContext({
  Utilities: {formatDate: date => date.toISOString()},
  Session: {getScriptTimeZone: () => 'America/Chicago'},
});
vm.runInContext(source, context);
const degreesF = value => value === null ? null : value * 1.8 + 32;
function weather(raw) {
  const parts = (raw ?? '').split(' RMK ')[0].split(/\s+/);
  return parts.flatMap(code => {
    if (code === 'FZFG') return ['freezing fog'];
    if (!/^[+-]?(?:SH|TS|FZ)?(?:RA|DZ|SN|SG|PL|UP)+$/.test(code)) return [];
    return [code.includes('FZ') ? 'freezing' : '', code.includes('RA') ? 'rain' : '',
      code.includes('DZ') ? 'drizzle' : '', code.includes('SN') || code.includes('SG') ? 'snow' : '',
      code.includes('PL') ? 'ice pellets' : ''].filter(Boolean);
  }).join(' ');
}
const output = {};
for (const [code, rows] of Object.entries(JSON.parse(readFileSync(0, 'utf8')))) {
  const wx = rows.map(row => weather(row.raw));
  output[code] = context.computeBlackIce_({
    times: rows.map(row => new Date(row.time)),
    tempF: rows.map(row => degreesF(row.air)),
    dewF: rows.map(row => degreesF(row.dew)),
    windMph: rows.map(row => (row.wind ?? 0) * 2.236936),
    popPct: rows.map(() => 0),
    wx,
    rainFlag: wx.map(value => /rain|shower|drizzle|snow|ice|freezing/.test(value)),
  }).prob;
}
console.log(JSON.stringify(output));
