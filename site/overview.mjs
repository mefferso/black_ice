import { icingSignal, icingSignals } from './time.mjs';
import { summarizePeriod } from './period.mjs';
import { toInches, formatInches } from './depth.mjs';

// Thermal evidence is not a wetness/ice assessment. Never reclassify unknown
// icing from pavement temperature, including values above freezing.
export function thermalEvidence(point, surface, start, length) {
  const result = {minimumC: null, knownHours: 0, missingHours: 0,
    unknownIceWarmHours: 0, unknownIceColdHours: 0, unknownIceNoTempHours: 0, unavailableRows: 0, atOrBelowHours: 0};
  for (let i = start; i < start + length; i++) {
    const row = point?.hours?.[i]?.[surface];
    const temperature = row?.pavement_c;
    const known = Number.isFinite(temperature);
    if (known) {
      result.knownHours++;
      result.minimumC = result.minimumC === null ? temperature : Math.min(result.minimumC, temperature);
      if (temperature <= 0) result.atOrBelowHours++;
    } else result.missingHours++;
    if (!row) result.unavailableRows++;
    else if (icingSignal(row) === icingSignals.unknown) {
      if (!known) result.unknownIceNoTempHours++;
      else if (temperature <= 0) result.unknownIceColdHours++;
      else result.unknownIceWarmHours++;
    }
  }
  return result;
}

const bands = [
  {label:'≤32°F', color:'#345e9e', ink:'#fff'},
  {label:'>32–40°F', color:'#94c5e5', ink:'#102b3e'},
  {label:'>40–50°F', color:'#e1d6ac', ink:'#102b3e'},
  {label:'>50°F', color:'#e9ba7f', ink:'#102b3e'},
  {label:'Unavailable', color:'#b6b0c8', ink:'#102b3e'},
];
export const thermalBands = bands;
export function thermalBand(c) {
  if (!Number.isFinite(c)) return bands[4];
  if (c <= 0) return bands[0];
  if (c <= 8 / 1.8) return bands[1];
  if (c <= 18 / 1.8) return bands[2];
  return bands[3];
}
export function regionalRows(points, surface, start, length, hour, sort='onset', filter='all') {
  const positive = signal => signal !== icingSignals.none && signal !== icingSignals.unknown;
  const rows = points.map((point,index)=>{
    const summary = summarizePeriod(point,surface,length,start);
    const cells = Array.from({length},(_,offset)=>{
      const absolute = start + offset, row = point.hours[absolute], risk = row?.[surface];
      return {absolute, available:Boolean(risk), signal:risk ? icingSignal(risk) : icingSignals.unknown,
        snow:risk?.snow_status || 'unknown', stateTime:row?.state_time, intervalStart:row?.interval_start};
    });
    const selected = point.hours[hour]?.[surface];
    const selectedSignal = selected ? icingSignal(selected) : icingSignals.unknown;
    return {point,index,summary,cells,selectedSignal,
      rank:selectedSignal === icingSignals.unknown ? 1 : positive(selectedSignal) ? 0 : 2};
  }).filter(({summary})=>filter === 'all' ||
    (filter === 'signals' && summary.anyPositive) ||
    (filter === 'snow' && (summary.snowUnassessedHours || summary.snowUnknownHours)) ||
    (filter === 'unknown' && (summary.unknownHours || summary.boundaryUnknown || !summary.complete)));
  const onset = row => row.summary.anyPositive && row.summary.episodes.length ? Date.parse(row.summary.episodes[0].firstVisible) : Infinity;
  return rows.sort((a,b)=>(sort==='hour' ? a.rank-b.rank : sort==='onset' ? onset(a)-onset(b) : 0) ||
    a.point.name.localeCompare(b.point.name));
}

const phases={rain:'Rain',snow:'Snow',freezing_rain:'Freezing rain',freezing_drizzle:'Freezing drizzle',
  mixed:'Mixed / unresolved phase', unknown:'Phase unresolved', none:'Phase unresolved', sleet:'Sleet'};
export function phaseLabel(row) {
  if (!Number.isFinite(row?.qpf_mm)) return 'QPF unavailable';
  if (row.qpf_mm === 0) return 'No QPF in forecast inputs';
  return (phases[row.phase] || 'Phase unresolved') + ' · ' + formatInches(toInches(row.qpf_mm),3) + ' in';
}
export const chartIndex = (pixel,left,right,length)=>Math.min(length-1,Math.max(0,Math.round((pixel-left)/(right-left)*(length-1))));
