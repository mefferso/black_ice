const HOUR = 3600000;

/**
 * Aggregate an exact, contiguous block of published hourly rows for display.
 * periodHours is never silently shortened: missing tail rows make the period
 * incomplete, while known signals and unknown hours remain separately visible.
 */
export function summarizePeriod(point, surface, periodHours, startIndex = 0) {
  if (![24, 48, 72].includes(periodHours)) throw new RangeError('Period must be 24, 48, or 72 hours');
  const rows = Array.isArray(point?.hours) ? point.hours : [];
  const safeStart = Number.isInteger(startIndex) && startIndex >= 0 ? startIndex : 0;
  const selected = rows.slice(safeStart, safeStart + periodHours);
  const startMs = selected.length ? Date.parse(selected[0].interval_start) : NaN;
  const contiguous = Number.isFinite(startMs) && selected.every((row, offset) =>
    Date.parse(row.interval_start) === startMs + offset * HOUR &&
    Date.parse(row.state_time) === startMs + (offset + 1) * HOUR);
  const complete = selected.length === periodHours && contiguous;
  const expectedEnd = Number.isFinite(startMs) ? new Date(startMs + periodHours * HOUR).toISOString() : null;
  const knownRows = selected.filter(row => Number.isFinite(row?.[surface]?.index));
  const positiveRows = selected.filter(row => row?.[surface]?.index > 0);
  const unknownHours = periodHours - knownRows.length;
  const temperatures = selected.map(row => row?.[surface]?.pavement_c).filter(Number.isFinite);
  const snowUnassessedHours = selected.filter(row => row?.[surface]?.snow_status === 'unassessed').length;
  const snowUnknownHours = selected.filter(row => row?.[surface]?.snow_status === 'unknown').length;

  const episodes = [];
  for (let first = 0; first < rows.length;) {
    if (!(rows[first]?.[surface]?.index > 0)) { first++; continue; }
    let last = first;
    while (last + 1 < rows.length && rows[last + 1]?.[surface]?.index > 0) last++;
    const periodLastIndex = safeStart + periodHours - 1;
    const visibleFirst = Math.max(first, safeStart);
    const visibleLast = Math.min(last, periodLastIndex, rows.length - 1);
    if (visibleFirst <= visibleLast) {
      const prior = first > 0 ? rows[first - 1]?.[surface]?.index : undefined;
      const onsetStatus = first === 0 ? 'first_sample' : prior === 0 ? 'bracketed' : 'after_gap';
      const next = last + 1 < rows.length ? rows[last + 1] : null;
      const fullEndingStatus = !next ? 'horizon' : next[surface].index === null ? 'gap' : 'bracketed';
      let periodEndingStatus;
      let endingBy = null;
      if (last < periodLastIndex) {
        periodEndingStatus = fullEndingStatus;
        if (fullEndingStatus === 'bracketed') endingBy = next.state_time;
      } else if (!complete && visibleLast === selected.length - 1 + safeStart) {
        periodEndingStatus = 'incomplete_tail';
      } else if (last > periodLastIndex) {
        periodEndingStatus = 'continues_after_period';
      } else if (fullEndingStatus === 'bracketed') {
        periodEndingStatus = 'after_period';
        endingBy = next.state_time;
      } else if (fullEndingStatus === 'gap') {
        periodEndingStatus = 'gap_after_period';
      } else {
        periodEndingStatus = 'horizon';
      }
      episodes.push({
        onsetStatus,
        onsetAfter: onsetStatus === 'bracketed' ? rows[first].interval_start : null,
        onsetBy: rows[first].state_time,
        firstVisible: rows[visibleFirst].state_time,
        lastVisible: rows[visibleLast].state_time,
        positiveHours: visibleLast - visibleFirst + 1,
        fullForecastLastPositive: rows[last].state_time,
        endingStatus: periodEndingStatus,
        fullEndingStatus,
        endingBy,
      });
    }
    first = last + 1;
  }

  const anyPositive = positiveRows.length > 0;
  const classification = !complete ? 'incomplete-period' : anyPositive
    ? unknownHours ? 'positive-incomplete' : 'positive'
    : unknownHours ? 'unknown' : 'none';
  return {
    surface,
    periodHours,
    startIndex: safeStart,
    start: Number.isFinite(startMs) ? new Date(startMs).toISOString() : null,
    end: expectedEnd,
    availableEnd: selected.length ? selected.at(-1).state_time : null,
    complete,
    contiguous,
    availableHours: selected.length,
    expectedHours: periodHours,
    knownHours: knownRows.length,
    unknownHours,
    positiveHours: positiveRows.length,
    anyPositive,
    classification,
    minPavementC: temperatures.length ? Math.min(...temperatures) : null,
    temperatureHours: temperatures.length,
    snowUnassessedHours,
    snowUnknownHours,
    episodes,
  };
}
