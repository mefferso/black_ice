/**
 * Freeze-race readout: a display-only derivation from published hourly rows.
 *
 * For one surface, find the first end-of-hour sample at or below freezing,
 * then report how much modeled surface water was present at that sample and
 * how long before it the last precipitation in the tracked inputs ended.
 * No new model state is created; unknown samples stay unknown, and a first
 * cold sample that follows an unknown sample is flagged gap-censored
 * instead of being given a bracket it did not earn.
 *
 * Margin bands are internal water-equivalent millimetres, chosen against
 * the glaze index scale (0.30 mm of frozen water is index 100 if it all
 * froze): <0.01 mm is treated as no film left, <0.10 mm as a thin film
 * whose freezing would score at most the Low range, and >=0.10 mm as a
 * substantial film. The bands describe modeled water, not severity.
 */
export function surfaceRace(point, surface) {
  const rows = Array.isArray(point?.hours) ? point.hours : [];
  const pavements = rows.map(row => row?.[surface]?.pavement_c);
  const finite = pavements.filter(Number.isFinite);
  const minPavementC = finite.length ? Math.min(...finite) : null;
  const base = {surface, minPavementC, crossingAfter: null, crossingBy: null,
                gapBefore: false, filmBeforeMm: null, waterAtCrossingMm: null,
                margin: null, precipEnd: null, dryingWindowHours: null};

  const crossingIndex = pavements.findIndex(value => Number.isFinite(value) && value <= 0);
  if (crossingIndex < 0) {
    return {...base, status: finite.length ? 'no-freeze' : 'unknown'};
  }

  const previous = crossingIndex > 0 ? pavements[crossingIndex - 1] : null;
  const bracketed = Number.isFinite(previous) && previous > 0;
  const status = crossingIndex === 0 ? 'already-frozen' : 'crossed';
  const crossing = rows[crossingIndex][surface] || {};
  const filmBeforeMm = bracketed && Number.isFinite(rows[crossingIndex - 1][surface]?.liquid_mm)
    ? rows[crossingIndex - 1][surface].liquid_mm : null;
  const waterAtCrossingMm = Number.isFinite(crossing.liquid_mm) && Number.isFinite(crossing.ice_mm)
    ? crossing.liquid_mm + crossing.ice_mm : null;
  const margin = waterAtCrossingMm === null ? 'unknown'
    : waterAtCrossingMm < 0.01 ? 'dry'
    : waterAtCrossingMm < 0.10 ? 'thin' : 'substantial';

  // Last precipitation at or before the crossing sample, searching the
  // antecedent record and then the forecast rows up to the crossing.
  let precipEnd = null;
  const scan = [...(point.antecedent || []).map(row => ({end: row.interval_end, qpf: row.qpf_mm})),
                ...rows.slice(0, crossingIndex + 1).map(row => ({end: row.state_time, qpf: row.qpf_mm}))];
  for (const row of scan) if (Number.isFinite(row.qpf) && row.qpf > 0) precipEnd = row.end;
  const crossingBy = rows[crossingIndex].state_time;
  const dryingWindowHours = precipEnd
    ? Math.round((Date.parse(crossingBy) - Date.parse(precipEnd)) / 3600000) : null;

  return {...base, status, crossingBy, dryingWindowHours, precipEnd, margin,
          filmBeforeMm, waterAtCrossingMm,
          crossingAfter: bracketed ? rows[crossingIndex - 1].state_time : null,
          gapBefore: crossingIndex > 0 && !bracketed};
}

export function freezeRace(point) {
  return ['bridge', 'road'].map(surface => surfaceRace(point, surface));
}
