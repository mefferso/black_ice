import { isPrecipitationOnly } from './time.mjs';

const hour = 3600000;
const time = value => typeof value === 'string' && /(?:Z|[+-]\d\d:\d\d)$/.test(value)
  ? Date.parse(value) : NaN;
const optionalTime = value => value === null || Number.isFinite(time(value));
const optionalNumber = value => value === null || Number.isFinite(value);
const strings = value => Array.isArray(value) && value.every(item => typeof item === 'string');
const surfaces = ['bridge', 'road'];

function validSurface(value) {
  return value && (value.index === null || (Number.isInteger(value.index) && value.index >= 0 && value.index <= 100))
    && strings(value.flags) && strings(value.drivers)
    && ['Unavailable', 'Low', 'Limited'].includes(value.confidence)
    && ['unknown', 'unassessed', 'below_indicator'].includes(value.snow_status)
    && ['pavement_c', 'liquid_mm', 'ice_mm', 'snow_swe_mm'].every(key => optionalNumber(value[key]));
}

function validEpisodes(windows, rows, surface) {
  if (!Array.isArray(windows)) return false;
  // Match the locations of positive runs so an omitted or fabricated window cannot be rendered.
  const runs = [];
  rows.forEach((row, index) => {
    if (!(row[surface].index > 0)) return;
    if (!index || !(rows[index - 1][surface].index > 0)) runs.push([index, index]);
    else runs.at(-1)[1] = index;
  });
  return windows.length === runs.length && windows.every((window, i) => {
    const [first, last] = runs[i];
    const onset = !first ? 'first_sample' : rows[first - 1][surface].index === 0 ? 'bracketed' : 'after_gap';
    const end = last === rows.length - 1 ? 'horizon' : rows[last + 1][surface].index === null ? 'gap' : 'bracketed';
    return window && window.onset_status === onset && window.ending_status === end
      && window.onset_by === rows[first].state_time && window.last_positive === rows[last].state_time
      && (onset !== 'bracketed' || window.onset_after === rows[first].interval_start)
      && (end !== 'bracketed' || window.ending_by === rows[last + 1].state_time);
  });
}

export function validPublication(candidate) {
  const generated = time(candidate?.generated_at);
  if (!candidate || candidate.schema !== 2 || !isPrecipitationOnly(candidate) || !Number.isFinite(generated)
      || !Number.isFinite(candidate.stale_after_hours) || candidate.stale_after_hours <= 0
      || !strings(candidate.readiness?.reasons) || !['review_coverage', 'degraded', 'abstain'].includes(candidate.readiness.status)
      || !Array.isArray(candidate.points) || candidate.points.length !== 30) return false;

  const start = Math.floor(generated / hour) * hour;
  return candidate.points.every(point => {
    const coverage = point?.completeness;
    if (!point || typeof point.name !== 'string' || !Number.isFinite(point.lat) || !Number.isFinite(point.lon)
        || Math.abs(point.lat) > 90 || Math.abs(point.lon) > 180 || !optionalTime(point.ndfd_issued)
        || !Array.isArray(point.antecedent) || !point.antecedent.every(row => row && optionalNumber(row.qpf_mm)
          && (row.qpe_product == null || typeof row.qpe_product === 'string'))
        || !coverage?.antecedent || !optionalTime(coverage.antecedent.freshest_usable)
        || !['thermal', 'hours', 'precipitation'].every(key => Number.isInteger(coverage.antecedent[key]))
        || !Array.isArray(coverage.forecast) || coverage.forecast.length !== 3
        || !coverage.forecast.every(window => window && ['start_lead_h', 'hours', ...surfaces]
          .every(key => Number.isInteger(window[key])))
        || !Array.isArray(point.hours) || point.hours.length !== 72
        || !point.hours.every((row, index) => row && time(row.interval_start) === start + index * hour
          && time(row.state_time) === start + (index + 1) * hour
          && ['air_c', 'dew_c', 'qpf_mm'].every(key => optionalNumber(row[key]))
          && surfaces.every(surface => validSurface(row[surface])))) return false;
    return surfaces.every(surface => validEpisodes(point.episodes?.[surface], point.hours, surface));
  });
}
