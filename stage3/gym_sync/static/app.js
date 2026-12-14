// Valdymo skydelis. Jame nėra verslo logikos ir teisių sprendimų: viską nusprendžia API pagal žetoną.
'use strict';

const STATUS_LABELS = { complete: 'complete', partial: 'partial', unverified: 'unverified', error: 'error' };
const ROLE_LABELS = { manager: 'vadybininkas', analyst: 'analitikas' };
const LOGOS = { 'gym-plius': '/static/assets/gym-plus-light.svg', 'lemon-gym': '/static/assets/lemon-gym.svg' };
const state = { token: sessionStorage.getItem('token'), me: null, coverage: [], reviews: [], reviewTotal: 0 };
const SVG = 'http://www.w3.org/2000/svg';

const $ = id => document.getElementById(id);

class ApiError extends Error {
  constructor(status, body) {
    const detail = Array.isArray(body.detail) ? body.detail.map(item => item.msg).join('; ') : body.detail;
    super(detail || `HTTP ${status}`);
    this.status = status;
    this.line = body.line;
  }
}

async function api(path, options = {}) {
  const headers = { 'Content-Type': 'application/json' };
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  const response = await fetch(path, { ...options, headers });
  const body = await response.json().catch(() => ({}));
  if (response.status === 401 && path !== '/api/login') logout('Sesija baigėsi, prisijunkite iš naujo.');
  if (!response.ok) throw new ApiError(response.status, body);
  return body;
}

function errorText(error) {
  if (error.status === 403) return `Draudžiama (403): ${error.message}`;
  return error.message;
}

function show(id, text, kind = '') {
  const element = $(id);
  element.textContent = text;
  element.className = `message ${kind}`;
}

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = String(text);
  if (className) node.className = className;
  return node;
}

function dash(value) { return value === null || value === undefined ? '–' : value; }
function percent(share) { return share === null || share === undefined ? '–' : `${Math.round(share * 100)} %`; }
function clubLabel(item) { return item.name && item.name !== item.club_id ? `${item.name} (${item.address || item.club_id})` : item.club_id; }

// --- Prisijungimas ---

$('login-form').addEventListener('submit', async event => {
  event.preventDefault();
  const form = new FormData(event.target);
  try {
    const body = await api('/api/login', { method: 'POST',
      body: JSON.stringify({ username: form.get('username'), password: form.get('password') }) });
    state.token = body.access_token;
    sessionStorage.setItem('token', state.token);
    event.target.reset();
    show('login-error', '');
    await start();
  } catch (error) {
    show('login-error', errorText(error), 'error');
  }
});

function logout(message = '') {
  state.token = null;
  state.coverage = [];
  state.reviews = [];
  sessionStorage.removeItem('token');
  $('app-view').hidden = true;
  $('login-view').hidden = false;
  show('login-error', message, message ? 'error' : '');
}

$('logout').addEventListener('click', () => logout());

async function start() {
  if (!state.token) return logout();
  try {
    state.me = await api('/api/me');
  } catch (error) {
    return;
  }
  const isManager = state.me.role === 'manager';
  $('tenant-name').textContent = state.me.tenant.name;
  $('user-name').textContent = state.me.username;
  $('user-role').textContent = ROLE_LABELS[state.me.role] || state.me.role;
  const logo = LOGOS[state.me.tenant.id];
  $('tenant-logo').hidden = !logo;
  if (logo) $('tenant-logo').src = logo;
  // Paslėpimas tik patogumui; serveris analitikui vis tiek grąžina 403.
  document.querySelectorAll('[data-manager-only]').forEach(node => { node.hidden = !isManager; });
  $('login-view').hidden = true;
  $('app-view').hidden = false;
  showView('coverage');
}

// --- Navigacija ---

document.querySelectorAll('nav button[data-view]').forEach(button =>
  button.addEventListener('click', () => showView(button.dataset.view)));

function showView(name) {
  document.querySelectorAll('nav button[data-view]').forEach(button =>
    button.classList.toggle('nav-active', button.dataset.view === name));
  document.querySelectorAll('.view').forEach(view => { view.hidden = view.id !== `${name}-view`; });
  ['global-message', 'upload-result', 'settings-result'].forEach(id => show(id, ''));
  $('upload-coverage-card').hidden = true;
  const loaders = { coverage: loadCoverage, analytics: loadAnalytics, reviews: loadReviewClubs, settings: loadSettings,
    upload: async () => {} };
  loaders[name]().catch(error => show('global-message', errorText(error), 'error'));
}

// --- Aprėptis ---

async function loadCoverage() {
  const body = await api('/api/coverage');
  state.coverage = body.clubs;
  $('tolerance-note').textContent = body.complete_tolerance
    ? `Kliento nustatymas: būsena „complete“ leidžiama, kai trūksta ne daugiau kaip ${body.complete_tolerance} atsiliepimų.`
    : 'Kliento nustatymas: būsena „complete“ tik kai išsaugoti visi Maps rodomi atsiliepimai.';
  fillCitySelects();
  renderCoverage();
}

function fillCitySelects() {
  const cities = [...new Set(state.coverage.map(item => item.city).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'lt'));
  document.querySelectorAll('[data-city-select]').forEach(select => {
    const current = select.value;
    select.replaceChildren(new Option('Visi miestai', ''), ...cities.map(city => new Option(city, city)));
    select.value = cities.includes(current) ? current : '';
  });
}

function renderCoverage() {
  const onlyWithData = $('only-with-data').checked;
  const city = $('coverage-city').value;
  const status = $('coverage-status').value;
  const rows = state.coverage.filter(item => (!onlyWithData || item.stored > 0 || item.displayed !== null) &&
    (!city || item.city === city) && (!status || item.status === status));
  const counts = {};
  state.coverage.filter(item => !city || item.city === city)
    .forEach(item => { counts[item.status] = (counts[item.status] || 0) + 1; });
  $('state-counts').replaceChildren(...Object.entries(counts).map(([status, count]) =>
    element('span', `${STATUS_LABELS[status]}: ${count}`, `status-pill ${status}`)));
  $('coverage-table').replaceChildren(...rows.map(item => coverageRow(item, true)));
  if (!rows.length) {
    const empty = element('tr');
    const cell = element('td', 'Duomenų dar nėra. Paleiskite rinktuvą arba įkelkite CSV.', 'muted');
    cell.colSpan = 8;
    empty.append(cell);
    $('coverage-table').replaceChildren(empty);
  }
}

function coverageRow(item, withLink) {
  const tr = element('tr');
  const status = element('td');
  status.append(element('span', STATUS_LABELS[item.status], `status-pill ${item.status}`));
  tr.append(element('td', clubLabel(item)), element('td', dash(item.city)), status, element('td', item.stored), element('td', dash(item.displayed)),
    element('td', dash(item.missing)), element('td', item.shortened));
  if (withLink) {
    const cell = element('td');
    const button = element('button', 'Atsiliepimai', 'link-button');
    button.type = 'button';
    button.addEventListener('click', () => openClubReviews(item));
    cell.append(button);
    tr.append(cell);
  }
  return tr;
}

['only-with-data', 'coverage-city', 'coverage-status'].forEach(id => $(id).addEventListener('change', renderCoverage));

// --- Atsiliepimai ---

async function loadReviewClubs() {
  if (!state.coverage.length) await loadCoverage();
  fillReviewClubs();
  await loadReviews();
}

function fillReviewClubs() {
  const select = $('review-club');
  const current = select.value;
  const city = $('review-city').value;
  const clubs = state.coverage.filter(item => item.stored > 0 && (!city || item.city === city))
    .sort((a, b) => clubLabel(a).localeCompare(clubLabel(b), 'lt'));
  select.replaceChildren(new Option('Visi klubai', ''),
    ...clubs.map(item => new Option(`${clubLabel(item)} – ${item.stored}`, item.club_id)));
  select.value = clubs.some(item => item.club_id === current) ? current : '';
}

async function openClubReviews(item) {
  showView('reviews');
  $('review-city').value = item.city || '';
  fillReviewClubs();
  $('review-club').value = item.club_id;
  await loadReviews();
}

async function loadReviews() {
  const params = new URLSearchParams({ limit: '200' });
  const fields = { city: 'review-city', club: 'review-club', rating: 'review-rating', q: 'review-text' };
  Object.entries(fields).forEach(([name, id]) => { if ($(id).value.trim()) params.set(name, $(id).value.trim()); });
  const body = await api(`/api/reviews?${params}`);
  state.reviews = body.reviews;
  state.reviewTotal = body.total;
  renderReviews();
}

function renderReviews() {
  const more = state.reviewTotal > state.reviews.length ? ' (naujausi; susiaurinkite filtrus, kad pamatytumėte kitus)' : '';
  $('review-count').textContent = `Rodoma ${state.reviews.length} iš ${state.reviewTotal}${more}`;
  $('review-list').replaceChildren(...state.reviews.map(review => {
    const card = element('article', null, 'review');
    const head = element('div');
    head.append(element('span', '★'.repeat(review.rating) + '☆'.repeat(5 - review.rating), 'stars'),
      element('span', `${review.club_name || review.club_id}, ${review.city || ''}`, 'club'),
      element('span', `${review.author || 'Anonimas'} · ${review.published_at}`, 'meta'));
    card.append(head);
    if (review.text) card.append(element('p', review.text));
    if (review.owner_reply_text) card.append(element('p', `Savininko atsakymas: ${review.owner_reply_text}`, 'reply'));
    return card;
  }));
}

const reloadReviews = () => loadReviews().catch(error => show('global-message', errorText(error), 'error'));
$('review-city').addEventListener('change', () => { fillReviewClubs(); reloadReviews(); });
['review-club', 'review-rating'].forEach(id => $(id).addEventListener('change', reloadReviews));
let textTimer;
$('review-text').addEventListener('input', () => { clearTimeout(textTimer); textTimer = setTimeout(reloadReviews, 300); });
$('review-filters').addEventListener('submit', event => event.preventDefault());

// --- Analizė ---

async function loadAnalytics() {
  if (!state.coverage.length) await loadCoverage();
  const city = $('analytics-city').value;
  const body = await api(`/api/analytics${city ? `?city=${encodeURIComponent(city)}` : ''}`);
  renderKpis(body.totals);
  verticalBars($('chart-ratings'), body.ratings.map(item =>
    ({ label: `${item.rating} ★`, value: item.count, title: `${item.rating} ★: ${item.count} atsiliepimų` })), true);
  verticalBars($('chart-months'), body.months.map(item => ({ label: item.month.slice(2).replace('-', '.'), value: item.count,
    title: `${item.month}: ${item.count} atsiliepimų, vidurkis ${dash(item.average)}` })), false);
  horizontalBars($('chart-cities'), body.cities.map(item => ({ label: item.city, value: item.count,
    text: String(item.count), title: `${item.city}: ${item.count} atsiliepimų, ${item.clubs} klubai, vidurkis ${item.average}` })));
  const byAverage = [...body.clubs].sort((a, b) => b.average - a.average || b.count - a.count);
  horizontalBars($('chart-clubs'), byAverage.map(item => ({ label: item.name, value: item.average, max: 5,
    text: item.average.toFixed(2), title: `${clubLabel(item)}, ${item.city}: vidurkis ${item.average}, ${item.count} atsiliepimų` })));
  $('analytics-table').replaceChildren(...body.clubs.map(item => {
    const tr = element('tr');
    const cell = element('td');
    const button = element('button', 'Atsiliepimai', 'link-button');
    button.type = 'button';
    button.addEventListener('click', () => openClubReviews(item));
    cell.append(button);
    tr.append(element('td', clubLabel(item)), element('td', item.city), element('td', item.count),
      element('td', item.average.toFixed(2)), element('td', percent(item.reply_share)), cell);
    return tr;
  }));
}

function renderKpis(totals) {
  const tiles = [
    [totals.reviews.toLocaleString('lt-LT'), 'atsiliepimų'],
    [totals.average === null ? '–' : `${totals.average.toFixed(2)} ★`, 'vidutinis įvertinimas'],
    [totals.clubs, 'klubai su atsiliepimais'],
    [percent(totals.with_text_share), 'su komentaru'],
    [percent(totals.reply_share), 'su savininko atsakymu'],
  ];
  $('analytics-kpis').replaceChildren(...tiles.map(([value, label]) => {
    const tile = element('div', null, 'kpi');
    tile.append(element('strong', value), element('span', label));
    return tile;
  }));
}

function svgNode(tag, attributes = {}, text) {
  const node = document.createElementNS(SVG, tag);
  Object.entries(attributes).forEach(([name, value]) => node.setAttribute(name, value));
  if (text !== undefined) node.textContent = text;
  return node;
}

function emptyChart(container, height) {
  const svg = svgNode('svg', { viewBox: `0 0 460 ${height}`, role: 'img' });
  svg.append(svgNode('text', { x: 230, y: height / 2, 'text-anchor': 'middle', class: 'empty' }, 'Duomenų nėra'));
  container.replaceChildren(svg);
}

// Stulpelinė diagrama: viena spalva, apvalintas viršus, reikšmės ant stulpelių (jei jų nedaug), patarimas užvedus pelę.
function verticalBars(container, items, labelValues) {
  const width = 460, height = 220, left = 36, bottom = 28, top = 18;
  if (!items.length || items.every(item => !item.value)) return emptyChart(container, height);
  const max = Math.max(...items.map(item => item.value));
  const plot = height - bottom - top;
  const step = (width - left) / items.length;
  const barWidth = Math.max(4, step - 2);
  const svg = svgNode('svg', { viewBox: `0 0 ${width} ${height}`, role: 'img', 'aria-label': container.previousElementSibling?.textContent || '' });
  [0, 0.5, 1].forEach(fraction => {
    const y = top + plot - plot * fraction;
    svg.append(svgNode('line', { x1: left, x2: width, y1: y, y2: y, class: fraction ? 'grid' : 'axis' }),
      svgNode('text', { x: left - 6, y: y + 4, 'text-anchor': 'end' }, Math.round(max * fraction)));
  });
  const labelEvery = Math.ceil(items.length / 12);
  items.forEach((item, index) => {
    const barHeight = max ? plot * item.value / max : 0;
    const x = left + index * step + (step - barWidth) / 2;
    const group = svgNode('g');
    group.append(svgNode('title', {}, item.title));
    group.append(svgNode('rect', { x: left + index * step, y: top, width: step, height: plot, fill: 'transparent' }));
    if (barHeight > 0) group.append(svgNode('path', { class: 'bar', d: roundedTop(x, top + plot, barWidth, barHeight) }));
    if (labelValues) group.append(svgNode('text', { x: x + barWidth / 2, y: top + plot - barHeight - 5, 'text-anchor': 'middle', class: 'value' }, item.value));
    if (index % labelEvery === 0) group.append(svgNode('text', { x: x + barWidth / 2, y: height - 10, 'text-anchor': 'middle' }, item.label));
    svg.append(group);
  });
  container.replaceChildren(svg);
}

// Horizontali diagrama: etiketė kairėje, reikšmė stulpelio gale.
function horizontalBars(container, items) {
  const width = 460, row = 22, left = 150, right = 44;
  if (!items.length) return emptyChart(container, 120);
  const height = items.length * row + 8;
  const max = Math.max(...items.map(item => item.max || item.value));
  const svg = svgNode('svg', { viewBox: `0 0 ${width} ${height}`, role: 'img' });
  svg.append(svgNode('line', { x1: left, x2: left, y1: 0, y2: height, class: 'axis' }));
  items.forEach((item, index) => {
    const y = 4 + index * row;
    const barWidth = max ? (width - left - right) * item.value / max : 0;
    const group = svgNode('g');
    group.append(svgNode('title', {}, item.title));
    group.append(svgNode('rect', { x: 0, y, width, height: row, fill: 'transparent' }));
    const name = item.label.length > 22 ? `${item.label.slice(0, 21)}…` : item.label;
    group.append(svgNode('text', { x: left - 8, y: y + 15, 'text-anchor': 'end' }, name));
    if (barWidth > 0) group.append(svgNode('path', { class: 'bar', d: roundedRight(left + 1, y + 3, barWidth, row - 6) }));
    group.append(svgNode('text', { x: left + barWidth + 6, y: y + 15, class: 'value' }, item.text));
    svg.append(group);
  });
  container.replaceChildren(svg);
}

function roundedTop(x, baseline, width, height) {
  const r = Math.min(4, width / 2, height);
  return `M${x},${baseline}V${baseline - height + r}Q${x},${baseline - height} ${x + r},${baseline - height}` +
    `H${x + width - r}Q${x + width},${baseline - height} ${x + width},${baseline - height + r}V${baseline}Z`;
}

function roundedRight(x, y, width, height) {
  const r = Math.min(4, width, height / 2);
  return `M${x},${y}H${x + width - r}Q${x + width},${y} ${x + width},${y + r}` +
    `V${y + height - r}Q${x + width},${y + height} ${x + width - r},${y + height}H${x}Z`;
}

$('analytics-city').addEventListener('change', () => loadAnalytics().catch(error => show('global-message', errorText(error), 'error')));

// --- Eksportas ---

// Failas parsiunčiamas per fetch su žetonu (paprasta nuoroda antraštės Authorization neperduotų).
async function download(path, filename) {
  const response = await fetch(path, { headers: { Authorization: `Bearer ${state.token}` } });
  if (!response.ok) throw new ApiError(response.status, await response.json().catch(() => ({})));
  const url = URL.createObjectURL(await response.blob());
  const link = Object.assign(document.createElement('a'), { href: url, download: filename });
  document.body.append(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

$('export-reviews').addEventListener('click', () => {
  const params = new URLSearchParams();
  const fields = { city: 'review-city', club: 'review-club', rating: 'review-rating', q: 'review-text' };
  Object.entries(fields).forEach(([name, id]) => { if ($(id).value.trim()) params.set(name, $(id).value.trim()); });
  download(`/api/export/reviews.csv?${params}`, 'atsiliepimai.csv').catch(error => show('global-message', errorText(error), 'error'));
});

$('export-clubs').addEventListener('click', () => {
  const city = $('analytics-city').value;
  download(`/api/export/clubs.csv${city ? `?city=${encodeURIComponent(city)}` : ''}`, 'klubu-palyginimas.csv')
    .catch(error => show('global-message', errorText(error), 'error'));
});

// --- Įkėlimas ---

$('upload-form').addEventListener('submit', async event => {
  event.preventDefault();
  $('upload-coverage-card').hidden = true;
  try {
    const csv = await $('upload-csv').files[0].text();
    const reportFile = $('upload-report').files[0];
    const reports = reportFile ? JSON.parse(await reportFile.text()) : {};
    const body = await api('/api/sync', { method: 'POST', body: JSON.stringify({ csv, reports }) });
    show('upload-result', `Priimta CSV eilučių: ${body.received}`, 'ok');
    $('upload-coverage').replaceChildren(...body.coverage.map(item => coverageRow(item, false)));
    $('upload-coverage-card').hidden = false;
    state.coverage = [];
  } catch (error) {
    const text = error instanceof SyntaxError ? `Ataskaita nėra tinkamas JSON: ${error.message}` : errorText(error);
    show('upload-result', `Importas atmestas, nieko neįrašyta. ${text}`, 'error');
  }
});

// --- Nustatymai ---

async function loadSettings() {
  const body = await api('/api/settings');
  $('complete-tolerance').value = body.complete_tolerance;
}

$('settings-form').addEventListener('submit', async event => {
  event.preventDefault();
  try {
    const value = Number($('complete-tolerance').value);
    const body = await api('/api/settings', { method: 'PUT', body: JSON.stringify({ complete_tolerance: value }) });
    show('settings-result', `Išsaugota: complete_tolerance = ${body.complete_tolerance}`, 'ok');
    state.coverage = [];
  } catch (error) {
    show('settings-result', errorText(error), 'error');
  }
});

start();
