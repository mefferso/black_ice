import { validPublication } from './publication.mjs';
import { formatTime, formatInterval, forecastStatus, defaultForecastHour, icingSignals, icingSignal, precipitationEvidence } from './time.mjs';
import { toInches, formatInches } from './depth.mjs';

const $ = id => document.getElementById(id);
const show = (value, precision = 0) => Number.isFinite(value) ? value.toFixed(precision) : '—';
const depth = (millimeters, precision = 3) => formatInches(toInches(millimeters), precision);
const depthWithUnit = (millimeters, precision) => Number.isFinite(millimeters)
  ? depth(millimeters, precision) + ' in' : '—';
const fahrenheit = value => Number.isFinite(value) ? value * 1.8 + 32 : null;
let forecast, map, markerLayer, light, dark, bounds, timer;
let hour = 0;
let manualHour = false;
let refreshFailed = false;
let selected = 0;
let surface = 'bridge';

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
  L.control.layers({'Light map': light, 'Dark map': dark}).addTo(map);
  markerLayer = L.layerGroup().addTo(map);
  new ResizeObserver(() => map.invalidateSize({debounceMoveend: true})).observe($('map'));
}

function fitMap() {
  map.invalidateSize();
  map.fitBounds(bounds);
}

function setValidInterval(interval) {
  const historical = forecastStatus(forecast, Date.now()) === 'expired' ? 'Historical forecast · ' : '';
  $('valid').textContent = `${historical}${interval} · Surface estimates at interval end`;
}

function updateClock() {
  if (!forecast) return;
  const now = Date.now();
  if (!manualHour && forecastStatus(forecast, now) !== 'expired') {
    const current = defaultForecastHour(forecast, now);
    if (current !== hour) {
      hour = current;
      render();
    }
  }
  const row = forecast.points[selected].hours[hour];
  setValidInterval(formatInterval(row.interval_start, row.state_time));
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

function drawMarkers() {
  if (!markerLayer) return;
  markerLayer.clearLayers();
  forecast.points.forEach((point, index) => {
    const risk = point.hours[hour][surface];
    const signal = icingSignal(risk);
    const node = element('span', signal.symbol);
    node.className = `marker ${index === selected ? 'selected' : ''}`;
    node.style.backgroundColor = signal.color;
    node.style.height = node.style.width = '25px';
    const snow = risk.snow_status === 'unassessed';
    if (snow) element('span', 'S', node).className = 'snow-badge';
    const title = `${point.name} · ${signal.label}${risk.confidence === 'Low' ? ' · Low confidence' : ''}${snow ? ' · Snow hazard unassessed' : ''}`;
    L.marker([point.lat, point.lon], {
      icon: L.divIcon({html: node, className: '', iconSize: [25, 25], iconAnchor: [12, 12]}),
      title, alt: title, zIndexOffset: index === selected ? 1000 : 0,
    }).addTo(markerLayer).on('click', () => choosePoint(index));
  });
}

function drawDetails(point, row) {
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
    ['Forecast dewpoint', show(fahrenheit(row.dew_c)) + ' °F'], ['Hourly QPF', depthWithUnit(row.qpf_mm, 2)],
    ['Liquid film (modeled)', depthWithUnit(risk.liquid_mm)], ['Total modeled frozen water', depthWithUnit(risk.ice_mm)],
    ['Snow water equivalent', depthWithUnit(risk.snow_swe_mm)], ['Confidence', risk.confidence],
  ]) {
    const group = element('div', undefined, values);
    element('dt', label, group);
    element('dd', value, group);
  }
  const evidence = precipitationEvidence(point, hour);
  const amount = ({total, missing}) => `${depthWithUnit(total, 2)}${missing ? ` known · ${missing} missing hours` : ''}`;
  const products = new Set((point.antecedent || []).filter(row => Number.isFinite(row.qpf_mm))
    .map(row => row.qpe_product?.startsWith('MultiSensor') ? 'MRMS' :
      row.qpe_product === 'METAR one-hour amount' ? 'METAR' : 'source unavailable'));
  const sources = products.size ? ` (${[...products].join(' + ')})` : '';
  element('p', `Prior ${point.antecedent?.length || 0} h precipitation${sources}: ${amount(evidence.antecedent)} · Forecast QPF through selected hour: ${amount(evidence.forecast)}`, parent).className = 'muted';
  if (evidence.dryInputs) element('p', 'No precipitation in tracked inputs; older residual moisture is not ruled out.', parent);
  if (risk.index > 0) element('p', 'Precipitation-derived icing signal; severity is not calibrated.', parent).className = 'muted';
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
  const windows = point.episodes[surface];
  const missing = point.hours.filter(entry => entry[surface].index === null).length;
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
    const samples = point.hours.filter(r => Date.parse(r.state_time) >= Date.parse(window.onset_by) && Date.parse(r.state_time) <= Date.parse(window.last_positive)).filter(r => r[surface].index > 0);
    const mechanisms = [...new Set(samples.map(r => icingSignal(r[surface]).label))];
    if (mechanisms.length) element('p', 'Modeled during window: ' + mechanisms.join(' · '), group);
    const masses = samples.map(r => r[surface].ice_mm).filter(Number.isFinite);
    if (masses.length) element('p', `Peak modeled frozen water ${depthWithUnit(Math.max(...masses))} water equivalent`, group);
    element('p', ending, group);
  }
}

function drawSummary() {
  const points = forecast.points.map((point, i) => ({point, i, risk: point.hours[hour][surface]}));
  const signals = points.filter(({risk}) => risk.index > 0);
  const count = key => signals.filter(({risk}) => icingSignal(risk) === icingSignals[key]).length;
  const unknown = points.filter(({risk}) => !Number.isFinite(risk.index)).length;
  const snow = points.filter(({risk}) => risk.snow_status === 'unassessed');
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

function plot(canvas, series, min, max, formatTick = value => Number(value.toPrecision(3))) {
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  if (!width || !height) return;
  canvas.width = width * devicePixelRatio;
  canvas.height = height * devicePixelRatio;
  const ctx = canvas.getContext('2d');
  ctx.scale(devicePixelRatio, devicePixelRatio);
  const left = 34, right = width - 8, bottom = height - 24, top = 12;
  const x = i => left + i * (right - left) / 71;
  const y = value => bottom - (value - min) * (bottom - top) / (max - min);
  ctx.font = '11px system-ui';
  ctx.fillStyle = '#405c70';
  for (const value of [min, (min + max) / 2, max]) {
    ctx.strokeStyle = '#d5e0e7';
    ctx.beginPath(); ctx.moveTo(left, y(value)); ctx.lineTo(right, y(value)); ctx.stroke();
    ctx.fillText(formatTick(value), 0, y(value) + 3);
  }
  for (const i of [0, 24, 48, 71]) ctx.fillText(`+${i + 1}h`, x(i) - 12, bottom + 17);
  ctx.strokeStyle = '#536c7d';
  ctx.setLineDash([4, 3]);
  ctx.beginPath(); ctx.moveTo(x(hour), top); ctx.lineTo(x(hour), bottom); ctx.stroke();
  ctx.setLineDash([]);
  for (const [color, values] of series) {
    ctx.strokeStyle = ctx.fillStyle = color;
    ctx.lineWidth = 1.8;
    let previous = null;
    values.forEach((value, i) => {
      if (Number.isFinite(value)) {
        ctx.beginPath();
        if (previous !== null) {
          ctx.moveTo(x(i - 1), y(previous)); ctx.lineTo(x(i), y(value)); ctx.stroke();
        }
        ctx.fillRect(x(i) - 1, y(value) - 1, 2, 2);
      }
      previous = Number.isFinite(value) ? value : null;
    });
  }
}

function drawPlots(rows) {
  const colors = ['#1478a5', '#9c411e', '#6245a7'];
  const series = [
    ['Temperature (°F)', ['Air', 'Estimated surface'], [rows.map(row => fahrenheit(row.air_c)),
      rows.map(row => fahrenheit(row[surface].pavement_c))], 32, 32.1],
    ['Surface water (in)', ['Liquid', 'Total frozen water', 'Snow SWE'], ['liquid_mm', 'ice_mm', 'snow_swe_mm']
      .map(key => rows.map(row => toInches(row[surface][key]))), 0, toInches(0.1),
      value => formatInches(value, 3)],
  ];
  const parent = $('plots');
  parent.replaceChildren();
  for (const [title, labels, values, min, max, formatTick] of series) {
    const figure = element('figure', undefined, parent);
    element('figcaption', title, figure);
    const graph = element('canvas', undefined, figure);
    graph.setAttribute('aria-label', `${title} chart. Values available in hourly table.`);
    graph.setAttribute('role', 'img');
    const key = element('div', undefined, figure);
    key.className = 'muted';
    labels.forEach((label, i) => {
      const labelNode = element('span', (i ? ' · ' : '') + label, key);
      labelNode.style.color = colors[i];
    });
    const finite = values.flat().filter(Number.isFinite);
    plot(graph, values.map((data, i) => [colors[i], data]), Math.min(min, ...finite), Math.max(max, ...finite), formatTick);
  }
}

function drawTable(rows) {
  const parent = $('values');
  parent.replaceChildren();
  for (const row of rows) {
    const tr = element('tr', undefined, parent);
    const risk = row[surface];
    for (const value of [formatInterval(row.interval_start, row.state_time), icingSignal(risk).label, show(risk.index),
      show(fahrenheit(row.air_c)), show(fahrenheit(risk.pavement_c)),
      depth(risk.liquid_mm), depth(risk.ice_mm), depth(risk.snow_swe_mm),
      risk.snow_status === 'unassessed' ? 'Unassessed' : risk.snow_status === 'unknown' ? 'Unknown' : '—']) element('td', value, tr);
  }
}

function render() {
  if (!forecast) return;
  const point = forecast.points[selected];
  const row = point.hours[hour];
  const interval = formatInterval(row.interval_start, row.state_time);
  setValidInterval(interval);
  $('hour').value = hour;
  $('hour').setAttribute('aria-valuetext', interval);
  $('lead').textContent = `+${hour + 1} h`;
  $('series-caption').textContent = `${point.name} · ${surface === 'bridge' ? 'Bridge' : 'Road'} · End-of-hour samples starting ${formatTime(point.hours[0].state_time)}`;
  drawMarkers();
  drawDetails(point, row);
  drawSummary();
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
for (const {label, color, symbol} of Object.values(icingSignals)) {
  const item = element('li', undefined, $('legend'));
  const dot = element('span', undefined, item);
  dot.className = 'dot';
  dot.style.backgroundColor = color;
  item.append(`${symbol} · ${label}`);
}

element('li', 'S · Modeled snow hazard unassessed', $('legend')).className = 'snow-notice';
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
    if (chosenTime) {
      const offset = (chosenTime - Date.parse(forecast.points[0].hours[0].state_time)) / 3600000;
      hour = Math.max(0, Math.min(71, offset));
    } else {
      hour = defaultForecastHour(candidate, Date.now());
    }
    $('table').hidden = false;
    for (const name of ['surface', 'hour', 'play', 'next', 'previous', 'point']) $(name).disabled = false;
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
