const central = new Intl.DateTimeFormat('en-US', {timeZone: 'America/Chicago', weekday: 'short',
  month: 'short', day: 'numeric', year: 'numeric', hour: 'numeric', minute: '2-digit', timeZoneName: 'short'});

export const categories = {Minimal: '#dce7ee', Low: '#81c5dd', Moderate: '#ffcc66',
  High: '#a8263d', Unknown: '#b6b0c8'};

export const formatTime = iso => central.format(new Date(iso));
export const isStale = (publication, now) => now - Date.parse(publication.generated_at) >
    3600000 * publication.stale_after_hours;

// Keep both date and zone at boundaries, including the repeated fall-back hour.
export const formatInterval = (start, end) => start === end ? formatTime(end)
  : formatTime(start) + ' – ' + formatTime(end);

/** Display mechanism, never calibrated hazard severity. Labels identify the dominant
 * modeled reservoir, not a verified road condition or exclusive water source. */
export const icingSignals = {
  none: {symbol: '0', label: 'No modeled ice signal', color: '#dce7ee'},
  refreeze: {symbol: 'R', label: 'Liquid refreezing dominant', color: '#efb75b'},
  active: {symbol: 'A', label: 'Active icing dominant', color: '#d8b3e4'},
  unspecified: {symbol: 'I', label: 'Ice mechanism unresolved', color: '#ced5e1'},
  unknown: {symbol: '—', label: 'Unknown / incomplete inputs', color: '#b6b0c8'},
};

export function icingSignal(risk) {
  if (!Number.isFinite(risk.index) || risk.mechanism === 'Frost or vapor deposition') return icingSignals.unknown;
  if (risk.index <= 0) return icingSignals.none;
  return ({
    'Residual moisture refreezing': icingSignals.refreeze,
    'Active icing': icingSignals.active,
  })[risk.mechanism] || icingSignals.unspecified;
}

/** Amounts known to the model, not a claim that the pavement was dry. */
export function precipitationEvidence(point, hour) {
  const summarize = rows => rows.reduce((out, r) => {
    if (Number.isFinite(r.qpf_mm)) out.total += r.qpf_mm;
    else out.missing++;
    return out;
  }, {total: 0, missing: 0});
  const antecedent = summarize(point.antecedent || []);
  const forecast = summarize(point.hours.slice(0, hour + 1));
  return {antecedent, forecast, dryInputs: Boolean(point.antecedent?.length) &&
    !antecedent.missing && !forecast.missing && antecedent.total === 0 && forecast.total === 0};
}

/** Do not consume an older vapor-inclusive publication under a precipitation-only display. */
export const isPrecipitationOnly = publication => publication?.icing_scope === 'precipitation_only';

export function forecastStatus(publication, now) {
  const hours = publication?.points?.[0]?.hours;
  if (!hours?.length) return 'unavailable';
  if (now >= Date.parse(hours.at(-1).state_time)) return 'expired';
  return isStale(publication, now) ? 'stale' : 'current';
}

export function defaultForecastHour(publication, now) {
  if (forecastStatus(publication, now) !== 'stale') return 0;
  const hour = publication.points[0].hours.findIndex(row =>
    Date.parse(row.interval_start) <= now && now < Date.parse(row.state_time));
  return Math.max(0, hour);
}
