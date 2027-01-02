import { validPublication } from './publication.mjs';
import { formatTime, formatInterval, forecastStatus, defaultForecastHour, icingSignals, icingSignal, precipitationEvidence } from './time.mjs';
import { toInches, formatInches, waterAxisTicks } from './depth.mjs';
import { summarizePeriod } from './period.mjs';
import { freezeRace } from './freezerace.mjs';
import { addGeographicReferences } from './geography.mjs';
import { thermalEvidence, thermalBand, thermalBands, regionalRows, phaseLabel, chartIndex } from './overview.mjs';

const $ = id => document.getElementById(id);
const show = (value, precision = 0) => Number.isFinite(value) ? value.toFixed(precision) : '—';
const depth = millimeters => formatInches(toInches(millimeters));
const depthWithUnit = millimeters => Number.isFinite(millimeters)
  ? depth(millimeters) + ' in' : '—';
const fahrenheit = value => Number.isFinite(value) ? value * 1.8 + 32 : null;
let forecast, map, markerLayer, light, dark, bounds, timer;
let hour = 0;
let manualHour = false;
let refreshFailed = false;
let selected = 0;
let surface = 'bridge';
let mapMode = 'period';
let mapLayer = 'icing';
let chartLength = 72;
let chartDraws = [];
let chartHover = null;
let timelineSort = 'onset', timelineFilter = 'all';
let periodHours = 24;
let periodStartIndex = 0;
let forecastState = 'unavailable';

function element(tag, text, parent) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (parent) parent.append(node);
  return node;
}

function setupMap() {
  if (!window.L) return;
  map = L.map('map', {scrollWheelZoom: false, keyboard: false}).setView([30.3, -90.3], 8);
  const tiles = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png';
  const options = {
    attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a> · <a href="https://www.openstreetmap.org/fixthemap">Report a map issue</a>',
    maxZoom: 19,
  };
  light = L.tileLayer(tiles, options).addTo(map);
  // Reuse the same key-free tiles in dark mode; transform only the basemap,
  // never the forecast markers or legend.
  dark = L.tileLayer(tiles, options);
  dark.on('add', () => {
    const container = dark.getContainer();
    if (container) container.style.filter = 'invert(100%) hue-rotate(180deg) brightness(90%) contrast(90%)';
  });
  const references = addGeographicReferences(map);
  L.control.layers({'Light map': light, 'Dark map': dark}, {
    'Interstates (reference)': references.interstates,
    'Bridge names (reference only)': references.crossings,
  }).addTo(map);
  markerLayer = L.layerGroup().addTo(map);
  new ResizeObserver(() => map.invalidateSize({debounceMoveend: true})).observe($('map'));
  map.on('zoomend', () => { if (forecast) drawMarkers(); });
}

function fitMap() {
  map.invalidateSize();
  map.fitBounds(bounds);
}

function setValidInterval(interval) {
  if (mapMode === 'period') {
    $('valid').textContent = forecastStatus(forecast, Date.now()) === 'expired'
      ? 'Expired forecast · no future period guidance' : `Regional ${periodHours}-hour period summary`;
    return;
  }
  const historical = forecastStatus(forecast, Date.now()) === 'expired' ? 'Historical forecast · ' : '';
  $('valid').textContent = `${historical}${interval} · Surface estimates at interval end`;
}

function updateModeControls() {
  const period = mapMode === 'period';
  $('hour-controls').hidden = period;
  $('period-length-label').hidden = !period;
  $('map-layer-label').hidden = !period;
  $('map-layer').value = mapLayer;
  $('period-range').hidden = !period;
  $('forecast-heading').textContent = period ? (mapLayer === 'temperature' ? 'Minimum estimated surface temperature' : 'Regional forecast-period map') : 'Hourly point forecasts';
  $('summary-heading').textContent = period ? 'Regional period coverage' : 'Modeled mechanisms this hour';
  $('map-mode').value = mapMode;
  $('period-length').value = String(periodHours);
}

function updatePeriodRange() {
  if (!forecast || mapMode !== 'period') return;
  if (forecastStatus(forecast, Date.now()) === 'expired') {
    $('period-range').textContent = 'Expired · historical period only · no future guidance. Switch to Hourly for historical samples.';
    return;
  }
  const summary = periodFor(forecast.points[0]);
  if (!summary.start || !summary.end) {
    $('period-range').textContent = `Incomplete forecast horizon · cannot form the requested ${periodHours}-hour period.`;
    return;
  }
  const range = formatInterval(summary.start, summary.end);
  $('period-range').textContent = summary.complete
    ? `Forecast period: ${range} · ${summary.expectedHours}/${summary.expectedHours} contiguous hourly intervals`
    : `Forecast period: ${range} · ${summary.availableHours}/${summary.expectedHours} hourly rows available; period incomplete, not shortened`;
}

function drawLegend() {
  const legend = $('legend');
  legend.replaceChildren();
  if (mapMode === 'period' && mapLayer === 'temperature') {
    for (const band of thermalBands) {
      const item = element('li',undefined,legend);
      const marker = element('span','',item);
      marker.className = 'legend-marker';
      marker.style.backgroundColor=band.color;
      item.append(band.label);
    }
    element('li','? · Icing state unresolved / partial · + positive icing sample · H expired',legend);
    element('li','Thermal estimates only (minimum of in-period hourly endpoints; boundary excluded), not road safety or icing classification. ? may accompany a warm estimate.',legend);
    return;
  }
  if (mapMode === 'period') {
    for (const [symbol, label, color] of [
      ['+', 'Positive modeled icing signal in period', '#81c5dd'],
      ['0', 'No modeled signal in a fully known period', '#dce7ee'],
      ['?', 'Unknown conditions or incomplete period', '#b6b0c8'],
      ['S', 'Modeled snow · road hazard unassessed', '#f5efff'],
      ['U', 'Snow status unknown', '#fff7d1'],
      ['H', 'Expired · historical period only', '#e3e8eb'],
    ]) {
      const item = element('li', undefined, legend);
      const marker = element('span', symbol, item);
      marker.className = 'legend-marker';
      marker.style.backgroundColor = color;
      item.append(` · ${label}`);
    }
    return;
  }
  for (const {label, color, symbol} of Object.values(icingSignals)) {
    const item = element('li', undefined, legend);
    const dot = element('span', symbol, item);
    dot.className = 'dot';
    dot.style.backgroundColor = color;
    item.append(` · ${label}`);
  }
  element('li', 'S · Modeled snow hazard unassessed', legend).className = 'snow-notice';
}

function updateClock() {
  if (!forecast) return;
  const now = Date.now();
  const status = forecastStatus(forecast, now);
  const statusChanged = status !== forecastState;
  forecastState = status;
  const current = status === 'expired' ? periodStartIndex : defaultForecastHour(forecast, now);
  const periodMoved = status !== 'expired' && current !== periodStartIndex;
  let changed = false;
  if (status !== 'expired' && !manualHour && current !== hour) {
    hour = current;
    changed = true;
  }
  if (status !== 'expired') periodStartIndex = current;
  if (changed || periodMoved || statusChanged) render();
  const row = forecast.points[selected].hours[hour];
  setValidInterval(formatInterval(row.interval_start, row.state_time));
  updatePeriodRange();
  setFreshness();
}

function setFreshness() {
  const status = {expired: 'Expired · Historical guidance only', stale: 'Stale'}[forecastStatus(forecast, Date.now())];
  const coverage = forecast.readiness.status === 'abstain' ? 'Insufficient regional data' :
    forecast.readiness.status === 'degraded' ? 'Partial coverage' : null;
  $('notice').textContent = ['Updated ' + formatTime(forecast.generated_at), status, coverage,
    refreshFailed ? 'Update failed · Showing last valid forecast' : null]
    .filter(Boolean).join(' · ');
  $('notice').title = forecast.readiness.reasons.join(' · ');
}

function periodFor(point) {
  if (forecastStatus(forecast, Date.now()) === 'expired') {
    return {classification: 'expired', complete: false, anyPositive: false, unknownHours: 0,
      positiveHours: 0, expectedHours: periodHours, availableHours: 0, episodes: [],
      minPavementC: null, temperatureHours: 0, snowUnassessedHours: 0, snowUnknownHours: 0};
  }
  return summarizePeriod(point, surface, periodHours, periodStartIndex);
}

function periodMarker(point, summary, selectedPoint) {
  const positive = row => {
    const signal = icingSignal(row[surface]);
    return signal !== icingSignals.none && signal !== icingSignals.unknown;
  };
  const firstPositive = summary.classification === 'expired' ? null :
    point.hours.slice(summary.startIndex - Number(summary.carryIn), summary.startIndex + summary.periodHours)
      .find(positive);
  const node = element('span', summary.classification === 'expired' ? 'H' : summary.anyPositive ? '+' :
    summary.classification === 'none' ? '0' : '?');
  node.className = `marker period-marker ${selectedPoint ? 'selected' : ''}`;
  node.style.backgroundColor = summary.classification === 'expired' ? '#e3e8eb' : summary.anyPositive
    ? '#81c5dd' : summary.classification === 'none' ? '#dce7ee' : '#b6b0c8';
  node.style.height = node.style.width = '25px';
  if (summary.anyPositive && (summary.unknownHours || summary.boundaryUnknown || summary.classification === 'incomplete-period')) {
    element('span', '?', node).className = 'period-unknown-badge';
  }
  if (summary.snowUnassessedHours) element('span', 'S', node).className = 'snow-badge';
  if (summary.snowUnknownHours) element('span', 'U', node).className = 'period-snow-unknown-badge';
  const status = summary.classification === 'expired' ? 'Expired forecast · no future period guidance' :
    summary.anyPositive ? `Positive modeled icing signal in period · ${summary.positiveHours} positive in-period samples` :
      summary.classification === 'none' ? 'No modeled icing signal in fully known period' :
        `Unknown or incomplete period · ${summary.unknownHours} unknown hours`;
  const range = summary.start && summary.end ? ` · ${formatInterval(summary.start, summary.end)}` : '';
  const boundary = summary.boundaryUnknown ? ' · Boundary state unknown' : '';
  const coverage = summary.unknownHours ? ` · ${summary.unknownHours} hours unknown or unavailable` : '';
  const minimum = Number.isFinite(summary.minPavementC)
    ? ` · Minimum estimated surface ${show(fahrenheit(summary.minPavementC), 1)} °F` : '';
  const snow = summary.snowUnassessedHours ? ` · Snow hazard unassessed in ${summary.snowUnassessedHours} hours` : '';
  const snowUnknown = summary.snowUnknownHours ? ` · Snow status unknown in ${summary.snowUnknownHours} hours` : '';
  const mechanism = firstPositive ? ` · First signal: ${icingSignal(firstPositive[surface]).label}` : '';
  const firstEpisode = summary.episodes[0];
  const onset = !firstEpisode ? '' : firstEpisode.carryIn ? ' · Signal already present at period start' : firstEpisode.onsetStatus === 'bracketed'
    ? ` · Earliest onset bracket ${formatInterval(firstEpisode.onsetAfter, firstEpisode.onsetBy)}`
    : firstEpisode.onsetStatus === 'after_gap'
      ? ' · Earliest onset censored by an unknown-data gap'
      : Date.parse(firstEpisode.onsetBy) < Date.parse(summary.start)
        ? ' · Signal already present at period start' : ' · Onset left-censored at first forecast sample';
  const ending = !firstEpisode ? '' : firstEpisode.endingStatus === 'bracketed'
    ? ` · Modeled return to zero within ${formatInterval(firstEpisode.lastVisible, firstEpisode.endingBy)}`
    : firstEpisode.endingStatus === 'gap' || firstEpisode.endingStatus === 'gap_after_period'
      ? ' · Ending censored by unknown data' : firstEpisode.endingStatus === 'horizon'
        ? ' · Ending right-censored at forecast horizon' : ` · ${firstEpisode.positiveHours} positive in-period samples; ${firstEpisode.endingStatus.replaceAll('_', ' ')}`;
  const episodeCount = summary.episodes.length > 1 ? ` · ${summary.episodes.length} modeled episodes` : '';
  return {node, title: `${point.name} · ${status}${range}${coverage}${boundary}${minimum}${snow}${snowUnknown}${mechanism}${onset}${ending}${episodeCount}`};
}

function thermalMarker(point, summary, selectedPoint) {
  if (summary.classification === 'expired') return periodMarker(point,summary,selectedPoint);
  const thermal = thermalEvidence(point, surface, summary.startIndex, summary.periodHours);
  const band = thermalBand(thermal.minimumC);
  const temp = thermal.minimumC === null ? '—' : show(fahrenheit(thermal.minimumC), 0);
  const node = element('span',temp);
  node.className = `marker thermal-marker ${selectedPoint ? 'selected' : ''}`;
  node.dataset.icing = summary.classification;
  node.style.backgroundColor = band.color;
  node.style.color = band.ink;
  node.style.height = '25px';
  node.style.width = '30px';
  if (summary.anyPositive) {
    element('span','+',node).className='thermal-positive-badge';
  }
  if (summary.unknownHours || summary.boundaryUnknown || !summary.complete || thermal.missingHours) {
    element('span','?',node).className='period-unknown-badge';
  }
  if (summary.snowUnassessedHours) element('span','S',node).className='snow-badge';
  if (summary.snowUnknownHours) element('span','U',node).className='period-snow-unknown-badge';
  const minText = thermal.minimumC === null ? 'Unavailable' : show(fahrenheit(thermal.minimumC),1)+' °F';
  const status = summary.anyPositive ? 'Positive modeled icing sample' : summary.classification === 'none'
    ? 'No modeled icing signal in fully known period' : 'Unknown or incomplete icing state';
  return {node,title:`${point.name} · Minimum estimated ${surface} temperature at in-period hourly endpoints: ${minText} · ${thermal.knownHours}/${summary.periodHours} temperatures available · ${band.label} · ${status} · ${summary.unknownHours} icing hours unresolved · thermal estimates are not pavement observations or an all-clear`};
}

const anchorNames = new Set(['Baton Rouge','McComb','Hammond','New Orleans','Gulfport','Houma','Bogalusa','Slidell','Pascagoula','New Roads']);
function drawMarkers() {
  if (!markerLayer) return;
  markerLayer.clearLayers();
  forecast.points.forEach((point, index) => {
    let node, title;
    if (mapMode === 'period') {
      ({node, title} = (mapLayer === 'temperature' ? thermalMarker : periodMarker)(point, periodFor(point), index === selected));
    } else {
      const risk = point.hours[hour][surface];
      const signal = icingSignal(risk);
      node = element('span', signal.symbol);
      node.className = `marker ${index === selected ? 'selected' : ''}`;
      node.style.backgroundColor = signal.color;
      node.style.height = node.style.width = '25px';
      const snow = risk.snow_status === 'unassessed';
      if (snow) element('span', 'S', node).className = 'snow-badge';
      title = `${point.name} · ${signal.label}${risk.confidence === 'Low' ? ' · Low confidence' : ''}${snow ? ' · Snow hazard unassessed' : ''}`;
    }
    const marker = L.marker([point.lat, point.lon], {
      icon: L.divIcon({html: node, className: '', iconSize: [mapMode === 'period' && mapLayer === 'temperature' ? 30 : 25, 25], iconAnchor: [12, 12]}),
      title, alt: title, zIndexOffset: index === selected ? 1000 : 0,
    }).addTo(markerLayer).on('click', () => choosePoint(index));
    const anchor = point.name.split(',')[0];
    // Recognizable geographic anchors from existing point names, not fictitious
    // road/deck metadata. On mobile keep the basemap unobstructed at overview zoom.
    if (anchorNames.has(anchor) && map.getZoom() >= (innerWidth < 600 ? 9 : 8)) {
      marker.bindTooltip(element('span',anchor), {permanent:true,direction:'top',offset:[0,-12],className:'map-anchor',opacity:1});
    }
  });
}

function drawHourlyDetails(point, row) {
  const parent = $('hour-detail');
  parent.replaceChildren();
  const risk = row[surface];
  const signal = icingSignal(risk);
  const header = element('h3', signal.label, parent);
  header.style.borderLeft = `.28rem solid ${signal.color}`;
  header.style.paddingLeft = '.45rem';
  if (risk.snow_status === 'unassessed') {
    element('p', 'Modeled snow present · Snow and compacted-snow roadway hazards unassessed', parent)
      .className = 'snow-notice';
  }
  const values = element('dl', undefined, parent);
  values.className = 'key-value';
  for (const [label, value] of [
    ['Estimated surface', show(fahrenheit(risk.pavement_c)) + ' °F'], ['Forecast air', show(fahrenheit(row.air_c)) + ' °F'],
    ['Forecast dewpoint', show(fahrenheit(row.dew_c)) + ' °F'], ['Hourly QPF', depthWithUnit(row.qpf_mm)],
    ['Forecast precipitation phase', phaseLabel(row)],
    ['Liquid film (modeled)', depthWithUnit(risk.liquid_mm)], ['Total modeled frozen water', depthWithUnit(risk.ice_mm)],
    ['Snow water equivalent', depthWithUnit(risk.snow_swe_mm)], ['Confidence', risk.confidence],
  ]) {
    const group = element('div', undefined, values);
    element('dt', label, group);
    element('dd', value, group);
  }
  const evidence = precipitationEvidence(point, hour);
  const amount = ({total, missing}) => `${depthWithUnit(total)}${missing ? ` known · ${missing} missing hours` : ''}`;
  const products = new Set((point.antecedent || []).filter(row => Number.isFinite(row.qpf_mm))
    .map(row => row.qpe_product?.startsWith('MultiSensor') ? 'MRMS' :
      row.qpe_product === 'METAR one-hour amount' ? 'METAR' : 'source unavailable'));
  const sources = products.size ? ` (${[...products].join(' + ')})` : '';
  element('p', `Prior ${point.antecedent?.length || 0} h precipitation${sources}: ${amount(evidence.antecedent)} · Forecast QPF through selected hour: ${amount(evidence.forecast)}`, parent).className = 'muted';
  if (evidence.dryInputs) element('p', 'No precipitation in tracked inputs; older residual moisture is not ruled out.', parent);
  if (![icingSignals.none, icingSignals.unknown].includes(signal)) element('p', 'Precipitation-derived icing signal; severity is not calibrated.', parent).className = 'muted';
  element('p', risk.drivers.join(' · '), parent);
  if (risk.flags.length) element('p', risk.flags.join(' · '), parent).className = 'muted';
  element('p', point.ndfd_issued ? 'NDFD issued ' + formatTime(point.ndfd_issued) : 'NDFD issue unavailable', parent)
    .className = 'muted';

  const {antecedent, forecast: coverage} = point.completeness;
  element('p', `Antecedent observations ${antecedent.thermal}/${antecedent.hours} thermal, ${antecedent.precipitation}/${antecedent.hours} precipitation · Latest usable ${antecedent.freshest_usable ? formatTime(antecedent.freshest_usable) : 'unavailable'}`, parent)
    .className = 'muted';
  element('p', 'Scored hours by 24-hour forecast window · ' +
    coverage.map(window => `${window.start_lead_h}–${window.start_lead_h + 24}h ${window[surface]}/${window.hours}`).join(' · '), parent)
    .className = 'muted';

  const episodes = $('episodes');
  episodes.replaceChildren();
  element('h3', 'Possible frozen-surface timing', episodes);
  // Derive display windows with the same defensive mechanism guard as the
  // period view; the archived raw publication and its validation are unchanged.
  const displayed = summarizePeriod(point, surface, 72);
  const windows = displayed.episodes.map(episode => ({
    onset_status: episode.onsetStatus, onset_after: episode.onsetAfter,
    onset_by: episode.onsetBy, last_positive: episode.fullForecastLastPositive,
    ending_status: episode.fullEndingStatus, ending_by: episode.endingBy,
  }));
  const missing = displayed.unknownHours;
  if (missing) element('p', `${missing} unknown hours · Gaps may conceal onset or dissipation`, episodes)
    .className = 'muted';
  if (forecast.readiness.status === 'abstain') {
    element('p', 'Insufficient regional coverage. Treat these location windows as partial evidence.', episodes);
  }
  if (!windows.length) element('p', 'No positive modeled ice window in available estimates (not an all-clear)', episodes);
  for (const window of windows) {
    const group = element('div', undefined, episodes);
    group.className = 'episode';
    const onset = window.onset_status === 'bracketed'
      ? 'Possible onset within ' + formatInterval(window.onset_after, window.onset_by)
      : window.onset_status === 'first_sample'
        ? 'Frozen water could already be present · First modeled signal by ' + formatTime(window.onset_by)
        : 'Onset unknown across data gap · Frozen water could already be present by ' + formatTime(window.onset_by);
    const ending = window.ending_status === 'bracketed'
      ? 'Potential dissipation within ' + formatInterval(window.last_positive, window.ending_by)
      : window.ending_status === 'gap'
        ? 'Dissipation unresolved across data gap'
        : 'Frozen water could persist beyond the forecast';
    element('p', onset, group);
    element('p', 'Positive samples ' + formatInterval(window.onset_by, window.last_positive), group);
    const samples = point.hours.filter(r => Date.parse(r.state_time) >= Date.parse(window.onset_by) && Date.parse(r.state_time) <= Date.parse(window.last_positive)).filter(r => ![icingSignals.none, icingSignals.unknown].includes(icingSignal(r[surface])));
    const mechanisms = [...new Set(samples.map(r => icingSignal(r[surface]).label))];
    if (mechanisms.length) element('p', 'Modeled during window: ' + mechanisms.join(' · '), group);
    const masses = samples.map(r => r[surface].ice_mm).filter(Number.isFinite);
    if (masses.length) element('p', `Peak modeled frozen water ${depthWithUnit(Math.max(...masses))} water equivalent`, group);
    element('p', ending, group);
  }
}

function periodStatusText(summary) {
  if (summary.classification === 'expired') return 'Expired forecast · historical period only · no future period guidance';
  if (summary.classification === 'incomplete-period') {
    return `Incomplete ${summary.expectedHours}-hour forecast period · ${summary.availableHours} hourly rows available`;
  }
  if (summary.classification === 'positive-incomplete') {
    return `Positive modeled icing signal present · ${summary.unknownHours} of ${summary.expectedHours} hours unknown or incomplete${summary.boundaryUnknown ? ' · Boundary state unknown' : ''}`;
  }
  if (summary.classification === 'positive') return 'Positive modeled icing signal within selected period';
  if (summary.classification === 'unknown') {
    return `Unknown conditions · no positive signal resolved · ${summary.unknownHours} of ${summary.expectedHours} hours unknown${summary.boundaryUnknown ? ' · Boundary state unknown' : ''}`;
  }
  return 'No modeled icing signal in this fully known period · not an all-clear';
}

function drawPeriodDetails(point) {
  const summary = periodFor(point);
  const parent = $('hour-detail');
  parent.replaceChildren();
  const heading = element('h3', periodStatusText(summary), parent);
  heading.className = `period-status ${summary.anyPositive ? 'period-positive' : ''}`;
  if (summary.classification === 'expired') {
    element('p', 'The issued forecast horizon has ended. Switch to Hourly to inspect historical samples; these intervals are not shown as future guidance.', parent);
    $('episodes').replaceChildren();
    return;
  }
  if (summary.start && summary.end) {
    element('p', `Requested period: ${formatInterval(summary.start, summary.end)}`, parent).className = 'muted';
  }
  if (summary.classification === 'incomplete-period') {
    const reason = !summary.contiguous && summary.availableHours === summary.expectedHours
      ? 'Published rows are not a contiguous hourly period.'
      : `Only ${summary.availableHours} of ${summary.expectedHours} hourly rows are available. The requested period is not shortened.`;
    element('p', reason, parent).className = 'period-warning';
    if (summary.availableEnd) element('p', `Available rows end at ${formatTime(summary.availableEnd)}.`, parent).className = 'muted';
  } else if (summary.unknownHours) {
    element('p', `${summary.unknownHours} of ${summary.expectedHours} hours have unknown modeled conditions; known positive signals are still shown.`, parent)
      .className = 'period-warning';
  } else {
    element('p', `${summary.knownHours} of ${summary.expectedHours} hourly ice-index samples are known.`, parent).className = 'muted';
  }
  if (summary.carryIn) element('p', 'Positive modeled sample at the period start (carry-in); not evidence of continuous icing or conditions now.', parent);
  if (summary.boundaryUnknown) element('p', 'Model state at the period boundary is unknown.', parent).className = 'period-warning';
  const minimum = Number.isFinite(summary.minPavementC)
    ? `${show(fahrenheit(summary.minPavementC), 1)} °F from ${summary.temperatureHours}/${summary.expectedHours} available surface-temperature hours`
    : 'Unavailable';
  const values = element('dl', undefined, parent);
  values.className = 'key-value';
  element('dt', 'Minimum estimated surface temperature', values);
  element('dd', minimum, values);
  const thermal = thermalEvidence(point,surface,summary.startIndex,summary.periodHours);
  if (thermal.unknownIceWarmHours || thermal.unknownIceColdHours || thermal.unknownIceNoTempHours) {
    element('p',`Within available rows with unresolved ice index, estimated surface temperature is above freezing in ${thermal.unknownIceWarmHours}, at or below freezing in ${thermal.unknownIceColdHours}, and unavailable in ${thermal.unknownIceNoTempHours}.${thermal.unavailableRows ? " "+thermal.unavailableRows+" requested hourly rows unavailable." : ""} Thermal estimates do not resolve unknown moisture/ice history.`,parent).className='muted';
  }
  if (summary.snowUnassessedHours) {
    element('p', `Modeled snow present in ${summary.snowUnassessedHours} hours · snow and compacted-snow hazards remain unassessed.`, parent)
      .className = 'snow-notice';
  }
  if (summary.snowUnknownHours) {
    element('p', `Snow status unknown in ${summary.snowUnknownHours} available hours.`, parent).className = 'period-warning';
  }

  const episodes = $('episodes');
  episodes.replaceChildren();
  element('h3', 'Modeled signal timing and persistence', episodes);
  if (!summary.episodes.length) {
    element('p', (summary.unknownHours || summary.boundaryUnknown)
      ? 'No positive modeled signal was resolved in known samples; unknown hours may conceal an episode.'
      : 'No positive modeled icing signal occurs in this period. This is not a statement that pavement is dry or safe.', episodes);
    return;
  }
  summary.episodes.forEach((episode, index) => {
    const group = element('div', undefined, episodes);
    group.className = 'episode';
    element('h4', `Episode ${index + 1}`, group);
    let onset;
    if (episode.carryIn) {
      onset = `Signal already present at period start · earlier onset ${episode.onsetStatus === 'bracketed'
        ? 'bracketed within ' + formatInterval(episode.onsetAfter, episode.onsetBy)
        : 'censored (' + (episode.onsetStatus === 'after_gap' ? 'preceding data gap' : 'forecast began with a positive sample') + ')'}`;
    } else if (episode.onsetStatus === 'bracketed') {
      onset = `Possible onset within ${formatInterval(episode.onsetAfter, episode.onsetBy)}`;
    } else if (episode.onsetStatus === 'after_gap') {
      onset = `Onset censored across an unknown-data gap · first positive sample ${formatTime(episode.onsetBy)}`;
    } else {
      onset = `Onset left-censored · positive at the first forecast sample ${formatTime(episode.onsetBy)}`;
    }
    element('p', onset, group);
    element('p', episode.carryIn
      ? `Positive boundary sample ${formatTime(episode.firstVisible)} · ${episode.positiveHours} positive in-period hourly samples${episode.positiveHours ? ' through ' + formatTime(episode.lastVisible) : ''}`
      : `Positive modeled samples ${formatInterval(episode.firstVisible, episode.lastVisible)} · ${episode.positiveHours} hourly samples in this period`, group);
    const signals = point.hours.slice(summary.startIndex - Number(episode.carryIn), summary.startIndex + periodHours)
      .filter(row => Date.parse(row.state_time) >= Date.parse(episode.firstVisible) &&
        Date.parse(row.state_time) <= Date.parse(episode.lastVisible) &&
        ![icingSignals.none, icingSignals.unknown].includes(icingSignal(row[surface])))
      .map(row => icingSignal(row[surface]).label);
    const mechanisms = [...new Set(signals)];
    if (mechanisms.length) element('p', `Modeled mechanism: ${mechanisms.join(' · ')}`, group);
    const endingText = {
      bracketed: `Modeled return to zero within ${formatInterval(episode.lastVisible, episode.endingBy)}`,
      gap: `Ending censored by an unknown-data gap after ${formatTime(episode.lastVisible)}`,
      after_period: `Positive through period end · modeled return to zero after the selected period at ${formatTime(episode.endingBy)}`,
      gap_after_period: 'Positive through period end · later ending censored by an unknown-data gap',
      continues_after_period: 'Positive signal continues beyond this period · later ending is outside this summary',
      horizon: 'Positive signal reaches the end of the forecast horizon · ending right-censored',
      incomplete_tail: 'Positive at the last available row · incomplete period tail leaves ending unknown',
    }[episode.endingStatus];
    element('p', endingText, group);
  });
}

function drawFreezeRace(point) {
  const parent = $('freeze-race');
  parent.replaceChildren();
  if (!point || forecastState === 'expired') return;
  element('h3', 'Freeze race — wet pavement vs. freezing', parent);
  const labels = {bridge: 'Bridge', road: 'Road'};
  for (const race of freezeRace(point)) {
    const line = element('p', undefined, parent);
    const name = labels[race.surface] + ' — ';
    if (race.status === 'unknown') {
      line.textContent = name + 'surface temperature unavailable in this forecast';
    } else if (race.status === 'no-freeze') {
      line.textContent = name + `pavement stays above freezing (minimum ${show(fahrenheit(race.minPavementC), 1)} °F)`;
    } else {
      const when = race.status === 'already-frozen'
        ? 'already at or below freezing at the first forecast sample ' + formatTime(race.crossingBy)
        : race.gapBefore
          ? 'first at/below-freezing sample ' + formatTime(race.crossingBy) + ' · crossing bracket censored by an unknown sample before it'
          : 'pavement reaches freezing between ' + formatInterval(race.crossingAfter, race.crossingBy);
      const water = race.margin === 'unknown'
        ? 'modeled water at the crossing is unresolved'
        : race.margin === 'dry'
          ? `crosses dry — no modeled film left (${depthWithUnit(race.waterAtCrossingMm)} water at the crossing sample)`
          : `${depthWithUnit(race.waterAtCrossingMm)} of modeled water at the crossing sample — ` +
            (race.margin === 'thin' ? 'thin film left, a marginal call' : 'substantial film left');
      const drying = race.precipEnd
        ? ` · last precipitation in tracked inputs ended ${formatTime(race.precipEnd)} · ${race.dryingWindowHours} h drying window`
        : ' · no precipitation in tracked inputs before the crossing';
      line.textContent = name + when + ' · ' + water + drying;
    }
  }
  element('p', 'Derived from the modeled hourly film and pavement estimates above; not measured pavement conditions.', parent)
    .className = 'muted';
}

function drawDetails(point, row) {
  if (mapMode === 'period') drawPeriodDetails(point);
  else drawHourlyDetails(point, row);
  drawFreezeRace(point);
}

function drawSummary() {
  $('summary-cards').replaceChildren();
  $('quick-summary').textContent='';
  $('unknown-list').replaceChildren();
  $('unknown-details').hidden = true;
  $('thermal-evidence').textContent = '';
  if (mapMode === 'period') {
    const summaries = forecast.points.map(point => periodFor(point));
    const positives = summaries.filter(summary => summary.anyPositive);
    const positiveIncomplete = positives.filter(summary => summary.unknownHours || summary.boundaryUnknown || !summary.complete).length;
    const none = summaries.filter(summary => summary.classification === 'none').length;
    const unresolved = summaries.filter(summary => !summary.anyPositive && ['unknown','incomplete-period'].includes(summary.classification)).length;
    const snow = summaries.filter(summary => summary.snowUnassessedHours).length;
    const snowUnknown = summaries.filter(summary => summary.snowUnknownHours).length;
    $('elevated').replaceChildren();
    if (summaries.some(summary => summary.classification === 'expired')) {
      $('summary').textContent = 'Expired forecast · historical period only · no future regional guidance';
      $('quick-summary').textContent='No future guidance';
      return;
    }
    for (const [count,label,style] of [[positives.length,'Positive signal','positive'],[none,'No signal in known period',''],[unresolved,'Unknown / incomplete','uncertain']]) {
      const card = element('div',undefined,$('summary-cards'));
      card.className = 'summary-card ' + style;
      element('strong',count,card);
      element('small',label,card);
    }
    $('quick-summary').textContent=`${positives.length} positive · ${none} no signal · ${unresolved} unresolved locations`;
    const first = positives.flatMap(summary => summary.episodes).sort((a,b)=>Date.parse(a.firstVisible)-Date.parse(b.firstVisible))[0];
    $('summary').textContent = (first ? (first.carryIn ? 'Positive sample at period boundary.' : 'Earliest positive sample by '+formatTime(first.firstVisible)+'.') :
      'No positive modeled signal resolved. Not an all-clear.') + ` ${positiveIncomplete ? positiveIncomplete+' positive locations also have gaps. ' : ''}${snow} snow unassessed · ${snowUnknown} snow status unknown.`;
    const thermals = forecast.points.map(point=>thermalEvidence(point,surface,periodStartIndex,periodHours));
    const sum = key=>thermals.reduce((total,value)=>total+value[key],0);
    const minima=thermals.map(value=>value.minimumC).filter(Number.isFinite);
    const minText=minima.length ? `Lowest available hourly endpoint estimate ${show(fahrenheit(Math.min(...minima)),1)} °F. ` : '';
    $('thermal-evidence').textContent=minText+`Of available rows with unresolved icing state: ${sum('unknownIceWarmHours')} temperature estimates >32°F, ${sum('unknownIceColdHours')} ≤32°F, ${sum('unknownIceNoTempHours')} unavailable. ${sum('unavailableRows')} requested hourly rows absent. Thermal evidence does not resolve missing moisture history.`;
    summaries.forEach((summary,i)=>{
      const snowConcern=summary.snowUnassessedHours || summary.snowUnknownHours;
      const gap=summary.unknownHours || summary.boundaryUnknown || !summary.complete;
      if (!summary.anyPositive && !snowConcern && !gap) return;
      const parent=summary.anyPositive || snowConcern ? $('elevated') : $('unknown-list');
      const item=element('li',undefined,parent);
      const label=summary.anyPositive ? (summary.carryIn ? 'Positive modeled signal at period start' : 'Positive modeled signal') :
        gap ? 'Unknown / incomplete' : 'No modeled ice signal';
      element('button',`${forecast.points[i].name} · ${label}${snowConcern ? summary.snowUnassessedHours ? ' · Snow unassessed' : ' · Snow status unknown' : ''}`,item)
        .onclick=()=>choosePoint(i);
    });
    const collapsed=$('unknown-list').children.length;
    $('unknown-details').hidden=!collapsed;
    $('unknown-heading').textContent=`Show ${collapsed} other unresolved locations`;
    return;
  }
  const points = forecast.points.map((point, i) => ({point, i, risk: point.hours[hour][surface]}));
  const signals = points.filter(({risk}) => ![icingSignals.none, icingSignals.unknown].includes(icingSignal(risk)));
  const count = key => signals.filter(({risk}) => icingSignal(risk) === icingSignals[key]).length;
  const unknown = points.filter(({risk}) => icingSignal(risk) === icingSignals.unknown).length;
  const snow = points.filter(({risk}) => risk.snow_status === 'unassessed');
  $('quick-summary').textContent=`${signals.length} positive · ${unknown} unknown · ${snow.length} snow unassessed`;
  $('summary').textContent = `${count('refreeze')} refreezing · ${count('active')} active icing${count('unspecified') ? ' · ' + count('unspecified') + ' unclassified' : ''} · ${unknown} unknown · ${snow.length} unassessed snow`;
  $('elevated').replaceChildren();
  const listed = [...signals, ...snow.filter(entry => !signals.includes(entry))];
  for (const {point, i, risk} of listed) {
    const item = element('li', undefined, $('elevated'));
    const snowText = risk.snow_status === 'unassessed' ? ' · Snow hazard unassessed' : '';
    element('button', `${point.name} · ${icingSignal(risk).label}${snowText}`, item)
      .onclick = () => choosePoint(i);
  }
}

function episodeText(episode) {
  const start = episode.carryIn ? 'Positive at boundary' :
    episode.onsetStatus === 'bracketed' ? 'Onset ' + formatInterval(episode.onsetAfter,episode.onsetBy) :
      'Onset censored; first sample '+formatTime(episode.onsetBy);
  const ending = episode.endingStatus === 'bracketed' ? 'Return to zero '+formatInterval(episode.lastVisible,episode.endingBy) :
    episode.endingStatus === 'after_period' ? 'Return to zero after period '+formatTime(episode.endingBy) :
      'End '+({gap:'censored by gap',gap_after_period:'censored by later gap',horizon:'censored at horizon',
        incomplete_tail:'unknown (incomplete tail)',continues_after_period:'outside period'}[episode.endingStatus] || 'unresolved');
  return `${start} · ${ending} · ${episode.positiveHours} positive samples`;
}
const tickTime = new Intl.DateTimeFormat('en-US',{timeZone:'America/Chicago',month:'numeric',day:'numeric',hour:'numeric',timeZoneName:'short'});
function drawRegionalTimeline() {
  const table=$('regional-timeline');
  const scroll=table.parentElement;
  const offset=scroll.scrollLeft;
  table.replaceChildren();
  if (forecastState === 'expired') {
    $('regional-caption').textContent='Expired · no future regional timeline. Historical hourly samples remain available.';
    return;
  }
  const data=regionalRows(forecast.points,surface,periodStartIndex,periodHours,hour,timelineSort,timelineFilter);
  const start=forecast.points[0].hours[periodStartIndex]?.interval_start;
  const end=new Date(Date.parse(start)+periodHours*3600000).toISOString();
  $('regional-caption').textContent=`${surface === 'bridge'?'Bridges':'Roads'} · ${formatInterval(start,end)} · ${data.length}/${forecast.points.length} locations`;
  const header=element('thead',undefined,table);
  const headings=element('tr',undefined,header);
  const location=element('th','Location / episode timing / coverage',headings);
  location.className='matrix-location'; location.scope='col';
  for (let i=0;i<periodHours;i+=6) {
    const group=element('th',tickTime.format(new Date(Date.parse(start)+(i+1)*3600000)),headings);
    group.scope='colgroup';group.colSpan=Math.min(6,periodHours-i);
    group.title='First end-of-hour sample in the next six columns';
  }
  const tbody=element('tbody',undefined,table);
  if (!data.length) {
    const tr=element('tr',undefined,tbody);
    const cell=element('td','No locations match this filter. Other locations may have unresolved or snow-related conditions.',tr);
    cell.colSpan=periodHours+1;
  }
  for (const entry of data) {
    const {point,index,summary,cells}=entry;
    const tr=element('tr',undefined,tbody);
    if (index===selected) tr.className='selected';
    const label=element('th',undefined,tr);
    label.scope='row'; label.className='matrix-location';
    const button=element('button',point.name,label);
    button.type='button';
    button.onclick=()=>choosePoint(index);
    element('small',`${summary.knownHours}/${summary.expectedHours} known · ${summary.unknownHours} unknown${summary.boundaryUnknown?' · boundary unknown':''}${summary.snowUnassessedHours?' · snow unassessed':''}${summary.snowUnknownHours?' · snow status unknown':''}`,label);
    for (const episode of summary.episodes) element('small',episodeText(episode),label);
    for (const cell of cells) {
      const td=element('td',undefined,tr);
      const key=Object.keys(icingSignals).find(key=>icingSignals[key]===cell.signal);
      const symbol=cell.signal===icingSignals.unknown?'?':cell.signal.symbol;
      const sample=element('button',symbol,td);
      sample.className=`timeline-cell cell-${key}${key==='unknown'?' is-gap':''}${cell.absolute===hour?' is-selected-hour':''}`;
      sample.type='button';
      sample.dataset.hour=cell.absolute;
      sample.disabled=!cell.available;
      const snow=cell.snow==='unassessed'?'S':cell.snow==='unknown'?'U':'';
      if (snow && cell.available) element('small',snow,sample);
      const title=cell.available ? `${point.name} · ${formatInterval(cell.intervalStart,cell.stateTime)}: ${cell.signal.label}${snow?' · '+(snow==='S'?'Snow hazard unassessed':'Snow status unknown'):''}` : `${point.name} · Hour unavailable`;
      sample.title=title;sample.setAttribute('aria-label',title);
      // One keyboard tab stop per row; arrows move within that row.
      sample.tabIndex=cell.available && (cell.absolute===Math.max(periodStartIndex,Math.min(hour,periodStartIndex+summary.availableHours-1)))?0:-1;
      sample.onclick=event=>{
        inspectHour(cell.absolute,index);
        if(event.detail===0) {
          const restored=$('regional-timeline').querySelector('tr.selected .timeline-cell[data-hour="'+cell.absolute+'"]');
          restored?.focus();
        }
      };
      sample.onkeydown=event=>{
        if (!['ArrowLeft','ArrowRight','Home','End'].includes(event.key)) return;
        event.preventDefault();event.stopPropagation();
        const buttons=[...tr.querySelectorAll('.timeline-cell:not(:disabled)')];
        const pos=buttons.indexOf(sample);
        const next=event.key==='Home'?buttons[0]:event.key==='End'?buttons.at(-1):buttons[Math.min(buttons.length-1,Math.max(0,pos+(event.key==='ArrowLeft'?-1:1)))];
        if(next) {sample.tabIndex=-1;next.tabIndex=0;next.focus();}
      };
    }
  }
  scroll.scrollLeft=offset;
}

function inspectHour(index,pointIndex=selected) {
  if (!forecast) return;
  stop();
  manualHour=true;
  hour=Math.max(0,Math.min(index,forecast.points[pointIndex].hours.length-1));
  // Keep the selected sample visible in the charts.
  if (hour>=chartLength) chartLength=hour<48?48:72;
  $('chart-length').value=String(chartLength);
  mapMode='hourly';
  choosePoint(pointIndex);
}

function plot(canvas, rows, series, min, max, formatTick, {freezing=false, precipitation=false, axisTicks=null}={}) {
  const width=canvas.clientWidth,height=canvas.clientHeight;
  if (!width || !height) return;
  const left=55,right=width-16,top=16,bottom=height-(precipitation?48:32);
  canvas.width=width*devicePixelRatio;canvas.height=height*devicePixelRatio;
  const ctx=canvas.getContext('2d');
  ctx.scale(devicePixelRatio,devicePixelRatio);
  const x=i=>left+i*(right-left)/(rows.length-1);
  const y=value=>bottom-(value-min)*(bottom-top)/(max-min);
  const dx=(right-left)/(rows.length-1);
  ctx.font='11px system-ui';ctx.textAlign='right';
  // Hatched endpoint bins are uncertainty markers, not an assertion of
  // conditions throughout the interval.
  rows.forEach((row,i)=>{
    if (icingSignal(row[surface])!==icingSignals.unknown) return;
    const lo=Math.max(left,x(i)-dx/2),hi=Math.min(right,x(i)+dx/2);
    ctx.save();ctx.beginPath();ctx.rect(lo,top,hi-lo,bottom-top);ctx.clip();
    ctx.fillStyle='#eeeaf3';ctx.fillRect(lo,top,hi-lo,bottom-top);
    ctx.strokeStyle='#d1c8dd';ctx.lineWidth=1;
    for(let k=lo-(bottom-top);k<hi;k+=7) {ctx.beginPath();ctx.moveTo(k,bottom);ctx.lineTo(k+(bottom-top),top);ctx.stroke();}
    ctx.restore();
  });
  let ticks=axisTicks??[min,(min+max)/2,max];
  if (freezing && min <= 32 && max >= 32) {
    ticks=ticks.filter(value=>Math.abs(y(value)-y(32))>14);
    ticks.push(32);
  }
  for (const value of [...new Set(ticks)].sort((a,b)=>a-b)) {
    const freeze=freezing&&value===32;
    ctx.strokeStyle=freeze?'#344b5a':'#d5e0e7';ctx.lineWidth=freeze?2:1;
    ctx.setLineDash(freeze?[6,4]:[]);
    ctx.beginPath();ctx.moveTo(left,y(value));ctx.lineTo(right,y(value));ctx.stroke();
    ctx.fillStyle='#405c70';ctx.fillText(freeze?'32°F':formatTick(value),left-5,y(value)+3);
  }
  ctx.setLineDash([]);
  // Separate QPF strip in the water plot, scaled to maximum available
  // hourly QPF and explicitly labeled as a separate scale.
  if (precipitation) {
    const stripTop=bottom+4,stripBottom=bottom+20;
    const qmax=Math.max(0,...rows.map(row=>row.qpf_mm).filter(Number.isFinite));
    for(let i=0;i<rows.length;i++) {
      const row=rows[i], lo=Math.max(left,x(i)-dx/2),hi=Math.min(right,x(i)+dx/2);
      if (!Number.isFinite(row.qpf_mm)) {ctx.fillStyle='#b6b0c8';ctx.fillRect(lo,stripTop,hi-lo,stripBottom-stripTop);}
      else if(row.qpf_mm>0) {
        const colors={rain:'#2d8d77',snow:'#5b9bc6',freezing_rain:'#ab6a9b',freezing_drizzle:'#ab6a9b',sleet:'#6b5594'};
        ctx.fillStyle=colors[row.phase]||'#aa8547';
        const h=Math.max(2,(stripBottom-stripTop)*row.qpf_mm/qmax);
        ctx.fillRect(lo,stripBottom-h,Math.max(1,hi-lo-1),h);
      }
    }
    ctx.fillStyle='#405c70';ctx.fillText('QPF',left-5,stripBottom-2);
  }
  for(const [color,values] of series) {
    ctx.strokeStyle=ctx.fillStyle=color;ctx.lineWidth=2;
    let previous=null;
    values.forEach((value,i)=>{
      if(Number.isFinite(value)){
        if(previous!==null){ctx.beginPath();ctx.moveTo(x(i-1),y(previous));ctx.lineTo(x(i),y(value));ctx.stroke();}
        ctx.fillRect(x(i)-1,y(value)-1,2,2);
      }
      previous=Number.isFinite(value)?value:null;
    });
  }
  const tickCount=width<450?3:5;
  ctx.fillStyle='#405c70';ctx.textAlign='center';
  for(let j=0;j<tickCount;j++) {
    const i=Math.round(j*(rows.length-1)/(tickCount-1));
    const label=tickTime.format(new Date(rows[i].state_time));
    const xpos=Math.min(width-ctx.measureText(label).width/2-2,Math.max(ctx.measureText(label).width/2+2,x(i)));
    ctx.fillText(label,xpos,height-8);
  }
  const selectedIndex=chartHover??hour;
  if(selectedIndex<rows.length) {
    ctx.strokeStyle='#102b3e';ctx.lineWidth=1.5;ctx.setLineDash([4,3]);
    ctx.beginPath();ctx.moveTo(x(selectedIndex),top);ctx.lineTo(x(selectedIndex),precipitation?bottom+20:bottom);ctx.stroke();ctx.setLineDash([]);
  }
  canvas.dataset.left=left;canvas.dataset.right=right;
}

function chartReadout(index) {
  const row=forecast.points[selected].hours[index];
  if(!row) return;
  const selectedRisk=row[surface];
  const labels=`${formatTime(row.state_time)} · Air ${show(fahrenheit(row.air_c),1)}°F · Bridge ${show(fahrenheit(row.bridge.pavement_c),1)}°F · Road ${show(fahrenheit(row.road.pavement_c),1)}°F · ${phaseLabel(row)} · ${icingSignal(selectedRisk).label}`;
  $('chart-readout').textContent=labels;
}
function drawPlots(allRows) {
  const rows=allRows.slice(0,chartLength);
  const colors=['#526d85','#126f9b','#9c411e'];
  const surfaceRows=rows.map(row=>row[surface]);
  const series=[
    {title:'Temperature (°F)',labels:['Air','Bridge','Road'],values:[rows.map(row=>fahrenheit(row.air_c)),rows.map(row=>fahrenheit(row.bridge.pavement_c)),rows.map(row=>fahrenheit(row.road.pavement_c))],min:32,max:32,formatTick:value=>show(value,1),options:{freezing:true}},
    {title:'Surface water (in)',labels:['Liquid','Frozen water','Snow SWE'],values:['liquid_mm','ice_mm','snow_swe_mm'].map(key=>surfaceRows.map(risk=>icingSignal(risk)===icingSignals.unknown?null:toInches(risk[key]))),min:0,max:0.1,formatTick:value=>formatInches(value),options:{precipitation:true}},
  ];
  const parent=$('plots');
  parent.replaceChildren();
  chartHover=null;chartDraws=[];
  $('chart-hour').max=String(rows.length-1);
  $('chart-hour').value=String(Math.min(rows.length-1,hour));
  $('chart-hour').setAttribute('aria-valuetext',formatTime(rows[Math.min(rows.length-1,hour)].state_time));
  if(hour<rows.length) chartReadout(hour);
  else $('chart-readout').textContent='Selected hour is outside chart range. Expand chart length to inspect it.';
  for(const item of series) {
    const {title,labels,values,min,max,formatTick,options}=item;
    const figure=element('figure',undefined,parent);
    element('figcaption',title,figure);
    const graph=element('canvas',undefined,figure);
    graph.setAttribute('aria-label',`${title} chart. Use the inspect-hour slider; values are available in the hourly table.`);
    graph.setAttribute('role','img');
    const legend=element('div',undefined,figure);legend.className='muted';
    labels.forEach((label,i)=>{const span=element('span',(i?' · ':'')+label,legend);span.style.color=colors[i];});
    if(options.precipitation) element('div','QPF strip: green rain · blue snow · purple freezing rain/drizzle or sleet · ochre unresolved · gray missing',legend);
    const finite=values.flat().filter(Number.isFinite);
    let lower=Math.min(min,...finite),upper=Math.max(max,...finite);
    if (options.freezing) {lower=Math.floor(lower);upper=Math.ceil(upper);if(lower===upper){lower--;upper++;}}
    const axisTicks=options.precipitation?waterAxisTicks(finite):null;
    if(axisTicks){lower=axisTicks[0];upper=axisTicks[axisTicks.length-1];}
    const draw=()=>plot(graph,rows,values.map((data,i)=>[colors[i],data]),lower,upper,formatTick,{...options,axisTicks});
    chartDraws.push(draw);
    draw();
    const indexAt=event=>chartIndex(event.clientX-graph.getBoundingClientRect().left,Number(graph.dataset.left),Number(graph.dataset.right),rows.length);
    graph.addEventListener('pointermove',event=>{
      if(event.pointerType==='touch') return;
      const index=indexAt(event);
      if(index===chartHover) return;
      chartHover=index;chartReadout(index);chartDraws.forEach(fn=>fn());
    });
    graph.addEventListener('pointerleave',()=>{
      chartHover=null;if(hour<rows.length)chartReadout(hour);
      else $('chart-readout').textContent='Selected hour is outside chart range.';
      chartDraws.forEach(fn=>fn());
    });
    graph.addEventListener('click',event=>inspectHour(indexAt(event)));
  }
}

function drawTable(rows) {
  const parent = $('values');
  parent.replaceChildren();
  for (const row of rows) {
    const tr = element('tr', undefined, parent);
    const risk = row[surface];
    for (const value of [formatInterval(row.interval_start, row.state_time), icingSignal(risk).label, show(icingSignal(risk) === icingSignals.unknown ? null : risk.index),
      show(fahrenheit(row.air_c)), show(fahrenheit(risk.pavement_c)),
      depth(risk.liquid_mm), depth(risk.ice_mm), depth(risk.snow_swe_mm),
      risk.snow_status === 'unassessed' ? 'Unassessed' : risk.snow_status === 'unknown' ? 'Unknown' : '—']) element('td', value, tr);
  }
}

function render() {
  if (!forecast) return;
  updateModeControls();
  const point = forecast.points[selected];
  const row = point.hours[hour];
  const interval = formatInterval(row.interval_start, row.state_time);
  setValidInterval(interval);
  updatePeriodRange();
  $('hour').value = hour;
  $('hour').setAttribute('aria-valuetext', interval);
  $('lead').textContent = `+${hour + 1} h`;
  $('series-caption').textContent = `${point.name} · ${surface === 'bridge' ? 'Bridge' : 'Road'} water quantities and icing uncertainty · ${chartLength} hours from issue · End-of-hour samples starting ${formatTime(point.hours[0].state_time)}`;
  drawMarkers();
  drawDetails(point, row);
  drawSummary();
  drawLegend();
  drawRegionalTimeline();
  drawPlots(point.hours);
}

function choosePoint(index) {
  selected = index;
  $('point').value = index;
  render();
  drawTable(forecast.points[selected].hours);
}

function stop() {
  clearInterval(timer);
  timer = undefined;
  $('play').textContent = 'Play';
  $('play').setAttribute('aria-pressed', 'false');
}

function step(change) {
  if (!forecast) return;
  stop();
  manualHour = true;
  hour = Math.min(forecast.points[0].hours.length - 1, Math.max(0, hour + change));
  render();
}

$('hour').oninput = () => { stop(); manualHour = true; hour = Number($('hour').value); render(); };
$('map-mode').onchange = event => {
  mapMode = event.target.value;
  if (mapMode === 'period' && timer) stop();
  render();
};
$('period-length').onchange = event => { periodHours = Number(event.target.value); render(); };
$('map-layer').onchange=event=>{mapLayer=event.target.value;render();};
$('timeline-filter').onchange=event=>{timelineFilter=event.target.value;drawRegionalTimeline();};
$('timeline-sort').onchange=event=>{timelineSort=event.target.value;drawRegionalTimeline();};
$('chart-length').onchange=event=>{chartLength=Number(event.target.value);render();};
$('chart-hour').oninput=event=>inspectHour(Number(event.target.value));
$('previous').onclick = () => step(-1);
$('next').onclick = () => step(1);
$('fit').onclick = fitMap;
$('play').onclick = () => {
  if (timer) { stop(); return; }
  manualHour = true;
  $('play').textContent = 'Pause';
  $('play').setAttribute('aria-pressed', 'true');
  timer = setInterval(() => { hour = (hour + 1) % forecast.points[0].hours.length; render(); }, 1000);
};
$('point').onchange = () => choosePoint(Number($('point').value));
$('surface').onchange = event => { surface = event.target.value; choosePoint(selected); };
document.addEventListener('keydown', event => {
  if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey ||
      ['INPUT', 'SELECT', 'TEXTAREA', 'BUTTON', 'A'].includes(event.target.tagName)) return;
  if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
    event.preventDefault();
    step(event.key === 'ArrowRight' ? 1 : -1);
  }
});
window.addEventListener('resize', () => forecast && drawPlots(forecast.points[selected].hours));

setupMap();
drawLegend();
async function refresh() {
  try {
    const response = await fetch('./forecast.json', {cache: 'no-cache'});
    if (!response.ok) throw new Error('Forecast unavailable');
    const candidate = await response.json();
    if (!validPublication(candidate)) throw new Error('Invalid forecast dataset');
    refreshFailed = false;
    if (forecast && Date.parse(candidate.generated_at) <= Date.parse(forecast.generated_at)) {
      updateClock();
      return;
    }
    const chosenTime = manualHour && forecast && Date.parse(forecast.points[selected].hours[hour].state_time);
    forecast = candidate;
    forecastState = forecastStatus(candidate, Date.now());
    if (chosenTime) {
      const offset = (chosenTime - Date.parse(forecast.points[0].hours[0].state_time)) / 3600000;
      hour = Math.max(0, Math.min(71, offset));
    } else {
      hour = defaultForecastHour(candidate, Date.now());
    }
    periodStartIndex = forecastStatus(candidate, Date.now()) === 'expired'
      ? periodStartIndex : defaultForecastHour(candidate, Date.now());
    $('table').hidden = false;
    for (const name of ['surface', 'hour', 'play', 'next', 'previous', 'point', 'map-mode', 'period-length', 'map-layer','timeline-filter','timeline-sort','chart-length','chart-hour']) $(name).disabled = false;
    $('point').replaceChildren();
    forecast.points.forEach((point, i) => {
      const option = element('option', point.name, $('point'));
      option.value = i;
    });
    if (!bounds && map) {
      bounds = L.latLngBounds(forecast.points.map(point => [point.lat, point.lon])).pad(.08);
      $('fit').disabled = false;
      fitMap();
    }
    choosePoint(selected);
    setFreshness();
  } catch (error) {
    refreshFailed = true;
    if (forecast) updateClock();
    else $('notice').textContent = 'Forecast unavailable';
    console.warn(error.message);
  }
}

refresh();
setInterval(updateClock, 60000);
setInterval(refresh, 300000);
